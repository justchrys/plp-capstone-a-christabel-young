"""Analysis helpers shared by the notebooks and by src/build_reports.py."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "db" / "olist.db"
EXTRACT_DATE = pd.Timestamp("2018-08-31 23:59:59")
MIN_CELL = 30        # smallest group size we publish (small-cell suppression, see data/README.md)


def connect(db_path: str | Path = DB_PATH) -> sqlite3.Connection:
    return sqlite3.connect(db_path)


def load_queries(path: str | Path = ROOT / "sql" / "queries.sql") -> dict[str, dict]:
    """Parse sql/queries.sql into {'Q1': {'title': ..., 'sql': ...}, ...}."""
    parts = re.split(r"(?m)^-- (Q\d+) \| ", Path(path).read_text())
    out = {}
    for i in range(1, len(parts), 2):
        lines = parts[i + 1].split("\n")
        out[parts[i]] = {"title": lines[0].strip(), "sql": "\n".join(lines[1:]).strip().rstrip(";")}
    return out


def run_query(con, qid: str) -> pd.DataFrame:
    return pd.read_sql(load_queries()[qid]["sql"], con)


# ----------------------------------------------------------------------------------------
# Order-level fact table (one row per delivered order)
# ----------------------------------------------------------------------------------------
ORDER_FACT_SQL = """
SELECT o.order_id, c.customer_unique_id, c.customer_state, c.customer_city,
       o.order_purchase_timestamp AS purchased_at, o.purchase_month,
       o.delivery_days, o.delay_days, o.is_late, o.has_valid_delivery,
       SUM(i.price)        AS item_value,
       SUM(i.freight_value) AS freight,
       SUM(i.line_total)   AS revenue,
       COUNT(*)            AS n_items,
       r.review_score
FROM orders o
JOIN customers   c ON c.customer_id = o.customer_id
JOIN order_items i ON i.order_id    = o.order_id
LEFT JOIN reviews r ON r.order_id   = o.order_id
WHERE o.order_status = 'delivered'
GROUP BY o.order_id
"""


def order_fact(con) -> pd.DataFrame:
    df = pd.read_sql(ORDER_FACT_SQL, con, parse_dates=["purchased_at"])
    df["is_late"] = df["is_late"].astype("float")
    return df


def item_fact(con) -> pd.DataFrame:
    """One row per delivered order line with category and state."""
    return pd.read_sql("""
        SELECT o.order_id, o.purchase_month, c.customer_state, p.product_category_name_english AS category,
               i.price, i.freight_value, i.line_total
        FROM orders o
        JOIN customers   c ON c.customer_id = o.customer_id
        JOIN order_items i ON i.order_id    = o.order_id
        JOIN products    p ON p.product_id  = i.product_id
        WHERE o.order_status = 'delivered'""", con)


# ----------------------------------------------------------------------------------------
# RFM segmentation
# ----------------------------------------------------------------------------------------
def compute_rfm(of: pd.DataFrame, ref_date: pd.Timestamp = EXTRACT_DATE + pd.Timedelta(seconds=1)) -> pd.DataFrame:
    """Recency (days since last order), Frequency (delivered orders), Monetary (BRL revenue)
    per customer, scored 1-5 (5 = best) and mapped to named segments."""
    g = of.groupby("customer_unique_id").agg(last_order=("purchased_at", "max"), frequency=("order_id", "nunique"),
                                              monetary=("revenue", "sum"))
    g["recency_days"] = (ref_date - g["last_order"]).dt.days
    g["R"] = pd.qcut(g["recency_days"].rank(method="first"), 5, labels=[5, 4, 3, 2, 1]).astype(int)
    g["M"] = pd.qcut(g["monetary"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)

    def seg(r):
        if r.R >= 4 and r.M >= 4:
            return "Champions"
        if r.R <= 2 and r.M >= 4:
            return "At-risk high value"
        if r.frequency >= 2:
            return "Repeat buyers"
        if r.R >= 4:
            return "Recent, lower spend"
        if r.R == 3:
            return "Needs attention"
        return "Hibernating"
    g["segment"] = g.apply(seg, axis=1)
    return g.reset_index()


SEGMENT_ORDER = ["Champions", "Repeat buyers", "Recent, lower spend", "Needs attention", "At-risk high value", "Hibernating"]


def rfm_summary(rfm: pd.DataFrame) -> pd.DataFrame:
    s = rfm.groupby("segment").agg(customers=("customer_unique_id", "count"), revenue=("monetary", "sum"),
                                   avg_spend=("monetary", "mean"), avg_recency_days=("recency_days", "mean")).reindex(SEGMENT_ORDER)
    s["pct_customers"] = 100 * s["customers"] / s["customers"].sum()
    s["pct_revenue"] = 100 * s["revenue"] / s["revenue"].sum()
    return s.round(1).reset_index()


# ----------------------------------------------------------------------------------------
# KPI scorecard
# ----------------------------------------------------------------------------------------
def kpi_scorecard(con, of: pd.DataFrame) -> pd.DataFrame:
    n_all = pd.read_sql("SELECT COUNT(*) n, SUM(order_status='canceled') c FROM orders", con).iloc[0]
    valid = of[of["has_valid_delivery"] == 1]
    rev_by_state = of.groupby("customer_state")["revenue"].sum().sort_values(ascending=False)
    jan_jul = lambda y: of[(of["purchase_month"] >= f"{y}-01") & (of["purchase_month"] <= f"{y}-07")]["revenue"].sum()
    cust_orders = of.groupby("customer_unique_id")["order_id"].nunique()
    rows = [
        ("Total revenue", of["revenue"].sum(), "BRL", "Sum of price + freight over delivered orders"),
        ("Delivered orders", len(of), "orders", "Orders with status 'delivered'"),
        ("Unique customers", of["customer_unique_id"].nunique(), "customers", "Distinct pseudonymised customer_unique_id with a delivered order"),
        ("Average order value (AOV)", of["revenue"].mean(), "BRL", "Revenue / delivered orders"),
        ("Revenue growth, Jan-Jul 2018 vs Jan-Jul 2017", 100 * (jan_jul(2018) / jan_jul(2017) - 1), "%", "Same 7-month window both years to avoid seasonality and partial months"),
        ("Repeat purchase rate", 100 * (cust_orders >= 2).mean(), "%", "Customers with 2+ delivered orders / customers with 1+ delivered order"),
        ("On-time delivery rate", 100 * (1 - valid["is_late"].mean()), "%", "Delivered calendar date <= estimated date, over orders with a valid delivery date"),
        ("Average delivery time", valid["delivery_days"].mean(), "days", "Purchase to customer delivery, valid deliveries only"),
        ("Average review score", of["review_score"].mean(), "1-5", "Mean score over reviewed delivered orders"),
        ("Satisfied customers (4-5 stars)", 100 * (of["review_score"].dropna() >= 4).mean(), "%", "Share of reviewed delivered orders scoring 4 or 5"),
        ("Cancellation rate", 100 * n_all["c"] / n_all["n"], "%", "Canceled orders / all orders (any status)"),
        ("Top-3 state revenue share", 100 * rev_by_state.head(3).sum() / rev_by_state.sum(), "%", f"Revenue share of {', '.join(rev_by_state.head(3).index)}"),
    ]
    return pd.DataFrame(rows, columns=["KPI", "Value", "Unit", "Definition"])


# ----------------------------------------------------------------------------------------
# Statistical tests
# ----------------------------------------------------------------------------------------
def test_reviews_late_vs_ontime(of: pd.DataFrame, n_boot: int = 1000, seed: int = 7) -> dict:
    """Mann-Whitney U (ordinal 1-5 scores, not normal) + effect size + bootstrap CI of the mean gap."""
    d = of[(of["has_valid_delivery"] == 1) & of["review_score"].notna()]
    late, ont = d.loc[d["is_late"] == 1, "review_score"].to_numpy(), d.loc[d["is_late"] == 0, "review_score"].to_numpy()
    u, p = stats.mannwhitneyu(late, ont, alternative="two-sided")
    rbc = 2 * u / (len(late) * len(ont)) - 1          # rank-biserial correlation (negative: late scores lower)
    rng = np.random.default_rng(seed)
    diffs = np.array([rng.choice(late, len(late)).mean() - rng.choice(ont, len(ont)).mean() for _ in range(n_boot)])
    return dict(n_late=len(late), n_ontime=len(ont), mean_late=late.mean(), mean_ontime=ont.mean(),
                median_late=np.median(late), median_ontime=np.median(ont), U=u, p_value=p, rank_biserial=rbc,
                mean_diff=late.mean() - ont.mean(), ci_low=np.percentile(diffs, 2.5), ci_high=np.percentile(diffs, 97.5))


def first_order_cohort(con, horizon_days: int = 180) -> pd.DataFrame:
    """One row per customer: was the FIRST order late, and did they order again within horizon_days?
    Only customers whose first order is at least horizon_days before the extract date (avoids right-censoring)."""
    d = pd.read_sql("""
        SELECT c.customer_unique_id, o.order_purchase_timestamp AS ts, o.is_late, o.has_valid_delivery
        FROM orders o JOIN customers c ON c.customer_id = o.customer_id
        WHERE o.order_status NOT IN ('canceled', 'unavailable')""", con, parse_dates=["ts"]).sort_values("ts")
    first = d.groupby("customer_unique_id").nth(0).reset_index()
    second = d.groupby("customer_unique_id").nth(1).reset_index()[["customer_unique_id", "ts"]].rename(columns={"ts": "ts2"})
    f = first.merge(second, on="customer_unique_id", how="left")
    f = f[(f["has_valid_delivery"] == 1) & (f["ts"] <= EXTRACT_DATE - pd.Timedelta(days=horizon_days))].copy()
    f["repeat_within_horizon"] = ((f["ts2"] - f["ts"]).dt.days <= horizon_days).fillna(False).astype(int)
    f["first_order_late"] = f["is_late"].astype(int)
    return f


def test_repeat_vs_late(coh: pd.DataFrame) -> dict:
    """Chi-square test of independence + risk difference with a 95% CI."""
    ct = pd.crosstab(coh["first_order_late"], coh["repeat_within_horizon"])
    chi2, p, dof, _ = stats.chi2_contingency(ct, correction=False)
    n0, n1 = ct.loc[0].sum(), ct.loc[1].sum()
    p0, p1 = ct.loc[0, 1] / n0, ct.loc[1, 1] / n1
    se = np.sqrt(p0 * (1 - p0) / n0 + p1 * (1 - p1) / n1)
    return dict(table=ct, chi2=chi2, p_value=p, dof=dof, rate_ontime=100 * p0, rate_late=100 * p1,
                diff_pp=100 * (p1 - p0), ci_low_pp=100 * (p1 - p0 - 1.96 * se), ci_high_pp=100 * (p1 - p0 + 1.96 * se),
                relative_risk=p1 / p0, n_ontime=int(n0), n_late=int(n1))


# ----------------------------------------------------------------------------------------
# Impact scenarios (ASSUMPTION-BASED: every input that is not measured from the data is explicit)
# ----------------------------------------------------------------------------------------
def impact_scenarios(of: pd.DataFrame, rfm: pd.DataFrame, rep: dict, growth: pd.DataFrame,
                     winback_conversion=(0.02, 0.05, 0.08), late_rate_cut=1 / 3, promo_uplift=0.05) -> dict:
    """Size the three recommendations. Measured inputs come from the data; conversion rates, the
    late-rate reduction and the promotion uplift are ASSUMPTIONS and are labelled as such everywhere they are reported."""
    out = {}
    seg = rfm[rfm["segment"] == "At-risk high value"]
    aov_seg = seg["monetary"].sum() / seg["frequency"].sum()
    out["winback"] = dict(customers=len(seg), historical_revenue=seg["monetary"].sum(), avg_order_value=aov_seg,
                          scenarios={f"{c:.0%}": len(seg) * c * aov_seg for c in winback_conversion})
    valid = of[of["has_valid_delivery"] == 1]
    late_rate = valid["is_late"].mean()
    new_rate = late_rate * (1 - late_rate_cut)
    d = valid[valid["review_score"].notna()]
    p45_on = (d.loc[d["is_late"] == 0, "review_score"] >= 4).mean()
    p45_late = (d.loc[d["is_late"] == 1, "review_score"] >= 4).mean()
    avoided = len(valid) * (late_rate - new_rate)
    extra_repeat = avoided * (rep["rate_ontime"] - rep["rate_late"]) / 100
    out["delivery"] = dict(late_rate=100 * late_rate, new_late_rate=100 * new_rate, avoided_late_orders=avoided,
                           satisfied_gain_pp=100 * (late_rate - new_rate) * (p45_on - p45_late),
                           avg_score_gain=(late_rate - new_rate) * (d.loc[d["is_late"] == 0, "review_score"].mean() - d.loc[d["is_late"] == 1, "review_score"].mean()),
                           extra_repeat_customers=extra_repeat, extra_revenue=extra_repeat * of["revenue"].mean())
    top3 = growth.nlargest(3, "revenue_added")
    base = top3["rev_2018"].sum()
    out["promo"] = dict(categories=list(top3["category"]), base_revenue_jan_jul_2018=base, uplift=promo_uplift,
                        extra_revenue_per_7_months=base * promo_uplift)
    return out
