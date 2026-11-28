"""Reproduce the Québec compute and electricity scenarios offline."""
import csv
import itertools
import json
from collections import defaultdict
from decimal import Decimal, getcontext
from pathlib import Path

getcontext().prec = 40
D = Decimal
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SOURCES = ROOT / "sources"
TARIFFS = ("A", "B", "C")
CASES = ("low", "base", "high")
SETTINGS = json.loads((DATA / "analysis_settings.json").read_text(), parse_float=D)
RATE = SETTINGS["base_financing_rate"]
USES = SETTINGS["reported_utilizations"]


def read(name, encoding="utf-8"):
    with (DATA / name).open(encoding=encoding, newline="") as stream:
        return list(csv.DictReader(stream))


def write(name, rows):
    with (DATA / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def near(a, b, tolerance="0.00000001"):
    assert abs(D(a) - D(b)) <= D(tolerance), (a, b)


def trade():
    monthly, groups = [], defaultdict(list)
    for row in read("electricity-exports-and-imports-monthly.csv", "cp1252"):
        year = int(row["Period"][-4:])
        if 2015 <= year <= 2025 and (row["Activity"], row["Source"], row["Destination"]) == ("Exports", "Québec", "Total"):
            volume, value = D(row["Energy (MW.h)"]), D(row["Total Value (CAN$)"])
            groups[year].append((volume, value))
            monthly.append(dict(period=row["Period"], year=year, mwh=volume, cad=value, cad_mwh=value/volume))
    assert len({row["period"] for row in monthly}) == len(monthly) == 132
    published = {int(row["Year"]): row for row in read("electricity-exports-and-imports-annual.csv", "cp1252")
                 if (row["Activity"], row["Source"], row["Destination"]) == ("Exports", "Québec", "Total")}
    annual = []
    for year, group in sorted(groups.items()):
        assert len(group) == 12
        volume, value = map(sum, zip(*group))
        official = published[year]
        near(volume, official["Energy (MW.h)"], "0.01")
        near(value, official["Total Value (CAN$)"], "0.01")
        annual.append(dict(year=year, mwh=volume, cad=value, cad_mwh=value/volume))
    return monthly, annual


PARAMS = {row["parameter"]: row for row in read("model_parameters.csv")}
FX = D(json.loads((SOURCES / "boc.json").read_text())["observations"][0]["FXUSDCAD"]["v"])
PRICE_USD = D("4.59")
MONTHLY, ANNUAL = trade()
EXPORT = ANNUAL[-1]["cad_mwh"]


def inputs(cost, rent, revision="revised"):
    p = {key: D(row[cost]) for key, row in PARAMS.items()}
    p["export_value_cad_per_mwh"] = EXPORT
    rent_key = "gpu_rental_price_cad_per_gpu_hour"
    if rent == "stress":
        p[rent_key] = p["stress_gpu_rental_price_cad_per_gpu_hour"]
    elif rent == "base" and revision == "revised":
        p[rent_key] = PRICE_USD * FX
    else:
        p[rent_key] = D(PARAMS[rent_key][rent])
    return p


def assumption_inputs():
    p = inputs("base", "base")
    observations = read("hardware-observations.csv")
    by_metric = {row["metric"]: D(row["value"]) for row in observations}
    fx_lines = (DATA / "FXUSDCAD.csv").read_text(encoding="utf-8-sig").splitlines()
    start = fx_lines.index('"date","FXUSDCAD"')
    fx_history = {row["date"]: D(row["FXUSDCAD"]) for row in csv.DictReader(fx_lines[start:]) if row["FXUSDCAD"]}
    near(FX, fx_history["2026-11-25"])
    hardware_fx = fx_history["2025-01-10"]
    near(hardware_fx, p["fx_2025_01_10"])
    october = [rate for date, rate in fx_history.items() if date.startswith("2022-10")]
    epoch_fx = sum(october) / len(october)
    near(epoch_fx, p["fx_2022_10_mean"])
    server = by_metric["Eight-GPU server acquisition quote"] * hardware_fx
    switch = by_metric["Networking component posted price"] * FX
    network = switch / 8
    install = (server + network) * D(".05")
    facility = {row["source_id"]: D(row["lower"]) for row in read("facility-observations.csv") if row["metric"] in ("Construction cost per IT capacity", "All-in greenfield development cost per capacity")}
    payroll = next(D(row["value"]) for row in read("operating-observations.csv")
                   if row["metric"] == "Staffing/labour") * 1_000_000
    opex = sum(D(row["value"]) for row in read("operating-observations.csv") if row["source_id"] == "kpmg") * 1_000_000
    it_kw = p["server_design_kw"] * p["facility_server_count"]
    near(server + network + install, p["hardware_capex_cad_per_server"])
    near(server + switch / 32, PARAMS["hardware_capex_cad_per_server"]["low"])
    near(max(server + switch / 4, 8 * by_metric["Release price including server/interconnect allocation"] * epoch_fx)
         * D("1.10"), PARAMS["hardware_capex_cad_per_server"]["high"])
    near(facility["turner"] * 1000 * FX, p["facility_capex_cad_per_it_kw"])
    near(facility["cushman"] * 1000 * FX, PARAMS["facility_capex_cad_per_it_kw"]["high"])
    near(opex * FX * p["server_design_kw"] / SETTINGS["opex_benchmark_it_kw"] * D("1.25"), p["nonpower_opex_cad_per_server_year"])
    return dict(fx=FX, rental_usd=PRICE_USD, rental_cad=PRICE_USD*FX, bare_server_cad=server,
                network_cad_per_server=network, installation_cad_per_server=install,
                installed_cad_per_server=server+network+install, facility_it_kw=it_kw,
                facility_cad_per_server=facility["turner"]*1000*FX*p["server_design_kw"],
                labour_us_benchmark=payroll, payroll_site=payroll*FX*it_kw/SETTINGS["opex_benchmark_it_kw"])


def crf(rate, life):
    return rate / (1 - (1 + rate) ** -int(life)) if rate else 1 / life


def outcome(p, use, rate):
    hours = p["operating_hours_per_year"]
    gpu_hours = hours * p["gpu_count"] * use
    revenue = gpu_hours * p["gpu_rental_price_cad_per_gpu_hour"]
    idle, busy, pue = (p[key] for key in ("server_idle_kw", "server_busy_kw", "pue"))
    mwh = (idle + use * (busy - idle)) * pue * hours / 1000
    count = p["facility_server_count"]
    authorized = count * p["server_design_kw"] * pue
    peak = count * (busy if use else idle) * pue
    winter_floor = p["cd_winter_ratchet"] * peak
    demand = max(peak, winter_floor)
    underuse = max(0, SETTINGS["rate_cd_underuse_threshold"] * authorized - peak) * SETTINGS["rate_cd_underuse_charge_cad_per_kw"] / count
    demand_cost = 12 * demand * p["cd_demand"] / count
    energy_cost = mwh * p["cd_energy"] * 1000
    a, b, c = mwh * p["preferential_average"], mwh * p["cd_average"], demand_cost + energy_cost + underuse
    hardware = p["hardware_capex_cad_per_server"] * crf(rate, p["hardware_life_years"])
    facility = p["facility_capex_cad_per_it_kw"] * p["server_design_kw"] * crf(rate, p["facility_life_years"])
    opex = p["nonpower_opex_cad_per_server_year"]
    margin = revenue - hardware - facility - opex
    export = mwh * p["export_value_cad_per_mwh"]
    return dict(utilization=use, paid_gpu_hours=gpu_hours, annual_revenue=revenue, annual_hardware=hardware,
                annual_facility=facility, annual_nonpower_opex=opex, annual_mwh=mwh,
                export_cad_per_mwh=p["export_value_cad_per_mwh"], forgone_exports=export,
                ai_advantage=margin-export, ai_advantage_per_mwh=(margin-export)/mwh,
                authorized_kw=authorized, site_peak_kw=peak, winter_floor_kw=winter_floor, billing_kw=demand,
                cd_demand_cost=demand_cost, cd_energy_cost=energy_cost, cd_underuse_charge=underuse,
                bill_A=a, bill_B=b, bill_C=c, profit_A=margin-a, profit_B=margin-b, profit_C=margin-c,
                subsidy_AB=b-a, bill_gap_CA=c-a)


def threshold(p, rate, metric):
    half, full = (outcome(p, u, rate) for u in (D(".5"), D(1)))
    slope = 2 * (full[metric] - half[metric])
    root = 1 - full[metric] / slope if full[metric] >= 0 and slope > 0 else None
    if root is not None:
        near(outcome(p, root, rate)[metric], 0)
    return dict(break_even_utilization=root, **{
        f"minimum_rent_at_{suffix}pct": (row["annual_revenue"] - row[metric]) / row["paid_gpu_hours"]
        for suffix, row in ((50, half), (100, full))
    })


def window(p, rate, comparator):
    a = threshold(p, rate, "profit_A")["break_even_utilization"]
    b = threshold(p, rate, "profit_" + comparator)["break_even_utilization"]
    return dict(preferential_only_from=a, preferential_only_until=(b if b is not None else D(1)) if a is not None else None,
                both_from=b, upper_endpoint_inclusive=b is None and a is not None,
                width=(b if b is not None else D(1))-a if a is not None else D(0))


def ledger(p, use, tariff, assumptions, payroll, export_price=EXPORT):
    o = outcome(p, use, RATE)
    n = p["facility_server_count"]
    mwh, bill, pi = (o[key]*n for key in ("annual_mwh", "bill_"+tariff, "profit_"+tariff))
    share, premium, tax_share, supplier, supply, admin, grant = assumptions
    tax = max(0, pi+grant) * tax_share
    distributable = pi + grant - tax
    labour = payroll * premium
    exports = mwh * export_price
    nonownership = labour + supplier + tax + bill - exports - supply - admin - grant
    net = share * distributable + nonownership
    ownership = max(D(0), -nonownership/distributable) if distributable > 0 else (D(0) if nonownership >= 0 else None)
    return dict(site_annual_mwh=mwh, site_private_profit_before_tax=pi, site_payroll_proxy=payroll,
                ownership_share=share, labour_surplus_share=premium, quebec_retained_profit=share*distributable,
                incremental_labour_income=labour, supplier_surplus=supplier, incremental_quebec_tax=tax,
                utility_receipts=bill, forgone_gross_exports=exports, opportunity_cost_cad_mwh=export_price,
                extra_supply_cost=supply, public_admin_cost=admin, explicit_grant=grant,
                implicit_discount_vs_B=o["subsidy_AB"]*n if tariff == "A" else D(0),
                minimum_domestic_benefits=max(D(0), exports+supply+admin+grant-bill),
                conditional_quebec_welfare=net, additional_benefits_needed=max(D(0), -net),
                minimum_local_ownership=ownership, ownership_threshold_feasible=ownership is not None and ownership <= 1,
                maximum_opportunity_cost_cad_mwh=(net+exports)/mwh)


def main():
    audit = assumption_inputs()
    write("verified_inputs.csv", [audit])
    write("cer_monthly.csv", MONTHLY)
    write("cer_annual.csv", ANNUAL)
    retain = ("external", "half", "local", "public_cost")
    welfare_inputs = {key: (row["scenario"], tuple(D(value) for name,value in row.items() if name != "scenario"))
                      for key, row in zip(retain, read("welfare_scenarios.csv"), strict=True)}
    commercial, roots, windows, welfare, comparison, sensitivity = [], [], [], [], [], []

    def compare(key, original, revised, unit):
        comparison.append(dict(metric=key, original=original, revised=revised, unit=unit, change=revised-original))

    for cost, rent, rate, revision in itertools.product(CASES, ("stress", *CASES), SETTINGS["financing_rates"], ("original", "revised")):
        p = inputs(cost, rent, revision)
        label = dict(cost_case=cost, rental_case=rent, financing_rate=rate, revision=revision,
                     rental_cad_per_gpu_hour=p["gpu_rental_price_cad_per_gpu_hour"])
        commercial.extend(label | outcome(p, use, rate) for use in USES)
        roots.extend(label | dict(tariff=t) | threshold(p, rate, metric)
                     for t, metric in [(t, "profit_"+t) for t in TARIFFS] + [("exports", "ai_advantage")])
        windows.extend(label | dict(comparator=t) | window(p, rate, t) for t in ("B", "C"))

    original, revised = (inputs("base", "base", version) for version in ("original", "revised"))
    old_window, new_window = (window(p, RATE, "B") for p in (original, revised))
    old_mid, new_mid = ((w["preferential_only_from"]+w["both_from"])/2 for w in (old_window, new_window))
    compare("Rental price", original["gpu_rental_price_cad_per_gpu_hour"], revised["gpu_rental_price_cad_per_gpu_hour"], "CAD/GPU-hour")
    compare("A–B induced midpoint", old_mid, new_mid, "fraction")
    compare("A–B preferential-only width", old_window["width"], new_window["width"], "fraction")
    for t in (*TARIFFS, "exports"):
        metric = "ai_advantage" if t == "exports" else "profit_"+t
        before, after = (threshold(p, RATE, metric) for p in (original, revised))
        for key in before:
            compare(t + " " + key, before[key], after[key], "fraction" if key == "break_even_utilization" else "CAD/GPU-hour")
    for use in (*USES, old_mid, D(".2682")):
        before, after = (outcome(p, use, RATE) for p in (original, revised))
        for metric in ("annual_revenue", "ai_advantage", "profit_A", "profit_B", "profit_C"):
            compare(f"{use:.8%} paid {metric}", before[metric], after[metric], "CAD/server-year")
    for version, p, mid in (("original", original, old_mid), ("revised", revised, new_mid)):
        for key, (name, assumptions) in welfare_inputs.items():
            for case, use, tariff in (("Either", D(".5"), "A"), ("Either", D(".5"), "B"),
                                      ("Induced", mid, "A"), ("Neither", D(".15"), "No build")):
                values = ledger(p, use, tariff if tariff != "No build" else "A", assumptions, audit["payroll_site"])
                if tariff == "No build":
                    values = dict.fromkeys(values, 0) | dict(minimum_local_ownership=None,
                                                             maximum_opportunity_cost_cad_mwh=None,
                                                             ownership_threshold_feasible=False)
                welfare.append(dict(revision=version, scenario=key, scenario_label=name,
                                    investment_case=case, tariff=tariff, utilization=use) | values)
        export_prices = [D(i) for i in range(0, 201, 2)] + [EXPORT]
        for share, price in itertools.product((D(i)/100 for i in range(101)), export_prices):
            assumptions = (share, *welfare_inputs["half"][1][1:])
            for case, use, tariff in (("Induced", mid, "A"), ("Either A", D(".5"), "A"), ("Either B", D(".5"), "B")):
                result = ledger(p, use, tariff, assumptions, audit["payroll_site"], price)
                sensitivity.append(dict(revision=version, investment_case=case, tariff=tariff, utilization=use,
                                        ownership_share=share, opportunity_cost_cad_mwh=price,
                                        conditional_quebec_welfare=result["conditional_quebec_welfare"]))
    for key in retain:
        for case, tariff in (("Induced", "A"), ("Either", "A"), ("Either", "B")):
            before, after = (row for row in welfare if (row["scenario"], row["investment_case"], row["tariff"]) == (key,case,tariff))
            for metric in ("conditional_quebec_welfare", "additional_benefits_needed", "maximum_opportunity_cost_cad_mwh", "minimum_local_ownership"):
                compare(f"{key} {case} {tariff} {metric}", before[metric], after[metric],
                        {"maximum_opportunity_cost_cad_mwh":"CAD/MWh","minimum_local_ownership":"fraction"}.get(metric,"CAD/site-year"))
    write("commercial_scenarios.csv", commercial)
    write("export_comparison.csv", [outcome(revised, u, RATE) for u in USES])
    write("break_even.csv", roots)
    write("viability_windows.csv", windows)
    write("domestic_welfare.csv", welfare)
    write("welfare_sensitivity.csv", sensitivity)
    write("original_vs_revised.csv", comparison)
    write("break_even_curves.csv", [
        dict(cost_case=cost, tariff=t, rent=D(cents)/100) |
        threshold(inputs(cost, "base") | {"gpu_rental_price_cad_per_gpu_hour": D(cents)/100}, RATE, "profit_"+t)
        for cost, t, cents in itertools.product(CASES, TARIFFS, range(275, 901, 5))
    ])
    origin = outcome(revised, D(".5"), RATE)["profit_B"]
    endpoints = {
        "Paid utilization": [(revised, u, RATE) for u in (D(".25"), D(".75"))],
        "Hardware life": [(revised | {"hardware_life_years": D(n)}, D(".5"), RATE) for n in (3,6)],
        "On-demand rental quote": [(inputs("base", c), D(".5"), RATE) for c in ("low","high")],
        "Cost of capital": [(revised,D(".5"),r) for r in (D(0),D(".15"))],
        "Installed hardware": [(revised | {"hardware_capex_cad_per_server": D(PARAMS["hardware_capex_cad_per_server"][c])},D(".5"),RATE) for c in ("low","high")],
        "PUE": [(revised | {"pue": D(v)},D(".5"),RATE) for v in ("1.20","1.56")],
    }
    rows = []
    for variable, variants in endpoints.items():
        low, high = sorted(outcome(*variant)["profit_B"] for variant in variants)
        rows.append(dict(variable=variable, low_profit=low, high_profit=high, profit_span=high-low, reference_profit=origin))
    high = outcome(revised,D(".5"),RATE)["profit_A"]
    rows.append(dict(variable="Tariff proxy",low_profit=origin,high_profit=high,profit_span=high-origin,reference_profit=origin))
    write("one_way_sensitivity.csv", sorted(rows,key=lambda row:-row["profit_span"]))


if __name__ == "__main__":
    main()
