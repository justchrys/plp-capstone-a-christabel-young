"""
Build every deliverable in reports/ from the SQLite database, so each number is traceable.

Run AFTER notebooks 01-03 (the charts in reports/figures/ come from notebooks 02 and 03):
    python src/build_reports.py

Creates
    reports/executive_summary.md
    reports/visual_report.pdf
    reports/slides.pdf                (10 slides)
    reports/stakeholder_summary.xlsx  (filterable, with live formulas)
    reports/dashboard_data/*.csv      (tidy tables to connect to Looker Studio / Power BI / Tableau)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.analysis import (MIN_CELL, compute_rfm, connect, first_order_cohort, impact_scenarios, item_fact,  # noqa: E402
                          kpi_scorecard, order_fact, rfm_summary, run_query, test_repeat_vs_late,
                          test_reviews_late_vs_ontime)

REPORTS = ROOT / "reports"
FIG = REPORTS / "figures"
AUTHOR = "Your Name"          # <- replace before submitting
FIGS = {k: FIG / v for k, v in {
    "trend": "fig01_monthly_trend.png", "state": "fig02_state_revenue.png", "category": "fig03_category_revenue.png",
    "rfm": "fig04_rfm_segments.png", "delay": "fig05_delay_vs_review.png", "late_state": "fig06_late_rate_by_state.png",
    "repeat": "fig07_repeat_by_lateness.png"}.items()}

ACTIONS = {
    "Champions": "Reward and protect: early access, loyalty perks",
    "Repeat buyers": "Keep engaged; cross-sell adjacent categories",
    "Recent, lower spend": "Nurture to a second order; bundles and thresholds",
    "Needs attention": "Time-limited reminder offer before they lapse",
    "At-risk high value": "Win-back offer with a holdout group to measure lift",
    "Hibernating": "Low-cost email only; stop spending if no response",
}


def money(v: float) -> str:
    return f"{v:,.0f}"


def ptxt(p: float) -> str:
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


# ------------------------------------------------------------------------------------------------
# 1. Compute everything once
# ------------------------------------------------------------------------------------------------
def compute() -> dict:
    con = connect()
    of, items = order_fact(con), item_fact(con)
    rfm = compute_rfm(of)
    seg = rfm_summary(rfm)
    kpi = kpi_scorecard(con, of)
    k = kpi.set_index("KPI")["Value"]
    t1 = test_reviews_late_vs_ontime(of)
    t2 = test_repeat_vs_late(first_order_cohort(con))
    q3, q5, q6, q8 = (run_query(con, q) for q in ["Q3", "Q5", "Q6", "Q8"])
    imp = impact_scenarios(of, rfm, t2, q8)

    monthly = of.groupby("purchase_month").agg(orders=("order_id", "nunique"), revenue=("revenue", "sum")).reset_index()
    complete = monthly[monthly["purchase_month"] <= "2018-07"]
    st = of.groupby("customer_state").agg(revenue=("revenue", "sum")).sort_values("revenue", ascending=False)
    cat = (items.groupby("category").agg(orders=("order_id", "nunique"), revenue=("line_total", "sum")).sort_values("revenue", ascending=False))
    seg_i = seg.set_index("segment")
    shipped = pd.read_sql("SELECT COUNT(*) n FROM cleaning_log", con).iloc[0, 0]
    log = pd.read_sql("SELECT * FROM cleaning_log WHERE step <> 'summary'", con)
    return dict(con=con, of=of, items=items, rfm=rfm, seg=seg, seg_i=seg_i, kpi=kpi, k=k, t1=t1, t2=t2, q3=q3, q5=q5, q6=q6, q8=q8,
                imp=imp, monthly=monthly, complete=complete, st=st, cat=cat, log=log, n_log=shipped,
                growth_x=complete["revenue"].iloc[-1] / complete["revenue"].iloc[0], jul=complete["revenue"].iloc[-1])


# ------------------------------------------------------------------------------------------------
# 2. Executive summary (markdown)
# ------------------------------------------------------------------------------------------------
def build_exec_summary(d: dict) -> None:
    k, t1, t2, imp, seg, q3, q6, q8 = d["k"], d["t1"], d["t2"], d["imp"], d["seg_i"], d["q3"], d["q6"], d["q8"]
    w, dl, pr = imp["winback"], imp["delivery"], imp["promo"]
    top3_state = d["st"].head(3)
    risk = seg.loc["At-risk high value"]
    champ = seg.loc["Champions"]
    worst = q6.head(4)
    growth3 = q8.nlargest(3, "revenue_added")
    best_state_late = q3.set_index("state").loc["SP", "late_pct"]
    pct_once = 100 - k["Repeat purchase rate"]
    q7 = run_query(d["con"], "Q7")
    ret_share = q7[q7["purchase_month"] <= "2018-07"]["returning_share_pct"].iloc[-1]
    text = f"""# Executive Summary: where should the next promotion budget go?

**For:** Head of Marketing & Commerce  |  **Analyst:** Chr1stabel Young  |  **Data:** marketplace orders, Jan 2017 – Aug 2018 ({len(d['of']):,} delivered orders, {int(k['Unique customers']):,} customers)
**Data note:** the dataset is a synthetic, Olist-schema demonstration set (see Limitations). Methods and code are reproducible; findings describe this dataset only.

## The Big Idea
**Acquisition has been the engine; retention is the opportunity.** Monthly revenue grew about {d['growth_x']:.0f}x between January 2017 and July 2018, yet {pct_once:.0f}% of customers have bought only once. The next promotion budget will earn more by **winning back high-value customers who went quiet** and **backing the categories that are already growing**, while fixing the late deliveries that make customers leave unhappy and not return.

## Key findings
1. **Growth is strong but concentrated.** Revenue in Jan–Jul 2018 was {k['Revenue growth, Jan-Jul 2018 vs Jan-Jul 2017']:.0f}% above the same months of 2017. {', '.join(top3_state.index)} generate {100 * top3_state['revenue'].sum() / d['st']['revenue'].sum():.0f}% of revenue and the top ten categories {d['cat']['revenue'].head(10).sum() / d['cat']['revenue'].sum() * 100:.0f}%.
2. **The categories adding the most revenue are {growth3.iloc[0]['category']}, {growth3.iloc[1]['category']} and {growth3.iloc[2]['category']}** (+BRL {money(growth3['revenue_added'].iloc[0] / 1000)}k, +{money(growth3['revenue_added'].iloc[1] / 1000)}k and +{money(growth3['revenue_added'].iloc[2] / 1000)}k year-on-year, all above 250% growth).
3. **Customers rarely return.** Only {k['Repeat purchase rate']:.1f}% of customers have ordered twice, and returning customers account for just {ret_share:.1f}% of July 2018 revenue.
4. **{int(risk['customers']):,} high-value customers have lapsed.** The "At-risk high value" segment is {risk['pct_customers']:.0f}% of customers and {risk['pct_revenue']:.0f}% of historical revenue; their last order was on average {risk['avg_recency_days']:.0f} days before the data ends. Champions (recent, high-value) are another {champ['pct_revenue']:.0f}% of revenue.
5. **Late delivery drives unhappy customers and lost repeat business.** {k['On-time delivery rate']:.0f}% of orders arrive on time, but late rates reach {worst.iloc[0]['late_pct']:.0f}% in {worst.iloc[0]['state']}, {worst.iloc[1]['late_pct']:.0f}% in {worst.iloc[1]['state']}, {worst.iloc[2]['late_pct']:.0f}% in {worst.iloc[2]['state']} and {worst.iloc[3]['late_pct']:.0f}% in {worst.iloc[3]['state']} (São Paulo: {best_state_late:.1f}%).
   - Late orders average **{t1['mean_late']:.2f} stars versus {t1['mean_ontime']:.2f}** on time (difference {t1['mean_diff']:.2f}, 95% CI {t1['ci_low']:.2f} to {t1['ci_high']:.2f}; Mann-Whitney U, {ptxt(t1['p_value'])}; large effect, rank-biserial r = {t1['rank_biserial']:.2f}).
   - Customers whose **first order was late** reordered within 180 days **{t2['rate_late']:.1f}% of the time versus {t2['rate_ontime']:.1f}%** after an on-time first order ({t2['diff_pp']:.1f} percentage points, 95% CI {t2['ci_low_pp']:.1f} to {t2['ci_high_pp']:.1f}; chi-square, {ptxt(t2['p_value'])}).

## Recommendations
| # | Action | Who / when | Target and expected impact (assumption-based) |
|---|---|---|---|
| 1 | **Win back the {int(w['customers']):,} "At-risk high value" customers** with a targeted offer. Keep a 10% holdout group to measure true lift. | CRM / Marketing; pilot in the next campaign cycle | Reactivate **5%** (~{int(w['customers'] * 0.05):,} customers): about **+BRL {money(w['scenarios']['5%'])}** (range BRL {money(w['scenarios']['2%'])}–{money(w['scenarios']['8%'])} at 2–8%) |
| 2 | **Put the next promotion budget into {', '.join(pr['categories'])}**, launching first in SP, RJ and MG where delivery is fastest and a late order is least likely. | Category managers; next promotion | A **5% uplift** on these categories' Jan–Jul 2018 revenue of BRL {money(pr['base_revenue_jan_jul_2018'])} is about **+BRL {money(pr['extra_revenue_per_7_months'])}** per 7 months |
| 3 | **Fix delivery in {', '.join(worst['state'])}**: renegotiate carriers on these routes, or set more realistic promised dates, because the penalty comes from missing the promise, not from how slow delivery is. | Operations / Logistics; this quarter | Cut the national late rate by one third ({dl['late_rate']:.1f}% to {dl['new_late_rate']:.1f}%): about **+{dl['satisfied_gain_pp']:.1f} points** of 4–5 star reviews and +{dl['avg_score_gain']:.2f} average score |

## Business impact
Central case for the two revenue levers over roughly seven months is about **BRL {money(w['scenarios']['5%'] + pr['extra_revenue_per_7_months'])}**, roughly {100 * (w['scenarios']['5%'] + pr['extra_revenue_per_7_months']) / d['jul']:.0f}% of one month's revenue ({money(d['jul'])} in July 2018). That is meaningful but modest, which is the honest message: **delivery improvements are chiefly a satisfaction and brand lever** (direct repeat revenue only about BRL {money(dl['extra_revenue'])}, because few customers repeat), while **retention is the larger lever**. Success measures: reactivation rate versus holdout, repeat purchase rate (now {k['Repeat purchase rate']:.1f}%), on-time rate (now {k['On-time delivery rate']:.1f}%) and average review score (now {k['Average review score']:.2f}).

## Limitations
- **Synthetic data.** The relationships were built into the generator; results show the method, not facts about a real retailer. Re-run the pipeline on the real Olist files for real findings.
- **Association, not proof.** Late orders may differ in unmeasured ways; the gap persists within each large state, which reduces but does not remove this risk.
- **Assumptions drive the impact figures.** Conversion (2–8%), promotion uplift (5%) and late-rate reduction (one third) are assumptions; a controlled pilot would measure them. No cost data was available, so this is revenue impact, not profit or ROI.
- **Incomplete final month.** August 2018 is excluded from trend statements because many of its orders were still in transit.
- **Relative segments.** RFM segments use quintiles, so "at risk" is relative to this customer base, not an absolute threshold.
"""
    (REPORTS / "executive_summary.md").write_text(text, encoding="utf-8")
    print("wrote executive_summary.md", len(text.split()), "words")


# ------------------------------------------------------------------------------------------------
# 3. Visual report (PDF, 2 pages)
# ------------------------------------------------------------------------------------------------
def build_visual_report(d: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.image as mpimg
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.gridspec import GridSpec

    from src import viz
    viz.apply_style()
    k = d["k"]

    def show(ax, key):
        ax.imshow(mpimg.imread(FIGS[key])); ax.axis("off")

    with PdfPages(REPORTS / "visual_report.pdf") as pdf:
        # page 1: performance
        fig = plt.figure(figsize=(16.5, 11.7))
        fig.suptitle("Retail performance: strong growth, concentrated in a few states and categories", x=0.04, ha="left", fontsize=20, fontweight="bold", color=viz.NAVY)
        fig.text(0.04, 0.93, "Delivered orders, Jan 2017 – Aug 2018 (synthetic Olist-schema data). Revenue = item price + freight.", fontsize=11, color="#555")
        tiles = [("Revenue", f"BRL {k['Total revenue'] / 1e6:.2f}M"), ("Delivered orders", f"{int(k['Delivered orders']):,}"),
                 ("Avg order value", f"BRL {k['Average order value (AOV)']:.0f}"), ("On-time delivery", f"{k['On-time delivery rate']:.1f}%"),
                 ("Avg review score", f"{k['Average review score']:.2f} / 5"), ("Repeat purchase rate", f"{k['Repeat purchase rate']:.1f}%")]
        gs = GridSpec(3, 6, figure=fig, left=0.04, right=0.96, top=0.90, bottom=0.04, hspace=0.12, wspace=0.12, height_ratios=[0.16, 0.45, 0.45])
        for i, (lab, val) in enumerate(tiles):
            ax = fig.add_subplot(gs[0, i]); ax.axis("off")
            ax.add_patch(plt.Rectangle((0, 0), 1, 1, transform=ax.transAxes, color="#EEF1F5"))
            ax.text(0.5, 0.60, val, ha="center", va="center", fontsize=22, fontweight="bold", color=viz.NAVY, transform=ax.transAxes)
            ax.text(0.5, 0.22, lab, ha="center", va="center", fontsize=11, color="#555", transform=ax.transAxes)
        show(fig.add_subplot(gs[1, :]), "trend")
        show(fig.add_subplot(gs[2, :3]), "state")
        show(fig.add_subplot(gs[2, 3:]), "category")
        pdf.savefig(fig); plt.close(fig)

        # page 2: customers and delivery
        fig = plt.figure(figsize=(16.5, 11.7))
        fig.suptitle("Customers and delivery: retention is the opportunity, late delivery is the leak", x=0.04, ha="left", fontsize=20, fontweight="bold", color=viz.NAVY)
        gs = GridSpec(2, 2, figure=fig, left=0.04, right=0.96, top=0.91, bottom=0.04, hspace=0.08, wspace=0.08)
        for (r, c), key in zip([(0, 0), (0, 1), (1, 0), (1, 1)], ["rfm", "late_state", "delay", "repeat"]):
            show(fig.add_subplot(gs[r, c]), key)
        pdf.savefig(fig); plt.close(fig)
    print("wrote visual_report.pdf")


# ------------------------------------------------------------------------------------------------
# 4. Slides (max 10) with reportlab
# ------------------------------------------------------------------------------------------------
def build_slides(d: dict) -> None:
    from reportlab.lib.colors import HexColor, white
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    from reportlab.platypus import Paragraph

    W, H = 960, 540
    NAVY, ORANGE, GREY, INK, PALE = HexColor("#1F3A5F"), HexColor("#E8743B"), HexColor("#6B7785"), HexColor("#222B36"), HexColor("#EEF1F5")
    k, t1, t2, imp, seg = d["k"], d["t1"], d["t2"], d["imp"], d["seg_i"]
    w, dl, pr = imp["winback"], imp["delivery"], imp["promo"]
    worst = d["q6"].head(4)
    c = canvas.Canvas(str(REPORTS / "slides.pdf"), pagesize=(W, H))
    c.setTitle("PLP Capstone Track A: where should the next promotion budget go?"); c.setAuthor(AUTHOR)
    page = {"n": 0}

    def para(text, x, y_top, width, size=16, color=INK, bold=False, leading=None):
        st = ParagraphStyle("p", fontName="Helvetica-Bold" if bold else "Helvetica", fontSize=size, leading=leading or size * 1.32, textColor=color)
        p = Paragraph(text, st); _, h = p.wrap(width, 2000); p.drawOn(c, x, y_top - h); return h

    def bullets(items, x, y_top, width, size=16, gap=9):
        y = y_top
        for it in items:
            h = para("•&nbsp;&nbsp;" + it, x, y, width, size); y -= h + gap
        return y

    def image(path, x, y, bw, bh):
        iw, ih = ImageReader(str(path)).getSize(); s = min(bw / iw, bh / ih)
        c.drawImage(str(path), x + (bw - iw * s) / 2, y + (bh - ih * s) / 2, iw * s, ih * s, mask="auto")

    def new_slide(title):
        if page["n"]:
            c.showPage()
        page["n"] += 1
        c.setFillColor(white); c.rect(0, 0, W, H, fill=1, stroke=0)
        para(title, 44, H - 30, W - 88, size=25, color=NAVY, bold=True, leading=30)
        c.setFillColor(ORANGE); c.rect(44, H - 96, 70, 4, fill=1, stroke=0)
        c.setFillColor(GREY); c.setFont("Helvetica", 10)
        c.drawString(44, 20, f"Capstone Track A  |  {AUTHOR}"); c.drawRightString(W - 44, 20, str(page["n"]))

    def callout(x, y, bw, bh, big, small):
        c.setFillColor(PALE); c.roundRect(x, y, bw, bh, 8, fill=1, stroke=0)
        para(big, x + 14, y + bh - 10, bw - 28, size=26, color=NAVY, bold=True)
        para(small, x + 14, y + bh - 50, bw - 28, size=12, color=INK)

    # 1 title
    c.setFillColor(NAVY); c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setFillColor(ORANGE); c.rect(60, 300, 90, 6, fill=1, stroke=0); page["n"] = 1
    para("Where should the next promotion budget go?", 60, 460, 840, size=40, color=white, bold=True, leading=46)
    para("Growing revenue and keeping high-value customers in an online marketplace", 60, 280, 840, size=20, color=HexColor("#C9D3E0"))
    para(f"{AUTHOR}  |  PLP Data Analytics Capstone, Track A: Retail & E-commerce<br/>Data: Olist-schema marketplace orders, Jan 2017 – Aug 2018 (synthetic demonstration set)", 60, 150, 840, size=14, color=HexColor("#C9D3E0"))

    # 2 problem
    new_slide("The decision: which customers, categories and regions get the next promotion?")
    para("<b>Stakeholder:</b> Head of Marketing & Commerce<br/><b>Decision:</b> where to spend the next promotion budget, and who gets a win-back offer", 44, H - 112, 420, size=15)
    para("<b>Questions</b>", 44, H - 190, 420, size=15, color=ORANGE)
    bullets(["Which products, regions and months drive growth?", "Who are the most valuable customers, and who is lapsing?", "Does late delivery hurt satisfaction and repeat purchase?", "Where should the promotion go?"], 44, H - 215, 420, size=14, gap=6)
    c.setFillColor(PALE); c.roundRect(500, 150, 416, 290, 10, fill=1, stroke=0)
    para("<b>How success is measured</b>", 520, 425, 380, size=15, color=ORANGE)
    bullets(["Name 2–3 specific target segments, categories or regions", "Quantify the revenue at stake for each", "Every number reproducible from the public repository", "Findings backed by a correctly interpreted statistical test"], 520, 395, 380, size=14, gap=8)

    # 3 data + approach
    new_slide("The data: 8 related tables, cleaned with a logged, reusable pipeline")
    callout(44, 330, 200, 100, f"{len(d['of']):,}", "delivered orders analysed")
    callout(260, 330, 200, 100, f"{d['n_log'] and len(d['log'])}", "cleaning actions, each logged with a reason")
    callout(476, 330, 200, 100, "6 / 6", "quality dimensions audited before and after")
    callout(692, 330, 224, 100, "0", "original customer IDs, zip codes or comments kept")
    bullets(["<b>Prepare:</b> audit completeness, validity, accuracy, consistency, uniqueness, timeliness; clean with <font name='Courier'>clean_olist()</font>; load to SQLite",
             "<b>Analyse:</b> 9 SQL queries (joins, HAVING, window functions), EDA, RFM, KPI scorecard, two statistical tests",
             "<b>Share:</b> dashboard, executive summary, Excel pack for stakeholders",
             "<b>Privacy:</b> customer ID re-hashed, zip dropped, free-text reviews removed, published tables aggregated"], 44, 300, 872, size=14, gap=8)

    # 4 growth
    new_slide(f"Revenue grew about {d['growth_x']:.0f}x in 18 months, led by acquisition")
    image(FIGS["trend"], 44, 70, 620, 360)
    callout(690, 330, 226, 100, f"+{k['Revenue growth, Jan-Jul 2018 vs Jan-Jul 2017']:.0f}%", "revenue, Jan–Jul 2018 vs Jan–Jul 2017")
    callout(690, 210, 226, 100, f"{k['Repeat purchase rate']:.1f}%", "of customers ordered more than once")
    para("November 2017 is a promotion spike, not a new baseline; August 2018 is left out because its orders were still in transit.", 690, 190, 226, size=12, color=GREY)

    # 5 where revenue comes from
    top3 = d["st"].head(3)
    new_slide(f"Revenue is concentrated: three states earn {100 * top3['revenue'].sum() / d['st']['revenue'].sum():.0f}%, ten categories earn {100 * d['cat']['revenue'].head(10).sum() / d['cat']['revenue'].sum():.0f}%")
    image(FIGS["category"], 44, 150, 872, 290)
    para(f"{', '.join(top3.index)} generate {100 * top3['revenue'].sum() / d['st']['revenue'].sum():.0f}% of revenue. Watches & gifts, health & beauty and sports & leisure added the most revenue year-on-year (all above 250% growth).", 44, 135, 872, size=14, color=INK)

    # 6 customers
    risk = seg.loc["At-risk high value"]; champ = seg.loc["Champions"]
    new_slide(f"{int(risk['customers']):,} high-value customers have gone quiet: {risk['pct_revenue']:.0f}% of historical revenue")
    image(FIGS["rfm"], 44, 80, 600, 350)
    callout(670, 330, 246, 100, f"{risk['avg_recency_days']:.0f} days", "average time since their last order")
    callout(670, 210, 246, 100, f"{champ['pct_revenue']:.0f}%", "of revenue from Champions: recent, high spend")
    para("RFM: Recency, Frequency, Monetary value, scored by quintile per customer.", 670, 190, 246, size=12, color=GREY)

    # 7 delivery vs reviews
    new_slide(f"Late delivery costs {abs(t1['mean_diff']):.1f} review stars, and it is worst in a few states")
    image(FIGS["delay"], 44, 250, 450, 190)
    image(FIGS["late_state"], 500, 80, 420, 360)
    bullets([f"Late: <b>{t1['mean_late']:.2f}</b> stars vs <b>{t1['mean_ontime']:.2f}</b> on time", f"Mann-Whitney U, {ptxt(t1['p_value'])}; effect r = {t1['rank_biserial']:.2f}", f"95% CI of the gap: {t1['ci_low']:.2f} to {t1['ci_high']:.2f}", "The gap holds within each large state"], 44, 235, 440, size=13, gap=5)

    # 8 repeat
    new_slide(f"A late first order cuts repeat purchase by about {100 * (1 - t2['relative_risk']):.0f}%")
    image(FIGS["repeat"], 44, 80, 430, 350)
    bullets([f"Reordered within 180 days: <b>{t2['rate_late']:.1f}%</b> after a late first order vs <b>{t2['rate_ontime']:.1f}%</b> after an on-time one", f"Difference {t2['diff_pp']:.1f} points (95% CI {t2['ci_low_pp']:.1f} to {t2['ci_high_pp']:.1f}); chi-square, {ptxt(t2['p_value'])}",
             "Same conclusion with 90- and 270-day windows", "Association in observational data, not proof of cause"], 500, 410, 416, size=14, gap=9)

    # 9 recommendations
    new_slide("Three recommendations, sized with explicit assumptions")
    cards = [("1  Win back", f"Offer to the {int(w['customers']):,} at-risk high-value customers; keep a 10% holdout.", f"≈ +BRL {money(w['scenarios']['5%'])}".replace("≈", "~"), "at 5% reactivation (2–8%: BRL " + f"{money(w['scenarios']['2%'])}–{money(w['scenarios']['8%'])})"),
             ("2  Back growth", f"Put the next promotion into {', '.join(x.replace('_', ' ') for x in pr['categories'])}; launch in SP, RJ, MG first.", f"~ +BRL {money(pr['extra_revenue_per_7_months'])}", "per 7 months at a 5% uplift"),
             ("3  Fix delivery", f"Carrier or promised-date fixes in {', '.join(worst['state'])}.", f"+{dl['satisfied_gain_pp']:.1f} pts", f"4–5 star reviews if late rate falls {dl['late_rate']:.1f}% to {dl['new_late_rate']:.1f}%; direct revenue only ~BRL {money(dl['extra_revenue'])}")]
    for i, (h, body, big, small) in enumerate(cards):
        x = 44 + i * 292
        c.setFillColor(PALE); c.roundRect(x, 90, 276, 340, 10, fill=1, stroke=0)
        para(h, x + 16, 415, 244, size=18, color=ORANGE, bold=True)
        para(body, x + 16, 380, 244, size=14)
        para(big, x + 16, 270, 244, size=28, color=NAVY, bold=True)
        para(small, x + 16, 225, 244, size=12, color=INK)
    para("Impact figures are assumption-based scenarios, not forecasts; a controlled pilot would measure them.", 44, 72, 872, size=12, color=GREY)

    # 10 limitations
    new_slide("Limitations and next steps")
    bullets(["<b>Synthetic data:</b> patterns were designed into the generator, so results demonstrate the method; re-run on the real Olist files for real findings",
             "<b>Association, not causation:</b> late orders may differ in unmeasured ways",
             "<b>Assumptions:</b> conversion, uplift and late-rate reduction are inputs to test in a pilot; no cost data, so revenue impact, not ROI",
             "<b>Data window:</b> final month excluded; RFM segments are relative (quintiles)"], 44, H - 112, 872, size=15, gap=10)
    c.setFillColor(PALE); c.roundRect(44, 70, 872, 120, 10, fill=1, stroke=0)
    para("<b>Next:</b> run the win-back pilot with a holdout; add margin data to move from revenue to profit; model delivery by seller and carrier; connect the dashboard to live data.", 62, 175, 836, size=15)
    c.save()
    print("wrote slides.pdf", page["n"], "slides")


# ------------------------------------------------------------------------------------------------
# 5. Stakeholder Excel pack (live formulas, filters)
# ------------------------------------------------------------------------------------------------
def build_excel(d: dict) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    of, items = d["of"], d["items"]
    HDR = PatternFill("solid", start_color="1F3A5F"); HF = Font(name="Arial", bold=True, color="FFFFFF", size=10)
    BF = Font(name="Arial", size=10); BOLD = Font(name="Arial", size=10, bold=True)
    thin = Side(style="thin", color="D9DEE4")
    wb = Workbook()

    def sheet(name, headers, rows, formats, widths, total_cols=None, formula_cols=None, note=None):
        """rows: list of lists. formula_cols: {col_index: lambda r -> formula string}. total_cols: {col_index: 'sum'}"""
        ws = wb.create_sheet(name)
        ws.append(headers)
        for cidx in range(1, len(headers) + 1):
            cell = ws.cell(1, cidx); cell.fill, cell.font = HDR, HF
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[1].height = 32
        for i, row in enumerate(rows, start=2):
            vals = list(row)
            for ci, fn in (formula_cols or {}).items():
                vals[ci] = fn(i)
            ws.append(vals)
        last = len(rows) + 1
        for r in range(2, last + 1):
            for ci in range(len(headers)):
                cell = ws.cell(r, ci + 1); cell.font = BF; cell.border = Border(bottom=thin)
                if formats[ci]:
                    cell.number_format = formats[ci]
        if total_cols:
            tr = last + 2
            ws.cell(tr, 1, "Total (follows the filter)").font = BOLD
            for ci, kind in total_cols.items():
                col = get_column_letter(ci + 1)
                f = f"=SUBTOTAL(109,{col}2:{col}{last})" if kind == "sum" else kind(tr, last)
                cell = ws.cell(tr, ci + 1, f); cell.font = BOLD; cell.number_format = formats[ci] or "General"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{last}"
        ws.freeze_panes = "B2"
        for i, wd in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = wd
        if note:
            ws.cell(last + (4 if total_cols else 2), 1, note).font = Font(name="Arial", size=9, italic=True, color="666666")
        return ws, last

    # --- Read me
    ws = wb.active; ws.title = "Read me"
    lines = [("Stakeholder summary: marketplace performance, Jan 2017 – Aug 2018", True),
             ("Prepared for: Head of Marketing & Commerce", False), (f"Analyst: {AUTHOR}", False), ("", False),
             ("How to use: every sheet has filters on the header row (use the drop-down arrows). Total rows use SUBTOTAL, so they update when you filter.", False),
             ("Revenue = item price + freight, delivered orders only. Late = delivered calendar date after the estimated date.", False),
             ("Shares, averages and growth are live formulas; change a filter and read the Total row.", False),
             ("Privacy: aggregated figures only. No customer identifiers. Groups with fewer than 30 orders are merged into 'Other' (small-cell suppression).", False),
             ("Data: synthetic Olist-schema demonstration set (see data/README.md). Do not treat figures as real business results.", False),
             ("2018-08 is flagged incomplete: orders still in transit at the extract date are not counted as delivered revenue.", False), ("", False),
             ("Sheets: KPI scorecard | Monthly trend | By state | By category | Customer segments | Delivery vs reviews", False)]
    for i, (t, b) in enumerate(lines, start=1):
        ws.cell(i, 1, t).font = Font(name="Arial", size=14 if b else 10, bold=b, color="1F3A5F" if b else "000000")
    ws.column_dimensions["A"].width = 130

    # --- KPI
    kp = d["kpi"]
    sheet("KPI scorecard", ["KPI", "Value", "Unit", "Definition"],
          [[r.KPI, round(float(r.Value), 2), r.Unit, r.Definition] for r in kp.itertuples()],
          [None, "#,##0.00", None, None], [44, 16, 12, 90])

    # --- Monthly
    m = d["monthly"].copy()
    m["note"] = np.where(m["purchase_month"] > "2018-07", "Incomplete: orders still in transit", "")
    rows = [[r.purchase_month, int(r.orders), round(float(r.revenue), 2), None, None, r.note] for r in m.itertuples()]
    sheet("Monthly trend", ["Month", "Delivered orders", "Revenue (BRL)", "Avg order value (BRL)", "Revenue growth vs previous month", "Note"], rows,
          [None, "#,##0", "#,##0", "#,##0.00", "0.0%", None], [12, 16, 16, 18, 20, 36],
          formula_cols={3: lambda r: f"=IFERROR(C{r}/B{r},0)", 4: lambda r: ("" if r == 2 else f"=IFERROR(C{r}/C{r - 1}-1,0)")},
          total_cols={1: "sum", 2: "sum", 3: lambda tr, last: f"=IFERROR(C{tr}/B{tr},0)"})

    # --- State (merge groups under MIN_CELL orders)
    g = of.groupby("customer_state").agg(orders=("order_id", "count"), revenue=("revenue", "sum"), valid=("has_valid_delivery", "sum"),
                                         late=("is_late", "sum"), days=("delivery_days", "sum")).reset_index()
    small = g["orders"] < MIN_CELL
    other = g[small].drop(columns="customer_state").sum().to_frame().T.assign(customer_state=f"Other (groups under {MIN_CELL} orders)") if small.any() else None
    g = pd.concat([g[~small].sort_values("revenue", ascending=False), other]) if other is not None else g.sort_values("revenue", ascending=False)
    rows = [[r.customer_state, int(r.orders), round(float(r.revenue), 2), None, None, round(float(r.days / r.valid), 1) if r.valid else None,
             round(float(r.late / r.valid), 4) if r.valid else None] for r in g.itertuples()]
    n_rows = len(rows)
    sheet("By state", ["State", "Delivered orders", "Revenue (BRL)", "Share of revenue", "Avg order value (BRL)", "Avg delivery days", "Late delivery rate"], rows,
          [None, "#,##0", "#,##0", "0.0%", "#,##0.00", "0.0", "0.0%"], [34, 16, 16, 16, 20, 18, 18],
          formula_cols={3: lambda r: f"=IFERROR(C{r}/SUM(C$2:C${n_rows + 1}),0)", 4: lambda r: f"=IFERROR(C{r}/B{r},0)"},
          total_cols={1: "sum", 2: "sum", 3: "sum", 4: lambda tr, last: f"=IFERROR(C{tr}/B{tr},0)"})

    # --- Category
    cat = d["cat"].copy()
    ja = lambda y: items[(items["purchase_month"] >= f"{y}-01") & (items["purchase_month"] <= f"{y}-07")].groupby("category")["line_total"].sum()
    cat["r17"], cat["r18"] = ja(2017), ja(2018)
    cat = cat[cat["orders"] >= MIN_CELL]
    rows = [[i, int(r.orders), round(float(r.revenue), 2), None, None, round(float(r.r17), 2) if pd.notna(r.r17) else 0, round(float(r.r18), 2) if pd.notna(r.r18) else 0, None]
            for i, r in cat.iterrows()]
    n_rows = len(rows)
    sheet("By category", ["Category", "Delivered orders", "Revenue (BRL)", "Share of revenue", "Avg revenue per order (BRL)", "Revenue Jan–Jul 2017", "Revenue Jan–Jul 2018", "Year-on-year growth"], rows,
          [None, "#,##0", "#,##0", "0.0%", "#,##0.00", "#,##0", "#,##0", "0%"], [34, 16, 16, 16, 22, 20, 20, 18],
          formula_cols={3: lambda r: f"=IFERROR(C{r}/SUM(C$2:C${n_rows + 1}),0)", 4: lambda r: f"=IFERROR(C{r}/B{r},0)",
                        7: lambda r: f'=IF(F{r}>=20000,G{r}/F{r}-1,"n/a (small base)")'},
          total_cols={1: "sum", 2: "sum", 5: "sum", 6: "sum"},
          note="Orders are counted once per category an order contains, so category order counts can add up to more than total orders. Growth is shown only where the 2017 base is at least BRL 20,000.")

    # --- Segments
    s = d["seg"]
    rows = [[r.segment, int(r.customers), None, round(float(r.revenue), 2), None, None, round(float(r.avg_recency_days), 0), ACTIONS[r.segment]] for r in s.itertuples()]
    n_rows = len(rows)
    sheet("Customer segments", ["Segment (RFM)", "Customers", "Share of customers", "Revenue (BRL)", "Share of revenue", "Avg spend per customer (BRL)", "Avg days since last order", "Suggested action"], rows,
          [None, "#,##0", "0.0%", "#,##0", "0.0%", "#,##0.00", "#,##0", None], [24, 14, 18, 16, 16, 24, 22, 60],
          formula_cols={2: lambda r: f"=IFERROR(B{r}/SUM(B$2:B${n_rows + 1}),0)", 4: lambda r: f"=IFERROR(D{r}/SUM(D$2:D${n_rows + 1}),0)", 5: lambda r: f"=IFERROR(D{r}/B{r},0)"},
          total_cols={1: "sum", 3: "sum"},
          note="Segments are quintile-based and relative to this customer base. Customer = pseudonymised customer_unique_id; no identifiers are included here.")

    # --- Delivery vs reviews
    q5 = d["q5"]
    rows = [[r.delivery_outcome[3:], int(r.reviewed_orders), round(float(r.avg_review_score), 2), round(float(r.pct_1_2_star) / 100, 4)] for r in q5.itertuples()]
    sheet("Delivery vs reviews", ["Delivery outcome", "Reviewed orders", "Average review score", "Share of 1–2 star reviews"], rows,
          [None, "#,##0", "0.00", "0.0%"], [28, 18, 22, 26], total_cols={1: "sum"})

    wb.save(REPORTS / "stakeholder_summary.xlsx")
    print("wrote stakeholder_summary.xlsx (run recalc to cache formula values)")


# ------------------------------------------------------------------------------------------------
# 6. Dashboard data (tidy, aggregated, no customer identifiers)
# ------------------------------------------------------------------------------------------------
STATE_NAMES = {"SP": "Sao Paulo", "RJ": "Rio de Janeiro", "MG": "Minas Gerais", "RS": "Rio Grande do Sul", "PR": "Parana", "SC": "Santa Catarina", "BA": "Bahia"}


def build_dashboard_data(d: dict) -> None:
    out = REPORTS / "dashboard_data"; out.mkdir(exist_ok=True)
    of, items = d["of"], d["items"]
    top_states = list(d["st"].head(7).index)
    top_cats = list(d["cat"].head(10).index)
    it = items.assign(state_group=np.where(items["customer_state"].isin(top_states), items["customer_state"], "Other states"),
                      category_group=np.where(items["category"].isin(top_cats), items["category"], "Other categories"))
    it["month"] = pd.to_datetime(it["purchase_month"] + "-01")
    fact = it.groupby(["month", "state_group", "category_group"]).agg(order_lines=("order_id", "count"), revenue=("line_total", "sum")).reset_index()
    fact["revenue"] = fact["revenue"].round(2)
    fact.to_csv(out / "sales_by_month_state_category.csv", index=False)

    o = of.assign(state_group=np.where(of["customer_state"].isin(top_states), of["customer_state"], "Other states"))
    o["month"] = pd.to_datetime(o["purchase_month"] + "-01")
    v = o[o["has_valid_delivery"] == 1]
    dl = o.groupby(["month", "state_group"]).agg(delivered_orders=("order_id", "count"), revenue=("revenue", "sum")).reset_index()
    vv = v.groupby(["month", "state_group"]).agg(valid_deliveries=("order_id", "count"), late_deliveries=("is_late", "sum"), delivery_days_sum=("delivery_days", "sum")).reset_index()
    rv = o[o["review_score"].notna()].groupby(["month", "state_group"]).agg(reviews=("review_score", "count"), review_score_sum=("review_score", "sum")).reset_index()
    fact2 = dl.merge(vv, how="left", on=["month", "state_group"]).merge(rv, how="left", on=["month", "state_group"]).fillna(0)
    fact2["state_iso"] = fact2["state_group"].map(lambda s: f"BR-{s}" if len(s) == 2 else "")
    fact2["revenue"] = fact2["revenue"].round(2)
    fact2.to_csv(out / "delivery_by_month_state.csv", index=False)

    s = d["seg"].copy(); s["suggested_action"] = s["segment"].map(ACTIONS)
    s.to_csv(out / "customer_segments.csv", index=False)
    d["kpi"].to_csv(out / "kpi_scorecard.csv", index=False)
    print("wrote dashboard_data/*.csv")


def main() -> None:
    missing = [str(p.name) for p in FIGS.values() if not p.exists()]
    if missing:
        sys.exit(f"Missing figures {missing}. Run notebooks 01, 02 and 03 first (they create reports/figures/).")
    d = compute()
    build_exec_summary(d)
    build_dashboard_data(d)
    build_visual_report(d)
    build_slides(d)
    build_excel(d)


if __name__ == "__main__":
    main()
