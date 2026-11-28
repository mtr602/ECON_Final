"""Audit generated datasets with independent floating-point calculations."""
import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    with (ROOT / "data" / (name + ".csv")).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def equal(actual, expected, tolerance=1e-6):
    assert math.isclose(float(actual), float(expected), rel_tol=2e-12, abs_tol=tolerance), (actual, expected)


def calc(p, rent, rate, use, export):
    nodes = p["facility_server_count"]
    hours = p["operating_hours_per_year"]
    energy = hours * p["pue"] * (p["server_idle_kw"]*(1-use) + p["server_busy_kw"]*use)/1000
    annuities = []
    for cost, years in ((p["hardware_capex_cad_per_server"], p["hardware_life_years"]),
                        (p["facility_capex_cad_per_it_kw"]*p["server_design_kw"], p["facility_life_years"])):
        annuities.append(cost / sum((1+rate)**(-t) for t in range(1, int(years)+1)))
    annual_revenue = p["gpu_count"] * hours * use * rent
    before_power = annual_revenue - sum(annuities) - p["nonpower_opex_cad_per_server_year"]
    peak = nodes * p["pue"] * (p["server_busy_kw"] if use else p["server_idle_kw"])
    authorized = nodes * p["pue"] * p["server_design_kw"]
    demand = peak * 32.704 * 12 / nodes
    underuse = 92.28 * max(0, 0.60*authorized - peak)/nodes
    bills = {"A": 68.2*energy, "B": 130*energy, "C": demand + 87.1*energy + underuse, "exports": export*energy}
    return dict(annual_revenue=annual_revenue, annual_mwh=energy, annual_hardware=annuities[0],
                annual_facility=annuities[1], annual_nonpower_opex=p["nonpower_opex_cad_per_server_year"],
                forgone_exports=bills["exports"], ai_advantage=before_power-bills["exports"],
                ai_advantage_per_mwh=(before_power-bills["exports"])/energy,
                site_peak_kw=peak, authorized_kw=authorized, cd_underuse_charge=underuse,
                **{"bill_"+t: bills[t] for t in "ABC"}, **{"profit_"+t: before_power-bills[t] for t in "ABC"})


def main():
    params = {case: {r["parameter"]: float(r[case]) for r in read("model_parameters")} for case in ("low","base","high")}
    commercial, thresholds = read("commercial_scenarios"), read("break_even")
    welfare, grid = read("domestic_welfare"), read("welfare_sensitivity")
    export = float(read("cer_annual")[-1]["cad_mwh"])
    keys = ("cost_case","rental_case","financing_rate","utilization")
    original = {tuple(float(r[k]) if k in keys[2:] else r[k] for k in keys): r for r in read("original_commercial_scenarios")}
    for row in commercial:
        result = calc(params[row["cost_case"]], *(float(row[k]) for k in ("rental_cad_per_gpu_hour","financing_rate","utilization")), export)
        for key, value in result.items():
            equal(row[key], value)
        if row["revision"] == "original":
            old = original[(row["cost_case"],row["rental_case"],float(row["financing_rate"]),float(row["utilization"]))]
            for key in result.keys() & old.keys():
                equal(row[key], old[key])
    for row in thresholds:
        p = params[row["cost_case"]]
        rent, rate = float(row["rental_cad_per_gpu_hour"]), float(row["financing_rate"])
        metric = "ai_advantage" if row["tariff"] == "exports" else "profit_"+row["tariff"]
        if row["break_even_utilization"]:
            use = float(row["break_even_utilization"])
            assert 0 < use <= 1
            equal(calc(p,rent,rate,use,export)[metric], 0)
        else:
            assert calc(p,rent,rate,1,export)[metric] < 0
        for use, key in ((.5,"minimum_rent_at_50pct"),(1,"minimum_rent_at_100pct")):
            equal(calc(p,float(row[key]),rate,use,export)[metric], 0)
    base = params["base"]
    original_welfare = {(r["scenario"],float(r["utilization"]),r["tariff"]): r for r in read("original_domestic_welfare")}
    rents = {"original": 4.69*1.4219, "revised": 4.59*1.4219}
    for row in welfare:
        if row["tariff"] == "No build":
            for key in ("site_annual_mwh","conditional_quebec_welfare","site_private_profit_before_tax","utility_receipts"):
                equal(row[key],0)
            continue
        share, use, opportunity = map(float, (row["ownership_share"],row["utilization"],row["opportunity_cost_cad_mwh"]))
        outcome = calc(base,rents[row["revision"]],.08,use,export)
        n = base["facility_server_count"]
        pi, bill, mwh = (outcome[k]*n for k in ("profit_"+row["tariff"],"bill_"+row["tariff"],"annual_mwh"))
        if row["investment_case"] == "Induced":
            assert outcome["profit_A"] > 0 > outcome["profit_B"]
        payroll = 4e6 * 1.4219 * 5100/30000
        equal(row["site_payroll_proxy"], payroll)
        labour = payroll * float(row["labour_surplus_share"])
        extra = sum(float(row[k]) for k in ("extra_supply_cost","public_admin_cost","explicit_grant"))
        transfers = sum(float(row[k]) for k in ("supplier_surplus","incremental_quebec_tax"))
        distributable = pi + float(row["explicit_grant"]) - float(row["incremental_quebec_tax"])
        gross = share*distributable + labour + transfers + bill - extra
        equal(row["conditional_quebec_welfare"],gross-mwh*opportunity)
        equal(row["maximum_opportunity_cost_cad_mwh"],gross/mwh)
        equal(row["minimum_local_ownership"],max(0,(mwh*opportunity-bill+extra-labour-transfers)/distributable))
        if row["revision"] == "original":
            old = min((o for (scenario,_,tariff),o in original_welfare.items() if scenario == row["scenario_label"] and tariff == row["tariff"]),
                      key=lambda o: abs(float(o["utilization"])-use))
            for key in ("site_private_profit_before_tax","conditional_quebec_welfare","utility_receipts","incremental_labour_income"):
                equal(row[key],old[key])
    for r in grid:
        power, share, use = map(float,(r["opportunity_cost_cad_mwh"],r["ownership_share"],r["utilization"]))
        t = r["tariff"]
        o = calc(base,rents[r["revision"]],.08,use,export)
        equal(r["conditional_quebec_welfare"],500*(share*o["profit_"+t]+o["bill_"+t]-o["annual_mwh"]*power)+966892*.10)
    for r in read("original_vs_revised"):
        equal(r["change"],float(r["revised"])-float(r["original"]))
    for row in read("viability_windows"):
        for value, tariff in (("preferential_only_from", "A"), ("both_from",row["comparator"])):
            if row[value]:
                outcome = calc(params[row["cost_case"]],float(row["rental_cad_per_gpu_hour"]),float(row["financing_rate"]),
                               float(row[value]),export)
                equal(outcome["profit_"+tariff],0)
    prior = calc(base,rents["revised"],.08,.2682,export)
    assert all(prior["profit_"+t]<0 for t in "ABC")
    print(f"PASS: {len(commercial)} commercial scenarios, {len(thresholds)} thresholds, {len(welfare)} welfare rows, {len(grid)} sensitivity rows, comparison deltas and viability endpoints.")


if __name__ == "__main__":
    main()
