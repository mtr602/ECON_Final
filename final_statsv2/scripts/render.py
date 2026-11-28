"""Render the four-page policy report and the stand-alone break-even exhibit."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["MPLCONFIGDIR"] = str(ROOT / "figures/.matplotlib")
os.environ["XDG_CACHE_HOME"] = str(ROOT / "figures/.matplotlib")

import matplotlib
import shutil
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, Table, TableStyle

from model import RATE, inputs, read

INK = "#142B38"
TEAL = "#006B66"
MUTED = "#425965"
RULE = "#CEDBD9"
PALE = "#EAF4F1"
PAPER = "#FFFFFF"
LEFT = 43
WIDTH = 526
FONT_DIR = Path(matplotlib.get_data_path()) / "fonts/ttf"
pdfmetrics.registerFont(TTFont("MemoSans", str(FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("MemoSans-Bold", str(FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFontFamily("MemoSans", normal="MemoSans", bold="MemoSans-Bold")


def results(name):
    return read(name)


def lookup(rows, **match):
    found = [row for row in rows if all(row[key] == str(value) for key, value in match.items())]
    if len(found) != 1:
        raise ValueError(match)
    return found[0]


def number(row, key):
    return float(row[key])


def cad(row, key):
    return f"{number(row, key):,.0f}"


def millions(row, key):
    return f"{number(row, key)/1e6:,.2f}"


def percent(row, key="break_even_utilization"):
    return f"{number(row,key):.2%}" if row[key] else "Infeasible"


def chart():
    rows = results("break_even_curves.csv")
    fig, ax = plt.subplots(figsize=(9, 2.55))
    for cost, tariff, ink, style, name in [
        ("base","A","#04766C","-","Base · A"),
        ("base","B","#234975","--","Base · B"),
        ("base","C","#6F455F",":","Base · C"),
        ("low","B","#89999B","-","Low · B"),
        ("high","B","#AF5E2C","-","High · B"),
    ]:
        data = [row for row in rows if row["cost_case"] == cost and row["tariff"] == tariff]
        ax.plot([number(row,"rent") for row in data],
                [float(row["break_even_utilization"]) if row["break_even_utilization"] else float("nan") for row in data],
                color=ink, linestyle=style, linewidth=1.8, label=name)
    ax.axvline(float(inputs("base", "base")["gpu_rental_price_cad_per_gpu_hour"]), color="#55696D", lw=.8, alpha=.7)
    ax.set(xlim=(2.8,9), ylim=(.15,1.025), xlabel="Rental price (C$ per GPU-hour)",
           ylabel="Break-even paid use")
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.grid(axis="y", alpha=.22)
    ax.spines[["top","right"]].set_visible(False)
    ax.tick_params(labelsize=8, length=3)
    ax.xaxis.label.set_size(9)
    ax.yaxis.label.set_size(9)
    ax.legend(ncol=5, frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(.5,1.21))
    fig.subplots_adjust(left=.10, right=.99, bottom=.19, top=.83)
    for suffix in ("png","pdf"):
        fig.savefig(ROOT / f"figures/commercial_break_even.{suffix}", dpi=220)
    plt.close(fig)


class Memo:
    def __init__(self):
        self.pdf = canvas.Canvas(str(ROOT / "final_economic_analysis_v2.pdf"), pagesize=(612,792), invariant=1)
        self.pdf.setTitle("Québec electricity and AI computing | Revised economic analysis")
        self.page = 0

    def para(self, html, size=10, leading=14, ink=INK, gap=8, width=WIDTH, x=LEFT):
        p = Paragraph(html, ParagraphStyle("memo", fontName="MemoSans", fontSize=size, leading=leading,
                                            textColor=colors.HexColor(ink)))
        _, height = p.wrap(width, 700)
        p.drawOn(self.pdf, x, self.y-height)
        self.y -= height + gap

    def start(self, section, title, subtitle):
        self.page += 1
        self.pdf.setFillColor(colors.HexColor(TEAL))
        self.pdf.rect(LEFT,747,32,3,stroke=0,fill=1)
        self.y = 732
        self.para(f"<b>ECONOMIC ANALYSIS  /  {section}</b>",9,11,TEAL,9)
        self.para(title,27,29,INK,10)
        self.para(subtitle,10.5,14,MUTED,13)

    def heading(self, text):
        self.para(f"<b>{text}</b>",12,15,TEAL,5)

    def callout(self, text):
        p = Paragraph(text, ParagraphStyle("callout", fontName="MemoSans", fontSize=10.3,
                                             leading=14, textColor=colors.HexColor(INK)))
        _, height = p.wrap(WIDTH-24,700)
        self.pdf.setFillColor(colors.HexColor(PALE))
        self.pdf.roundRect(LEFT,self.y-height-16,WIDTH,height+16,5,stroke=0,fill=1)
        p.drawOn(self.pdf,LEFT+12,self.y-height-8)
        self.y -= height+27

    def table(self, rows, widths, font=9.2, padding=5, paragraphs=False):
        if paragraphs:
            normal = ParagraphStyle("cell",fontName="MemoSans",fontSize=font,leading=font+3,textColor=colors.HexColor(INK))
            header = ParagraphStyle("header",parent=normal,fontName="MemoSans-Bold",textColor=colors.white)
            rows = [[Paragraph(str(element),header if i==0 else normal) for element in row] for i,row in enumerate(rows)]
        table = Table(rows, colWidths=widths)
        table.setStyle(TableStyle([
            ("FONTNAME",(0,0),(-1,-1),"MemoSans"),
            ("FONTNAME",(0,0),(-1,0),"MemoSans-Bold"),
            ("FONTSIZE",(0,0),(-1,-1),font),
            ("TEXTCOLOR",(0,0),(-1,-1),colors.HexColor(INK)),
            ("TEXTCOLOR",(0,0),(-1,0),colors.white),
            ("BACKGROUND",(0,0),(-1,0),colors.HexColor(INK)),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.HexColor("#F0F5F4"),colors.white]),
            ("ALIGN",(1,0),(-1,-1),"RIGHT" if not paragraphs else "LEFT"),
            ("VALIGN",(0,0),(-1,-1),"TOP"),
            ("TOPPADDING",(0,0),(-1,-1),padding),
            ("BOTTOMPADDING",(0,0),(-1,-1),padding),
            ("LEFTPADDING",(0,0),(-1,-1),8),
            ("RIGHTPADDING",(0,0),(-1,-1),8),
        ]))
        _, height = table.wrap(WIDTH,700)
        table.drawOn(self.pdf,LEFT,self.y-height)
        self.y -= height + 9

    def finish(self, note):
        if self.y < 99:
            raise ValueError(f"Page {self.page} body extends into footer: {self.y}")
        self.pdf.setStrokeColor(colors.HexColor(RULE))
        self.pdf.line(LEFT,90,LEFT+WIDTH,90)
        self.y = 81
        self.para(f"<b>Sources</b>  {note}",8,10,MUTED,0)
        if self.y < 41:
            raise ValueError("Source note overlaps footer")
        self.pdf.setFillColor(colors.HexColor(TEAL))
        self.pdf.setFont("MemoSans-Bold",8)
        self.pdf.drawString(LEFT,30,"QUÉBEC ELECTRICITY ALLOCATION")
        self.pdf.drawRightString(LEFT+WIDTH,30,f"{self.page}/4")
        self.pdf.showPage()


LINKS = {
    "CER": "https://open.canada.ca/data/dataset/5c358f51-bc8c-4565-854d-9d2e35e6b178",
    "Lambda": "https://lambda.com/pricing",
    "Bank of Canada": "https://www.bankofcanada.ca/valet/observations/FXUSDCAD/json?start_date=2026-11-25&amp;end_date=2026-11-25",
    "B-0004": "https://www.regie-energie.qc.ca/fr/participants/dossiers/R-4333-2026/doc/R-4333-2026-B-0004-Dem-Piece-2026_02_19.pdf#page=11",
    "B-0076": "https://www.regie-energie.qc.ca/fr/participants/dossiers/R-4333-2026/doc/R-4333-2026-B-0076-Dem-PieceRev-2026_08_04.pdf#page=4",
    "KPMG": "https://assets.kpmg.com/content/dam/kpmgsites/sg/pdf/2026/05/benchmarking-capex-and-opex-in-the-global-data-centre-market.pdf.coredownload.inline.pdf#page=5",
    "Signal65": "https://signal65.com/wp-content/uploads/2025/02/Reshaping-AI-Accelerator-Economic-Landscape_Signal65-Insights.pdf#page=6",
    "Latif et al.": "https://arxiv.org/pdf/2412.08602v2",
    "Turner &amp; Townsend": "https://reports.turnerandtownsend.com/data-centre-construction-cost-index-2026/cost-trends?overlay=The+Americas",
    "Model inputs": "https://github.com/mtr602/ECON_Final/blob/fd7620101bfd3e2ee0c2d73c15f4dc882b28aa88/AI_model/data/processed/model_parameters.csv",
    "CoreWeave": "https://www.sec.gov/Archives/edgar/data/1769628/000176962826000104/crwv-20251231.htm",
    "DirectDial": "https://www.directdial.com/us/item/nvidia-quantum-2-qm9700-ethernet-switch/920-9b210-00fn-0m0",
}


def ref(name):
    return f'<link href="{LINKS[name]}" color="{TEAL}"><u>{name}</u></link>'


def graphic(m, file, height):
    m.pdf.drawImage(str(ROOT / "figures" / file), LEFT, m.y - height, width=WIDTH, height=height, mask="auto")
    m.y -= height + 8


def save_figure(fig, name):
    for ext in ("png", "pdf"):
        fig.savefig(ROOT / "figures" / f"{name}.{ext}", dpi=240)
    plt.close(fig)


def style_axis(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=.18)
    ax.tick_params(labelsize=8)


def figures():
    chart()
    cer = results("cer_annual.csv")
    fig, ax = plt.subplots(figsize=(9, 2.1), layout="constrained")
    ax.plot([int(r["year"]) for r in cer], [number(r,"cad_mwh") for r in cer], color=TEAL, lw=2, marker="o", ms=4)
    ax.set(xlabel="Year", ylabel="Gross C$/MWh", ylim=(0, 165), xticks=list(range(2015, 2026)))
    ax.annotate(f'C${number(cer[-1],"cad_mwh"):.2f}', (2025, number(cer[-1],"cad_mwh")),
                xytext=(-12, 0), textcoords="offset points", ha="right", va="center", fontsize=9)
    style_axis(ax)
    save_figure(fig, "cer_export_history")
    rows = [r for r in results("welfare_sensitivity.csv") if r["revision"] == "revised"]
    site = results("domestic_welfare.csv")
    induced = lookup(site, revision="revised", scenario="half", investment_case="Induced", tariff="A")
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(9, 2.55), layout="constrained")
    a = sorted((r for r in rows if r["investment_case"] == "Induced" and r["ownership_share"] == "0.5"),
               key=lambda row: number(row,"opportunity_cost_cad_mwh"))
    ax.plot([number(r,"opportunity_cost_cad_mwh") for r in a], [number(r,"conditional_quebec_welfare")/1e6 for r in a], color=TEAL, lw=2)
    ax.axvline(number(induced,"opportunity_cost_cad_mwh"), color="#8E5C47", ls=":", lw=1.4, label="2025 gross CER")
    ax.axvline(number(induced,"maximum_opportunity_cost_cad_mwh"), color=TEAL, ls=":", lw=1.1, label="Welfare break-even")
    ax.set(xlabel="Electricity opportunity cost (C$/MWh)", ylabel="Québec welfare (C$m/yr)", title="Induced project · 50% local ownership")
    ax.legend(frameon=False, fontsize=7, loc="lower left")
    for case, colour, label in [("Induced",TEAL,"Induced under A"),("Either A","#896083","Builds under A"),("Either B","#244F7A","Builds under B")]:
        series = [r for r in rows if r["investment_case"] == case and r["opportunity_cost_cad_mwh"] == induced["opportunity_cost_cad_mwh"]]
        bx.plot([number(r,"ownership_share") for r in series], [number(r,"conditional_quebec_welfare")/1e6 for r in series], color=colour, lw=1.7, label=label)
    bx.set(xlabel="Québec ownership", title="Ownership at 2025 gross CER price")
    bx.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    bx.legend(frameon=False, fontsize=7)
    for axis in (ax,bx):
        axis.axhline(0, color="#50606A", lw=.8)
        axis.title.set_fontsize(9)
        axis.xaxis.label.set_size(8)
        axis.yaxis.label.set_size(8)
        style_axis(axis)
    save_figure(fig, "welfare_sensitivity")


def build():
    figures()
    m = Memo()
    rows = results("export_comparison.csv")
    at50 = lookup(rows, utilization="0.50")
    cer = results("cer_annual.csv")
    y25 = cer[-1]
    weighted = sum(number(r,"cad") for r in cer)/sum(number(r,"mwh") for r in cer)
    m.start("POWER ALLOCATION", "AI computing versus electricity exports",
            "Québec’s observed electricity receipts and the modeled annual return from an eight-H100 server.")
    m.callout(f"<b>2025 Québec electricity exports averaged C${number(y25,'cad_mwh'):.2f}/MWh gross.</b> CER recorded C${millions(y25,'cad')} million on {number(y25,'mwh')/1e6:.3f} TWh. The 2015–2025 volume-weighted average was C${weighted:.2f}/MWh.")
    m.heading("Observed gross export prices")
    graphic(m,"cer_export_history.png",123)
    m.heading("Modeled annual returns per server")
    keys = [
        ("GPU rental revenue (C$)","annual_revenue"),("Hardware recovery (C$)","annual_hardware"),
        ("Facility recovery (C$)","annual_facility"),("Non-power operations (C$)","annual_nonpower_opex"),
        ("Electricity use (MWh)","annual_mwh"),("Forgone export receipts (C$)","forgone_exports"),
        ("AI advantage over exports (C$)","ai_advantage"),("AI advantage per MWh (C$)","ai_advantage_per_mwh"),
    ]
    m.table([["Base cost at 8% financing","25% paid","50% paid","75% paid","100% paid"]]+
            [[label]+[f"{number(r,key):.2f}" if key=="annual_mwh" else cad(r,key) for r in rows] for label,key in keys],
            [222,76,76,76,76],padding=4)
    m.para(f"The AI advantage turns positive at {percent(lookup(results('break_even.csv'), cost_case='base', rental_case='base', financing_rate=RATE, revision='revised', tariff='exports'))} paid use. At 25% paid use, AI trails the gross export alternative by C${abs(number(rows[0],'ai_advantage')):,.0f} per server-year. At 50%, modeled AI advantage reaches C${cad(at50,'ai_advantage')} after capital recovery, operating expenses and forgone export receipts.")
    m.para("The comparison assumes foreign compute buyers and exportable power at the benchmark price. Actual opportunity cost depends on hourly prices, deliverable volumes, transmission constraints and costs avoided when exports fall. Paid utilization is assumed to track busy time.",9.5,13)
    m.finish(f"{ref('CER')} monthly and annual Québec export totals, 2015–2025. {ref('Lambda')} catalogue, 28 November 2026. {ref('Model inputs')} and technical appendix.")

    thresholds = results("break_even.csv")
    comparisons = results("original_vs_revised.csv")

    def be(cost, rate, tariff, revision="revised"):
        return lookup(thresholds,cost_case=cost,rental_case="base",financing_rate=rate,tariff=tariff,revision=revision)

    def comp(metric):
        return lookup(comparisons, metric=metric)

    m.start("PRIVATE RETURNS", "When does preferential pricing matter?",
            "A and B use Hydro-Québec profile averages of C$68.20 and C$130/MWh. C models the proposed two-part Rate CD.")
    m.table([["Base at 50% paid use","A","B","Rate CD"],
             ["Electricity bill (C$/server-year)"]+[cad(at50,"bill_"+t) for t in "ABC"],
             ["Commercial profit (C$/server-year)"]+[cad(at50,"profit_"+t) for t in "ABC"],
             ["Minimum C$/GPU-hour at 50%"]+[f"{number(be('base',RATE,t),'minimum_rent_at_50pct'):.2f}" for t in "ABC"],
             ["Minimum C$/GPU-hour at 100%"]+[f"{number(be('base',RATE,t),'minimum_rent_at_100pct'):.2f}" for t in "ABC"]],
            [286,80,80,80],font=9,padding=3.5)
    m.table([["Break-even paid utilization at 8%","A","B","Rate CD"]]+
            [[f"{cost.title()} costs, revised quote"]+[percent(be(cost,RATE,t)) for t in "ABC"] for cost in ("low","base","high")]+
            [["Base costs, original quote"]+[percent(be("base",RATE,t,"original")) for t in "ABC"]],
            [286,80,80,80],font=9,padding=3.5)
    m.para("Under B, break-even use at 0%, 5%, 8%, 10% and 15% financing is "
           + ", ".join(percent(be("base",r,"B")) for r in (0,"0.05","0.08","0.10","0.15")) + ", respectively.",9.2,12,gap=2)
    graphic(m,"commercial_break_even.png",144)
    a,b,c = [percent(be("base",RATE,t)) for t in "ABC"]
    old = comp("A–B induced midpoint")
    old_point = comp("26.82000000% paid profit_A")
    lost = comp("50.00000000% paid annual_revenue")
    m.para(f"<b>A alone covers costs from {a} up to {b} against B</b> (about {number(comp('A–B preferential-only width'),'revised')*100:.2f} percentage points, upper bound excluded). Against C the upper bound is {c}. The former {number(old,'original'):.2%} midpoint loses C${abs(number(old_point,'revised')):,.0f} per server-year under A at the revised quote.",9.4,12.5)
    m.para(f"The quote falls from C${number(comp('Rental price'),'original'):.6f} to C${number(comp('Rental price'),'revised'):.6f} per GPU-hour. At 50% use, annual revenue, profit under each tariff and AI advantage each decline by C${abs(number(lost,'change')):,.0f} per server. Minimum rents at fixed utilization are unchanged because the modeled costs and paid hours are unchanged.",9.4,12.5)
    m.finish(f"{ref('B-0004')}, p. 11, Table 2. {ref('B-0076')}, pp. 3–7. The chart holds each cost case fixed and displays feasible thresholds through 100% paid use.")

    welfare = results("domestic_welfare.csv")

    def site(scenario, case="Induced", tariff="A"):
        return lookup(welfare,revision="revised", scenario=scenario,investment_case=case,tariff=tariff)

    h, ea, eb = site("half"), site("half","Either","A"), site("half","Either","B")
    m.start("DOMESTIC WELFARE", "Which gains stay in Québec?",
            "Annual value relative to a no-build counterfactual with exports, for a 500-server site.")
    m.callout(f"<b>Induced case at {number(h,'utilization'):.2%} paid use.</b> A covers commercial costs and B does not. The site uses {number(h,'site_annual_mwh'):,.0f} MWh/year. Tariff receipts of C${millions(h,'utility_receipts')}m offset part of C${millions(h,'forgone_gross_exports')}m in forgone gross exports.")
    m.table([["Induced site under A","Welfare","Min. local stake¹","Max. power cost²"]]+[
        [label,millions(site(key),"conditional_quebec_welfare"),percent(site(key),"minimum_local_ownership"),
         f"{number(site(key),'maximum_opportunity_cost_cad_mwh'):.2f}"] for key,label in
        (("external","External ownership"),("half","50% local / 10% labour surplus"),
         ("local","100% local / 25% labour surplus"),("public_cost","50% local + C$0.60m public cost"))],
        [241,75,101,109],font=8.7,padding=3.5)
    m.para("Welfare in C$m/year. ¹ At the CER benchmark, holding labour and public costs fixed. Values above 100% are infeasible. ² C$/MWh at each row’s ownership share. The charts hold incremental labour at 10% of the payroll proxy.",8.3,11,gap=2)
    graphic(m,"welfare_sensitivity.png",149)
    m.para(f"<b>Builds under either.</b> At 50% use, A shifts C${millions(ea,'implicit_discount_vs_B')}m/year from the utility to the firm. With half local ownership, welfare falls from C${millions(eb,'conditional_quebec_welfare')}m under B to C${millions(ea,'conditional_quebec_welfare')}m under A. At 15% use, neither tariff induces a build and incremental project welfare is zero.",9.2,12)
    m.para(f"<b>Builds only under A.</b> The half-local case needs C${millions(h,'additional_benefits_needed')}m/year in additional domestic benefit. Welfare credits Québec profit, wage gains above alternatives, supplier surplus, taxes and utility receipts. It deducts forgone exports and additional public costs. Commercial profit already deducts labour, capital and the tariff bill.",9.2,12)
    m.para("<b>Policy.</b> Keep cost-reflective pricing as the default. Consider conditional support only when credible evidence shows that the project depends on it and verified domestic benefits exceed the full incremental cost.",9.2,12,gap=2)
    m.finish("The ownership and power-cost thresholds extend the repository’s welfare ledger. The separately referenced updated joint memo was unavailable for comparison. CER receipts proxy the export alternative.")

    verified = results("verified_inputs.csv")[0]
    m.start("TECHNICAL APPENDIX", "Input verification and reproducibility",
            "Base assumptions and annualized costs. Monetary figures are Canadian dollars except where marked.")
    m.heading("1  Rental price and FX")
    m.para(f"The repository records US$4.69 for eight H100s on 25 November 2026. A same-day Lambda capture was unavailable. On 28 November, the <i>Instances pricing</i> tabs list eight HGX H100s (80 GB each) at US$4.59 and four H100 SXMs at US$4.69. The Bank of Canada 25 November daily rate is 1.4219. The revised scenario uses US$4.59 × 1.4219 = <b>C${number(verified,'rental_cad'):.6f}/GPU-hour</b>. Advertised prices proxy realizable revenue. {ref('Lambda')} · {ref('Bank of Canada')}.",9.25,12.3)
    m.heading("2  Peak demand and energy")
    m.para(f"Rated IT load is 500 × 10.2 kW = 5,100 kW. Assumed authorized demand is 5,100 × 1.30 = <b>6,630 kW</b>, above the 5,000 kW eligibility floor. The modeled busy peak is 500 × 7.92 × 1.30 = <b>5,148 kW</b>. With identical monthly peaks, the rolling 75% winter minimum is 3,861 kW and billing stays at 5,148 kW. Annual demand cost is 12 × 5,148 × C$32.704 = C${number(at50,'cd_demand_cost')*500:,.2f}. Energy is C$87.10/MWh on metered use, modeled as 8,760 × 1.30 × 500 × [1.86 + u × (7.92 − 1.86)] / 1,000 MWh. At 50% use this gives {number(at50,'annual_mwh')*500:,.2f} MWh/year.",9.25,12.3)
    m.para(f"During ramp-up the filing adds C$174.20/MWh in hours over 110% of projected demand. Its underuse charge applies at C$92.28/kW to the shortfall below 60% of projected demand over 12 periods (3,978 kW at base). The base busy peak clears it. The model assumes a stabilized profile and a projected maximum equal to authorized demand. The separate Rate M floor for eligible existing contracts with peak below 5 MW appears on p. 7. {ref('B-0076')}, revised 4 August 2026, pp. 3–5, §§5.52–5.57 · {ref('Latif et al.')}, Table 1.",9.25,12.3)
    m.heading("3  Payroll and incremental labour welfare")
    m.para(f"KPMG’s 2025 US labour benchmark is US$4m for 30 MW. C$ payroll proxy = US$4m × 1.4219 × 5.10/30 = <b>C${number(verified,'payroll_site'):,.0f}/year</b>. The 10% welfare case credits C${cad(h,'incremental_labour_income')}/year above alternative earnings. This share is assumed. KPMG includes staffing on-costs and overhead, so scaled employer costs are an imperfect earnings proxy. Geography, fixed shift coverage and facility scope weaken linear scaling. Labour already enters the C${cad(at50,'annual_nonpower_opex')}/server-year operating cost. {ref('KPMG')}, p. 5, 2025 benchmark.",9.25,12.3)
    m.heading("4  Capital recovery")
    m.para(f"Hardware = US$300,107 × 1.4422 plus C${cad(verified,'network_cad_per_server')} for two switches per 16 nodes, plus 5% installation, for <b>C${cad(verified,'installed_cad_per_server')}/server</b>. Facility = US$11.76/W × 1.4219 × 10,200 W = <b>C${cad(verified,'facility_cad_per_server')}/server</b>; includes building systems and excludes GPU equipment.",9.25,12.3)
    m.para(f"Annual cost = upfront cost × r / [1 − (1+r)<super>−n</super>], or cost/n at r = 0. At 8%, zero residual value and 6/20-year lives, recoveries are C${cad(at50,'annual_hardware')} hardware and C${cad(at50,'annual_facility')} facility per server-year. Benchmark quotes anchor costs. Networking ratios, installation, capital rate, residual value and service lives are model choices. {ref('Signal65')}, p. 6, quote dated 10 January 2025 · {ref('DirectDial')} and {ref('Turner &amp; Townsend')}, inherited 2026 benchmarks · {ref('CoreWeave')}, 2025 filing, Note 2.",9.25,12.3,gap=2)
    m.finish("Reproduce with the bundled Python scripts, inputs and source captures. The verification report derives the welfare thresholds and records source and billing limitations.")
    m.pdf.save()


if __name__ == "__main__":
    try:
        build()
    finally:
        shutil.rmtree(ROOT / "figures/.matplotlib", ignore_errors=True)
