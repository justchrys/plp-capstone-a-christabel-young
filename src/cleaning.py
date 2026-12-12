"""
Reusable cleaning pipeline for Olist-schema e-commerce data.

Public API
    load_raw(raw_dir)                 -> dict of raw DataFrames
    quality_audit(tables)             -> DataFrame (six data-quality dimensions)
    clean_olist(raw, ...)             -> (clean_tables: dict, cleaning_log: DataFrame)
    load_to_sqlite(clean, log, path)  -> None

Every cleaning decision is written to the cleaning log with the number of rows
affected, the action taken and the reason, so the process is auditable.
"""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------------------
# Configuration (business rules are explicit and easy to change)
# --------------------------------------------------------------------------------------
RAW_FILES = {
    "customers": "olist_customers_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "translation": "product_category_name_translation.csv",
}
VALID_STATES = {
    "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB", "PE",
    "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO",
}
EXTRACT_DATE = pd.Timestamp("2018-08-31 23:59:59")   # date the data extract was taken
MAX_PLAUSIBLE_PRICE = 10_000.0                       # BRL; above this is treated as an entry error
PAYMENT_TOLERANCE = 1.00                             # BRL tolerance when reconciling payments to items
ORDER_TS_COLS = ["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
                 "order_delivered_customer_date", "order_estimated_delivery_date"]


# --------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------
def load_raw(raw_dir: str | Path) -> dict[str, pd.DataFrame]:
    raw_dir = Path(raw_dir)
    return {k: pd.read_csv(raw_dir / f) for k, f in RAW_FILES.items()}


def normalise_text(s: pd.Series) -> pd.Series:
    """lower-case, strip accents, collapse whitespace (used for city names)."""
    def _n(x):
        if pd.isna(x):
            return x
        x = unicodedata.normalize("NFKD", str(x)).encode("ascii", "ignore").decode()
        return re.sub(r"\s+", " ", x).strip().lower()
    return s.map(_n)


def variant_spellings(s: pd.Series) -> pd.Series:
    """True where a value is NOT the most common spelling of its normalised form
    (e.g. 'SAO PAULO ' or 'Sao Paulo' when 'São Paulo' is the modal spelling)."""
    s = s.dropna()
    norm = normalise_text(s)
    modal = s.groupby(norm).agg(lambda x: x.mode().iloc[0])
    return s != norm.map(modal)


def pseudonymise(s: pd.Series, salt: str) -> pd.Series:
    """Salted SHA-256, truncated to 16 hex chars. Same input -> same pseudonym, so joins still work."""
    return s.map(lambda v: hashlib.sha256(f"{salt}{v}".encode()).hexdigest()[:16] if pd.notna(v) else v)


class CleaningLog:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, table: str, step: str, issue: str, rows_affected: int, action: str, rationale: str) -> None:
        self.rows.append({"table": table, "step": step, "issue": issue, "rows_affected": int(rows_affected),
                          "action": action, "rationale": rationale})

    def frame(self) -> pd.DataFrame:
        df = pd.DataFrame(self.rows)
        df.insert(0, "n", range(1, len(df) + 1))
        return df


# --------------------------------------------------------------------------------------
# Six-dimension quality audit
# --------------------------------------------------------------------------------------
def quality_audit(t: dict[str, pd.DataFrame], extract_date: pd.Timestamp = EXTRACT_DATE) -> pd.DataFrame:
    """Return one row per check: dimension, table, check, rows_checked, rows_failing, pct_failing.

    Works on raw OR clean tables (columns that only exist after cleaning are skipped), so the same
    function proves the 'before' and 'after' state.
    """
    out: list[tuple] = []

    def add(dim, table, check, n, bad):
        out.append((dim, table, check, int(n), int(bad), round(100 * bad / n, 3) if n else 0.0))

    o = t["orders"].copy()
    for c in ORDER_TS_COLS:
        o[c] = pd.to_datetime(o[c], errors="coerce")
    it, pay, rv, pr, cu, se = (t[k] for k in ["order_items", "payments", "reviews", "products", "customers", "sellers"])

    # 1 COMPLETENESS -- is required data present?
    deliv = o["order_status"].eq("delivered")
    add("Completeness", "orders", "delivered orders missing delivered date", deliv.sum(),
        (deliv & o["order_delivered_customer_date"].isna()).sum())
    add("Completeness", "products", "product category missing", len(pr), pr["product_category_name"].isna().sum())
    add("Completeness", "orders", "purchase timestamp missing / unparseable", len(o), o["order_purchase_timestamp"].isna().sum())

    # 2 VALIDITY -- do values obey the allowed domain?
    add("Validity", "order_items", f"price <= 0 or > {MAX_PLAUSIBLE_PRICE:,.0f}", len(it),
        ((it["price"] <= 0) | (it["price"] > MAX_PLAUSIBLE_PRICE)).sum())
    add("Validity", "order_items", "freight_value < 0", len(it), (it["freight_value"] < 0).sum())
    add("Validity", "reviews", "review_score outside 1-5", len(rv), (~rv["review_score"].between(1, 5)).sum())
    add("Validity", "payments", "payment_type = not_defined or value < 0", len(pay),
        (pay["payment_type"].eq("not_defined") | (pay["payment_value"] < 0)).sum())
    add("Validity", "payments", "credit_card with 0 instalments", len(pay),
        (pay["payment_type"].eq("credit_card") & (pay["payment_installments"] < 1)).sum())
    st = cu["customer_state"]
    add("Validity", "customers", "state code not a valid upper-case code", len(cu), (~st.isin(VALID_STATES)).sum())
    add("Validity", "products", "product_weight_g <= 0", len(pr), (pr["product_weight_g"] <= 0).sum())

    # 3 ACCURACY -- do values agree with another trusted source / reality?
    item_tot = (it.assign(v=it["price"] + it["freight_value"].clip(lower=0)).drop_duplicates(["order_id", "order_item_id"])
                .groupby("order_id")["v"].sum())
    pay_tot = pay[pay["payment_value"] > 0].groupby("order_id")["payment_value"].sum()
    j = pd.concat([item_tot, pay_tot], axis=1, keys=["items", "paid"]).dropna()
    add("Accuracy", "payments vs order_items", f"payment total differs from item total by > {PAYMENT_TOLERANCE:.0f} BRL",
        len(j), ((j["items"] - j["paid"]).abs() > PAYMENT_TOLERANCE).sum())
    med = it.merge(pr[["product_id", "product_category_name"]], on="product_id", how="left").groupby("product_category_name")["price"].transform("median")
    add("Accuracy", "order_items", "price > 20x category median (likely entry error)", len(it), (it["price"] > 20 * med).sum())

    # 4 CONSISTENCY -- do related fields agree / follow one format?
    both = o["order_delivered_customer_date"].notna()
    add("Consistency", "orders", "delivered before purchased", both.sum(),
        (o.loc[both, "order_delivered_customer_date"] < o.loc[both, "order_purchase_timestamp"]).sum())
    raw_city = cu["customer_city"].dropna()
    add("Consistency", "customers", "city spelled differently from its most common form (case/accents/spaces)", len(raw_city),
        variant_spellings(raw_city).sum())
    add("Consistency", "orders", "order_status has inconsistent case/whitespace", len(o),
        (o["order_status"] != o["order_status"].str.strip().str.lower()).sum())

    # 5 UNIQUENESS -- is each real-world entity recorded once?
    add("Uniqueness", "orders", "duplicate order_id", len(o), o.duplicated("order_id").sum())
    add("Uniqueness", "order_items", "duplicate (order_id, order_item_id)", len(it), it.duplicated(["order_id", "order_item_id"]).sum())
    add("Uniqueness", "reviews", "duplicate review_id", len(rv), rv.duplicated("review_id").sum())
    add("Uniqueness", "reviews", "more than one review per order", len(rv), rv.duplicated("order_id").sum())
    add("Uniqueness", "customers", "duplicate customer_id", len(cu), cu.duplicated("customer_id").sum())

    # 6 TIMELINESS -- is the data current and are timestamps plausible?
    add("Timeliness", "orders", f"purchase timestamp after extract date ({extract_date.date()})", len(o),
        (o["order_purchase_timestamp"] > extract_date).sum())
    last_m = o.loc[o["order_purchase_timestamp"] <= extract_date, "order_purchase_timestamp"].max()
    add("Timeliness", "orders", "orders still undelivered at extract date (open pipeline)", len(o),
        o["order_status"].isin(["shipped", "processing", "invoiced", "created", "approved"]).sum())
    out.append(("Timeliness", "dataset", f"latest purchase in data = {last_m:%Y-%m-%d}; extract is historical (2018) data",
                1, 0, 0.0))
    return pd.DataFrame(out, columns=["dimension", "table", "check", "rows_checked", "rows_failing", "pct_failing"])


# --------------------------------------------------------------------------------------
# Cleaning
# --------------------------------------------------------------------------------------
def clean_olist(raw: dict[str, pd.DataFrame], extract_date: pd.Timestamp = EXTRACT_DATE,
                salt: str | None = None) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    """Clean the eight raw tables. Returns (clean_tables, cleaning_log)."""
    salt = salt or os.environ.get("CAPSTONE_SALT", "plp-capstone-demo-salt")
    log = CleaningLog()
    r = {k: v.copy() for k, v in raw.items()}

    # ------------------------------ CUSTOMERS ------------------------------------------
    c = r["customers"]
    n = c.duplicated("customer_id").sum()
    c = c.drop_duplicates("customer_id")
    log.add("customers", "dedupe", "duplicate customer_id", n, "dropped", "customer_id is the table key")
    new_state = c["customer_state"].astype(str).str.strip().str.upper()
    log.add("customers", "standardise", "state codes not upper-case", (new_state != c["customer_state"]).sum(),
            "upper-cased + trimmed", "consistent categories so GROUP BY does not split a state in two")
    c["customer_state"] = new_state
    bad = ~c["customer_state"].isin(VALID_STATES)
    log.add("customers", "validate", "invalid state codes after standardising", bad.sum(), "set to NULL", "cannot be recovered")
    c.loc[bad, "customer_state"] = np.nan
    new_city = normalise_text(c["customer_city"])
    log.add("customers", "standardise", "city names spelled in variant forms (case / accents / stray spaces)",
            variant_spellings(c["customer_city"]).sum(), "all city names lower-cased, accents removed, spaces collapsed",
            f"distinct city spellings {c['customer_city'].nunique()} -> {new_city.nunique()}")
    c["customer_city"] = new_city
    c["customer_unique_id"] = pseudonymise(c["customer_unique_id"], salt)
    log.add("customers", "privacy", "customer_unique_id is a persistent identifier", len(c), "re-hashed with salted SHA-256 (16 hex)",
            "pseudonymisation (Kenya DPA / Section 3.23): joins still work, original ID not published")
    c = c.drop(columns=["customer_zip_code_prefix"], errors="ignore")
    log.add("customers", "privacy", "zip-code prefix is a quasi-identifier", len(c), "column dropped",
            "city + state is enough for regional analysis; zip adds re-identification risk (data minimisation)")

    # -------------------------------- ORDERS -------------------------------------------
    o = r["orders"]
    for col in ORDER_TS_COLS:
        o[col] = pd.to_datetime(o[col], errors="coerce")
    n = o.duplicated().sum()
    o = o.drop_duplicates()
    log.add("orders", "dedupe", "exact duplicate rows", n, "dropped", "same order recorded twice would double-count revenue")
    n = o.duplicated("order_id").sum()
    o = o.drop_duplicates("order_id", keep="first")
    log.add("orders", "dedupe", "duplicate order_id with differing values", n, "kept first", "order_id is the key")
    o["order_status"] = o["order_status"].str.strip().str.lower()
    fut = o["order_purchase_timestamp"] > extract_date
    log.add("orders", "validate", "purchase timestamp after the extract date", fut.sum(), "rows dropped",
            "impossible dates (year typo); true date unknown so cannot be corrected safely")
    o = o[~fut]
    bad_seq = o["order_delivered_customer_date"] < o["order_purchase_timestamp"]
    log.add("orders", "validate", "delivered date earlier than purchase date", bad_seq.sum(), "delivered date set to NULL",
            "logically impossible; keep the order (revenue is real) but exclude it from delivery metrics")
    o.loc[bad_seq, "order_delivered_customer_date"] = pd.NaT
    miss = o["order_status"].eq("delivered") & o["order_delivered_customer_date"].isna()
    log.add("orders", "flag", "status 'delivered' but no valid delivered date", miss.sum(), "kept; has_valid_delivery = 0",
            "revenue counted, but excluded from delivery-time and on-time metrics (no imputation: would invent a delay)")
    o["has_valid_delivery"] = (o["order_status"].eq("delivered") & o["order_delivered_customer_date"].notna()).astype(int)
    o["purchase_month"] = o["order_purchase_timestamp"].dt.strftime("%Y-%m")
    valid = o["has_valid_delivery"].eq(1)
    o["delivery_days"] = ((o["order_delivered_customer_date"] - o["order_purchase_timestamp"]).dt.total_seconds() / 86400).where(valid).round(2)
    o["estimated_days"] = ((o["order_estimated_delivery_date"] - o["order_purchase_timestamp"].dt.normalize()).dt.days).where(valid)
    o["delay_days"] = (o["order_delivered_customer_date"].dt.normalize() - o["order_estimated_delivery_date"].dt.normalize()).dt.days.where(valid)
    o["is_late"] = (o["delay_days"] > 0).where(valid).astype("Int64")
    log.add("orders", "derive", "new analysis columns", len(o), "added purchase_month, delivery_days, estimated_days, delay_days, is_late, has_valid_delivery",
            "is_late = delivered calendar date later than estimated calendar date (valid deliveries only)")
    for col in ORDER_TS_COLS:                      # ISO strings: sortable and SQLite-friendly
        o[col] = o[col].dt.strftime("%Y-%m-%d %H:%M:%S")
    keep_orders = set(o["order_id"])
    keep_cust = set(c["customer_id"])
    orphan = ~o["customer_id"].isin(keep_cust)
    log.add("orders", "integrity", "orders with no matching customer", orphan.sum(), "dropped", "referential integrity")
    o = o[~orphan]
    keep_orders = set(o["order_id"])

    # ------------------------------ ORDER ITEMS ----------------------------------------
    it = r["order_items"]
    n = it.duplicated(["order_id", "order_item_id"]).sum()
    it = it.drop_duplicates(["order_id", "order_item_id"])
    log.add("order_items", "dedupe", "duplicate (order_id, order_item_id) lines", n, "dropped", "double-counted line items")
    bad = (it["price"] <= 0) | (it["price"] > MAX_PLAUSIBLE_PRICE)
    log.add("order_items", "validate", f"price <= 0 or > {MAX_PLAUSIBLE_PRICE:,.0f} BRL", bad.sum(), "dropped",
            "x100 data-entry errors; would distort revenue, AOV and means by orders of magnitude")
    it = it[~bad]
    cat = it[["product_id"]].merge(r["products"][["product_id", "product_category_name"]], on="product_id", how="left")["product_category_name"].to_numpy()
    cat_median = it.groupby(cat)["price"].transform("median")
    rel = it["price"] > 20 * cat_median
    log.add("order_items", "validate", "price > 20x the median of its category", rel.sum(), "dropped",
            "x100 entry errors that stay under the absolute cap; at the observed spread a genuine price 20x its category median is vanishingly rare")
    it = it[~rel]
    neg = it["freight_value"] < 0
    it["freight_value"] = it["freight_value"].mask(neg)
    st_map = o.merge(c[["customer_id", "customer_state"]], on="customer_id")[["order_id", "customer_state"]]
    it = it.merge(st_map, on="order_id", how="left")
    med = it.groupby("customer_state")["freight_value"].transform("median")
    it["freight_value"] = it["freight_value"].fillna(med).fillna(it["freight_value"].median())
    log.add("order_items", "impute", "negative freight value", neg.sum(), "replaced with median freight of the customer's state",
            "freight depends strongly on destination; state median is a better estimate than the global mean")
    it = it.drop(columns="customer_state")
    it["shipping_limit_date"] = pd.to_datetime(it["shipping_limit_date"], errors="coerce").dt.strftime("%Y-%m-%d %H:%M:%S")
    orphan = ~it["order_id"].isin(keep_orders)
    log.add("order_items", "integrity", "items whose order was removed/missing", orphan.sum(), "dropped", "referential integrity")
    it = it[~orphan]
    it["line_total"] = (it["price"] + it["freight_value"]).round(2)

    # -------------------------------- PAYMENTS -----------------------------------------
    p = r["payments"]
    bad = p["payment_type"].eq("not_defined") | (p["payment_value"] <= 0)
    log.add("payments", "validate", "payment_type 'not_defined' or non-positive value", bad.sum(), "dropped",
            "not real payments; zero/negative values break reconciliation and totals")
    p = p[~bad]
    inst = (p["payment_type"].eq("credit_card")) & (p["payment_installments"] < 1)
    p.loc[inst, "payment_installments"] = 1
    log.add("payments", "validate", "credit_card with 0 instalments", inst.sum(), "set to 1", "a card payment has at least one instalment")
    orphan = ~p["order_id"].isin(keep_orders)
    log.add("payments", "integrity", "payments whose order was removed/missing", orphan.sum(), "dropped", "referential integrity")
    p = p[~orphan]
    tot_items = it.groupby("order_id")["line_total"].sum()
    tot_paid = p.groupby("order_id")["payment_value"].sum()
    mism = (pd.concat([tot_items, tot_paid], axis=1, keys=["i", "p"]).dropna().eval("abs(i - p)") > PAYMENT_TOLERANCE).sum()
    log.add("payments", "flag", f"order payment total differs from item total by > {PAYMENT_TOLERANCE:.0f} BRL", mism, "kept, NOT used for revenue",
            "revenue is computed from order_items (price + freight); payments are used only for payment-mix analysis")

    # -------------------------------- REVIEWS ------------------------------------------
    rv = r["reviews"]
    rv["has_comment"] = rv["review_comment_message"].notna().astype(int) if "review_comment_message" in rv else 0
    drop_cols = [c_ for c_ in ["review_comment_message", "review_comment_title"] if c_ in rv]
    rv = rv.drop(columns=drop_cols)
    log.add("reviews", "privacy", "free-text comments can contain names / phone numbers", len(rv), "text columns dropped, has_comment flag kept",
            "unstructured text is hard to anonymise; analysis only needs the score")
    n = rv.duplicated().sum()
    rv = rv.drop_duplicates()
    log.add("reviews", "dedupe", "exact duplicate rows", n, "dropped", "same review loaded twice")
    bad = ~rv["review_score"].between(1, 5)
    log.add("reviews", "validate", "review_score outside 1-5", bad.sum(), "dropped", "invalid on a 1-5 scale; cannot be recovered")
    rv = rv[~bad]
    rv["review_creation_date"] = pd.to_datetime(rv["review_creation_date"], errors="coerce")
    rv = rv.sort_values("review_creation_date")
    n = rv.duplicated("order_id").sum()
    rv = rv.drop_duplicates("order_id", keep="last")
    log.add("reviews", "dedupe", "more than one review per order", n, "kept the latest", "one satisfaction score per order for clean joins")
    rv["review_creation_date"] = rv["review_creation_date"].dt.strftime("%Y-%m-%d %H:%M:%S")
    orphan = ~rv["order_id"].isin(keep_orders)
    log.add("reviews", "integrity", "reviews whose order was removed/missing", orphan.sum(), "dropped", "referential integrity")
    rv = rv[~orphan]

    # -------------------------------- PRODUCTS -----------------------------------------
    pr = r["products"].drop_duplicates("product_id")
    miss = pr["product_category_name"].isna()
    pr["product_category_name"] = pr["product_category_name"].fillna("unknown")
    log.add("products", "impute", "missing category", miss.sum(), "labelled 'unknown'", "keeps the products in category totals instead of silently dropping revenue")
    zero = pr["product_weight_g"] <= 0
    pr.loc[zero, "product_weight_g"] = np.nan
    log.add("products", "validate", "weight <= 0 g", zero.sum(), "set to NULL", "physically impossible; not used in headline KPIs")
    pr = pr.merge(r["translation"], on="product_category_name", how="left")
    pr["product_category_name_english"] = pr["product_category_name_english"].fillna(pr["product_category_name"])
    log.add("products", "enrich", "Portuguese category names", len(pr), "joined English translation", "readable labels for stakeholders")

    # -------------------------------- SELLERS ------------------------------------------
    s = r["sellers"].drop_duplicates("seller_id")
    new_city = normalise_text(s["seller_city"])
    log.add("sellers", "standardise", "seller city spelled in variant forms", variant_spellings(s["seller_city"]).sum(), "normalised", "consistent grouping")
    s["seller_city"] = new_city
    s = s.drop(columns=["seller_zip_code_prefix"], errors="ignore")

    clean = {"customers": c.reset_index(drop=True), "orders": o.reset_index(drop=True), "order_items": it.reset_index(drop=True),
             "payments": p.reset_index(drop=True), "reviews": rv.reset_index(drop=True), "products": pr.reset_index(drop=True),
             "sellers": s.reset_index(drop=True)}
    for name, df in clean.items():
        log.add(name, "summary", "rows in -> rows out", len(raw.get(name, df)) - len(df), f"{len(raw.get(name, df)):,} -> {len(df):,}", "net rows removed in total")
    return clean, log.frame()


# --------------------------------------------------------------------------------------
# SQLite loader
# --------------------------------------------------------------------------------------
def load_to_sqlite(clean: dict[str, pd.DataFrame], log: pd.DataFrame, db_path: str | Path) -> None:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    for name, df in clean.items():
        df.to_sql(name, con, index=False)
    log.to_sql("cleaning_log", con, index=False)
    cur = con.cursor()
    for stmt in [
        "CREATE UNIQUE INDEX ix_orders_id ON orders(order_id)",
        "CREATE INDEX ix_orders_cust ON orders(customer_id)",
        "CREATE INDEX ix_items_order ON order_items(order_id)",
        "CREATE INDEX ix_items_prod ON order_items(product_id)",
        "CREATE INDEX ix_pay_order ON payments(order_id)",
        "CREATE UNIQUE INDEX ix_rev_order ON reviews(order_id)",
        "CREATE UNIQUE INDEX ix_cust_id ON customers(customer_id)",
        "CREATE INDEX ix_cust_unique ON customers(customer_unique_id)",
        "CREATE UNIQUE INDEX ix_prod_id ON products(product_id)",
    ]:
        cur.execute(stmt)
    con.commit()
    con.close()
