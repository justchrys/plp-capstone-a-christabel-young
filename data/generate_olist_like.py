"""
Generate a synthetic, Olist-schema e-commerce dataset (Brazilian marketplace style).

WHY THIS EXISTS
    The capstone uses the Olist (Brazilian E-Commerce) schema. This generator produces
    a *synthetic* dataset with the same table and column names so the whole pipeline is
    reproducible offline. Drop the real Olist CSVs into data/raw/ (same file names) to
    run the pipeline on real data instead.

    All people, IDs, cities-by-customer and amounts are simulated. Nothing here is real
    customer data. Business signals (late delivery -> lower reviews -> lower repeat
    purchase, regional delivery gaps, growth, a Black Friday spike) are deliberately
    built in, and realistic data-quality problems are injected so the cleaning audit
    has something genuine to find.

USAGE
    python data/generate_olist_like.py --orders 42000 --seed 42 --out data/raw
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

EXTRACT_DATE = pd.Timestamp("2018-08-31 23:59:59")

# state: (share of customers %, mean delivery days from purchase)
STATES = {
    "SP": (41.9, 8.5), "RJ": (12.9, 14), "MG": (11.7, 12), "RS": (5.5, 15), "PR": (5.1, 12.5),
    "SC": (3.7, 14.5), "BA": (3.4, 19.5), "DF": (2.1, 13.5), "ES": (2.0, 15), "GO": (2.0, 15),
    "PE": (1.7, 20), "CE": (1.3, 21), "PA": (1.0, 23), "MT": (0.9, 18), "MA": (0.7, 22),
    "MS": (0.7, 16.5), "PB": (0.5, 20), "PI": (0.5, 21), "RN": (0.5, 20.5), "AL": (0.4, 23),
    "SE": (0.35, 21), "TO": (0.3, 20), "RO": (0.25, 24), "AM": (0.15, 26), "AC": (0.08, 29),
    "AP": (0.07, 27), "RR": (0.05, 29),
}
CITIES = {
    "SP": ["São Paulo", "Campinas", "Guarulhos", "Santo André", "Ribeirão Preto"],
    "RJ": ["Rio de Janeiro", "Niterói", "Duque de Caxias", "Nova Iguaçu"],
    "MG": ["Belo Horizonte", "Uberlândia", "Contagem", "Juiz de Fora"],
    "RS": ["Porto Alegre", "Caxias do Sul", "Pelotas"], "PR": ["Curitiba", "Londrina", "Maringá"],
    "SC": ["Florianópolis", "Joinville", "Blumenau"],
    "BA": ["Salvador", "Feira de Santana", "Vitória da Conquista"], "DF": ["Brasília"],
    "ES": ["Vitória", "Vila Velha"], "GO": ["Goiânia", "Anápolis"], "PE": ["Recife", "Olinda"],
    "CE": ["Fortaleza", "Sobral"], "PA": ["Belém", "Santarém"], "MT": ["Cuiabá", "Várzea Grande"],
    "MA": ["São Luís"], "MS": ["Campo Grande"], "PB": ["João Pessoa"], "PI": ["Teresina"],
    "RN": ["Natal"], "AL": ["Maceió"], "SE": ["Aracaju"], "TO": ["Palmas"], "RO": ["Porto Velho"],
    "AM": ["Manaus"], "AC": ["Rio Branco"], "AP": ["Macapá"], "RR": ["Boa Vista"],
}
# pt_name, en_name, weight, median price (BRL), median weight (g), growth factor over the window
CATEGORIES = [
    ("cama_mesa_banho", "bed_bath_table", 10.0, 90, 1800, 0.0),
    ("beleza_saude", "health_beauty", 8.5, 105, 400, 0.7),
    ("esporte_lazer", "sports_leisure", 7.5, 95, 1200, 0.4),
    ("moveis_decoracao", "furniture_decor", 7.0, 80, 2500, -0.25),
    ("informatica_acessorios", "computers_accessories", 6.5, 110, 600, 0.55),
    ("utilidades_domesticas", "housewares", 6.0, 70, 1500, 0.0),
    ("relogios_presentes", "watches_gifts", 5.5, 180, 350, 0.8),
    ("telefonia", "telephony", 4.2, 45, 250, 0.1),
    ("ferramentas_jardim", "garden_tools", 3.8, 85, 2200, 0.1),
    ("automotivo", "auto", 3.6, 75, 900, 0.0),
    ("brinquedos", "toys", 3.5, 70, 1100, 0.2),
    ("cool_stuff", "cool_stuff", 3.2, 95, 1000, 0.1),
    ("perfumaria", "perfumery", 3.0, 80, 300, 0.2),
    ("bebes", "baby", 2.8, 85, 1300, 0.1),
    ("eletronicos", "electronics", 2.6, 60, 500, 0.0),
    ("papelaria", "stationery", 2.4, 55, 500, 0.0),
    ("fashion_bolsas_e_acessorios", "fashion_bags_accessories", 2.2, 90, 600, 0.3),
    ("pet_shop", "pet_shop", 2.0, 80, 2800, 1.6),
    ("moveis_escritorio", "office_furniture", 1.8, 250, 12000, -0.1),
    ("consoles_games", "consoles_games", 1.2, 140, 700, 0.0),
    ("malas_acessorios", "luggage_accessories", 1.1, 110, 1200, 0.1),
    ("eletrodomesticos_2", "small_appliances", 1.0, 150, 3000, 0.1),
    ("eletrodomesticos", "home_appliances", 0.9, 220, 6000, 0.0),
    ("livros_interesse_geral", "books_general_interest", 0.8, 45, 500, 0.0),
    ("construcao_ferramentas_construcao", "construction_tools_construction", 0.8, 120, 3500, 0.0),
    ("alimentos", "food", 0.7, 50, 900, 0.3),
    ("instrumentos_musicais", "musical_instruments", 0.6, 180, 1800, 0.0),
    ("moveis_sala", "furniture_living_room", 0.5, 230, 14000, 0.0),
    ("telefonia_fixa", "fixed_telephony", 0.4, 120, 800, -0.3),
    ("audio", "audio", 0.4, 140, 700, 0.0),
    ("artes", "art", 0.3, 70, 600, 0.0),
    ("ar_condicionado", "air_conditioning", 0.3, 400, 9000, 0.0),
    ("bebidas", "drinks", 0.3, 60, 2200, 0.2),
]
# categories with a small satisfaction penalty (bulky / assembly-heavy goods)
LOW_SAT = {"moveis_escritorio", "moveis_sala", "moveis_decoracao"}

COMMENTS = ["Produto chegou bem embalado", "Recomendo a loja", "Entrega no prazo",
            "Demorou mais do que o esperado", "Produto diferente do anunciado", "Muito bom",
            "Não recebi o produto", "Qualidade excelente", "Atendimento ruim", "Gostei bastante"]


def hexid(rng: np.random.Generator, n: int) -> np.ndarray:
    a = rng.integers(0, 2**62, n, dtype=np.int64)
    b = rng.integers(0, 2**62, n, dtype=np.int64)
    return np.array([f"{x:016x}{y:016x}" for x, y in zip(a, b)])


def sample_purchase_ts(rng, n: int) -> pd.Series:
    months = pd.period_range("2017-01", "2018-08", freq="M")
    w = 0.8 + 0.3 * np.arange(len(months))
    w[list(months).index(pd.Period("2017-11"))] *= 1.5          # Black Friday month
    m = rng.choice(len(months), size=n, p=w / w.sum())
    starts = months.to_timestamp().values
    dim = np.array([p.days_in_month for p in months])
    day = rng.integers(0, dim[m])
    nov = m == list(months).index(pd.Period("2017-11"))
    day = np.where(nov & (rng.random(n) < 0.20), 23, day)       # 24 Nov spike
    hour_p = np.array([1, .5, .3, .2, .2, .4, 1, 2, 4, 5.5, 6, 6, 5.5, 5.5, 5.5, 5.5, 5, 5, 5, 5.5, 6, 6, 4.5, 2.5])
    hour = rng.choice(24, size=n, p=hour_p / hour_p.sum())
    secs = rng.integers(0, 3600, n)
    ts = pd.to_datetime(starts[m]) + pd.to_timedelta(day, "D") + pd.to_timedelta(hour, "h") + pd.to_timedelta(secs, "s")
    return pd.Series(ts)


def make_products(rng, n_products: int = 3500) -> pd.DataFrame:
    w = np.array([c[2] for c in CATEGORIES]); w = w / w.sum()
    cat_idx = rng.choice(len(CATEGORIES), size=n_products, p=w)
    base_price = np.array([CATEGORIES[i][3] for i in cat_idx]) * rng.lognormal(0, 0.6, n_products)
    weight = np.array([CATEGORIES[i][4] for i in cat_idx]) * rng.lognormal(0, 0.7, n_products)
    return pd.DataFrame({
        "product_id": hexid(rng, n_products),
        "product_category_name": [CATEGORIES[i][0] for i in cat_idx],
        "product_weight_g": np.round(weight).astype(int),
        "_base_price": np.round(base_price, 2),
        "_cat_idx": cat_idx,
    })


def make_sellers(rng, n: int = 1800) -> pd.DataFrame:
    st = list(STATES); p = np.array([STATES[s][0] for s in st]); p = p / p.sum()
    seller_state = np.where(rng.random(n) < 0.68, "SP", rng.choice(st, n, p=p))
    city = [rng.choice(CITIES[s]) for s in seller_state]
    return pd.DataFrame({"seller_id": hexid(rng, n), "seller_zip_code_prefix": rng.integers(1000, 99999, n),
                         "seller_city": city, "seller_state": seller_state})


def simulate_orders(rng, skel: pd.DataFrame, products: pd.DataFrame, sellers: pd.DataFrame) -> dict:
    """Turn an order skeleton (purchase_ts + customer attributes) into full order-level tables."""
    n = len(skel)
    order_id, customer_id = hexid(rng, n), hexid(rng, n)
    ts = skel["purchase_ts"].reset_index(drop=True)
    state = skel["customer_state"].to_numpy()
    mean_days = np.array([STATES[s][1] for s in state])

    # ---- items ----------------------------------------------------------------------
    n_items = rng.choice([1, 2, 3, 4], size=n, p=[0.88, 0.09, 0.02, 0.01])
    idx = np.repeat(np.arange(n), n_items)
    item_no = np.concatenate([np.arange(1, k + 1) for k in n_items])
    month_pos = ((ts.dt.year - 2017) * 12 + ts.dt.month - 1).to_numpy()[idx]
    prod_idx = np.empty(len(idx), dtype=int)
    by_cat = [np.where(products["_cat_idx"].to_numpy() == c)[0] for c in range(len(CATEGORIES))]
    for m in np.unique(month_pos):
        mask = month_pos == m
        cw = np.array([c[2] * (1 + c[5] * m / 19) for c in CATEGORIES]); cw = np.clip(cw, 0.05, None); cw /= cw.sum()
        cats = rng.choice(len(CATEGORIES), size=mask.sum(), p=cw)
        prod_idx[mask] = [rng.choice(by_cat[c]) for c in cats]
    sel = products.iloc[prod_idx].reset_index(drop=True)
    seller_pick = rng.integers(0, len(sellers), len(idx))
    seller_state = sellers["seller_state"].to_numpy()[seller_pick]
    price = np.round(sel["_base_price"].to_numpy() * rng.uniform(0.9, 1.15, len(idx)), 2)
    cust_state_item = state[idx]
    fb = 10 + 0.55 * (np.array([STATES[s][1] for s in cust_state_item]) - 8.5)
    freight = np.round((fb + sel["product_weight_g"].to_numpy() / 1000 * 1.6) * rng.lognormal(0, 0.2, len(idx)), 2)
    items = pd.DataFrame({
        "order_id": order_id[idx], "order_item_id": item_no, "product_id": sel["product_id"],
        "seller_id": sellers["seller_id"].to_numpy()[seller_pick],
        "shipping_limit_date": (ts[idx].reset_index(drop=True) + pd.to_timedelta(rng.uniform(2, 6, len(idx)), "D")).dt.floor("s"),
        "price": price, "freight_value": freight,
    })
    first_seller_state = pd.Series(seller_state).groupby(idx).first().to_numpy()
    first_cat = sel["product_category_name"].groupby(idx).first().to_numpy()

    # ---- delivery -------------------------------------------------------------------
    seller_gap = np.where(first_seller_state != state, 3.0, 0.0)
    shock = np.where((ts.dt.year == 2017) & (ts.dt.month.isin([11, 12])), 1.3, 1.0)
    stuck = np.where(rng.random(n) < 0.03, rng.uniform(1.8, 3.0, n), 1.0)
    days = (np.exp(rng.normal(np.log(mean_days), 0.33)) + seller_gap) * shock * stuck
    est_days = np.ceil(mean_days + seller_gap + rng.uniform(7, 11, n))
    purchase = ts
    approved = purchase + pd.to_timedelta(600 + rng.exponential(8 * 3600, n), "s")
    delivered = purchase + pd.to_timedelta(days, "D")
    carrier = purchase + pd.to_timedelta(days * rng.uniform(0.12, 0.35, n) + 0.2, "D")
    estimated = purchase.dt.normalize() + pd.to_timedelta(est_days, "D")

    status = rng.choice(["delivered", "shipped", "canceled", "unavailable", "invoiced", "processing", "created", "approved"],
                        size=n, p=[0.9725, 0.010, 0.0075, 0.0065, 0.0015, 0.0015, 0.0003, 0.0002])
    status = np.where(delivered > EXTRACT_DATE, "shipped", status)       # not yet delivered at extract
    is_del = status == "delivered"
    delivered = delivered.where(is_del)
    carrier = carrier.where(np.isin(status, ["delivered", "shipped"]) | (rng.random(n) < 0.3))
    approved = approved.where(~np.isin(status, ["created"]))
    orders = pd.DataFrame({
        "order_id": order_id, "customer_id": customer_id, "order_status": status,
        "order_purchase_timestamp": purchase.dt.floor("s"), "order_approved_at": approved.dt.floor("s"),
        "order_delivered_carrier_date": carrier.dt.floor("s"),
        "order_delivered_customer_date": delivered.dt.floor("s"),
        "order_estimated_delivery_date": estimated,
    })
    late = (delivered.dt.normalize() > estimated).to_numpy() & is_del

    # ---- customers ------------------------------------------------------------------
    customers = pd.DataFrame({
        "customer_id": customer_id, "customer_unique_id": skel["customer_unique_id"].to_numpy(),
        "customer_zip_code_prefix": skel["zip"].to_numpy(), "customer_city": skel["customer_city"].to_numpy(),
        "customer_state": state,
    })

    # ---- payments -------------------------------------------------------------------
    total = items.assign(t=items["price"] + items["freight_value"]).groupby("order_id")["t"].sum().reindex(order_id).to_numpy()
    ptype = rng.choice(["credit_card", "boleto", "voucher", "debit_card"], size=n, p=[0.74, 0.19, 0.05, 0.02])
    inst = np.where(ptype == "credit_card", rng.choice(np.arange(1, 11), n, p=[.50, .12, .11, .08, .05, .05, .02, .03, .01, .03]), 1)
    split = rng.random(n) < 0.04
    p1 = np.where(split, np.round(total * rng.uniform(0.2, 0.6, n), 2), np.round(total, 2))
    pay = pd.DataFrame({"order_id": order_id, "payment_sequential": 1, "payment_type": ptype,
                        "payment_installments": inst, "payment_value": p1})
    p2 = pd.DataFrame({"order_id": order_id[split], "payment_sequential": 2, "payment_type": "voucher",
                       "payment_installments": 1, "payment_value": np.round(total[split] - p1[split], 2)})
    payments = pd.concat([pay, p2], ignore_index=True)

    # ---- reviews --------------------------------------------------------------------
    has_rev = is_del & (rng.random(n) < 0.985)
    on = np.array([.06, .03, .08, .20, .63]); lt = np.array([.42, .13, .12, .14, .19])
    u = rng.random(n)
    cdf_on, cdf_lt = np.cumsum(on), np.cumsum(lt)
    score = np.where(late, 1 + (u[:, None] > cdf_lt[None, :]).sum(1), 1 + (u[:, None] > cdf_on[None, :]).sum(1))
    score = np.clip(score, 1, 5)
    pen = np.isin(first_cat, list(LOW_SAT)) & (rng.random(n) < 0.12)
    score = np.where(pen, np.minimum(score, 2), score)
    ok = has_rev
    comment = np.where(rng.random(n) < 0.42, rng.choice(COMMENTS, n), None)
    # a few comments accidentally contain contact details (illustrates why free text is dropped)
    leak = rng.random(n) < 0.004
    comment = np.where(leak & (comment != None), "Ligue para (11) 9" + pd.Series(rng.integers(1000, 9999, n)).astype(str).str.zfill(4) + "-" + pd.Series(rng.integers(1000, 9999, n)).astype(str), comment)  # noqa: E711
    reviews = pd.DataFrame({
        "review_id": hexid(rng, n)[ok], "order_id": order_id[ok], "review_score": score[ok],
        "review_comment_message": comment[ok],
        "review_creation_date": (delivered[ok] + pd.to_timedelta(rng.uniform(0, 4, ok.sum()), "D")).dt.floor("s"),
    })
    return {"orders": orders, "customers": customers, "order_items": items, "payments": payments, "reviews": reviews,
            "_late": pd.Series(late, index=order_id)}


def generate(n_orders: int, seed: int, out: Path) -> None:
    rng = np.random.default_rng(seed)
    products, sellers = make_products(rng), make_sellers(rng)
    st = list(STATES); p = np.array([STATES[s][0] for s in st]); p /= p.sum()

    # base skeleton: one new customer per order
    state = rng.choice(st, n_orders, p=p)
    city = np.array([rng.choice(CITIES[s], p=np.r_[0.6, np.full(len(CITIES[s]) - 1, 0.4 / (len(CITIES[s]) - 1))] if len(CITIES[s]) > 1 else None) for s in state])
    skel = pd.DataFrame({"purchase_ts": sample_purchase_ts(rng, n_orders), "customer_unique_id": hexid(rng, n_orders),
                         "customer_state": state, "customer_city": city, "zip": rng.integers(1000, 99999, n_orders)})
    base = simulate_orders(rng, skel, products, sellers)

    # follow-up orders: repeat purchase is less likely after a late first delivery
    late = base["_late"].reindex(base["orders"]["order_id"]).to_numpy()
    p_rep = np.where(late, 0.012, 0.040)
    delivered_ok = (base["orders"]["order_status"] == "delivered").to_numpy()
    rep = delivered_ok & (rng.random(n_orders) < p_rep)
    gap = 7 + rng.exponential(80, rep.sum())
    fu = skel[rep].copy()
    fu["purchase_ts"] = fu["purchase_ts"].to_numpy() + pd.to_timedelta(gap, "D").to_numpy()
    fu = fu[fu["purchase_ts"] < EXTRACT_DATE - pd.Timedelta(days=5)].reset_index(drop=True)
    follow = simulate_orders(rng, fu, products, sellers)

    t = {k: pd.concat([base[k], follow[k]], ignore_index=True) for k in
         ["orders", "customers", "order_items", "payments", "reviews"]}
    t["products"] = products[["product_id", "product_category_name", "product_weight_g"]].copy()
    t["sellers"] = sellers
    t["translation"] = pd.DataFrame({"product_category_name": [c[0] for c in CATEGORIES],
                                     "product_category_name_english": [c[1] for c in CATEGORIES]})
    inject_mess(rng, t)

    out.mkdir(parents=True, exist_ok=True)
    names = {"customers": "olist_customers_dataset.csv", "orders": "olist_orders_dataset.csv",
             "order_items": "olist_order_items_dataset.csv", "payments": "olist_order_payments_dataset.csv",
             "reviews": "olist_order_reviews_dataset.csv", "products": "olist_products_dataset.csv",
             "sellers": "olist_sellers_dataset.csv", "translation": "product_category_name_translation.csv"}
    for k, fname in names.items():
        t[k].to_csv(out / fname, index=False)
        print(f"{fname:<45s} {len(t[k]):>8,d} rows")


def inject_mess(rng, t: dict) -> None:
    """Inject realistic data-quality problems. Counts are documented in data/README.md."""
    o, c, it, pay, rv, pr, se = (t[k] for k in ["orders", "customers", "order_items", "payments", "reviews", "products", "sellers"])
    n = len(o)

    # Completeness: 'delivered' but no delivered date
    dele = o.index[o["order_status"].eq("delivered")]
    o.loc[rng.choice(dele, 70, replace=False), "order_delivered_customer_date"] = pd.NaT
    # products: missing category, zero weight
    pr.loc[rng.choice(pr.index, int(0.016 * len(pr)), replace=False), "product_category_name"] = None
    pr.loc[rng.choice(pr.index, 12, replace=False), "product_weight_g"] = 0
    # Consistency: delivered before purchase (swapped dates), approved before purchase
    d2 = rng.choice(o.index[o["order_delivered_customer_date"].notna()], 25, replace=False)
    o.loc[d2, "order_delivered_customer_date"] = o.loc[d2, "order_purchase_timestamp"] - pd.Timedelta(days=2)
    # Validity / timeliness: purchase dates with a year typo (+10 years, i.e. 2027)
    f = rng.choice(o.index, 6, replace=False)
    o["order_purchase_timestamp"] = o["order_purchase_timestamp"].astype("datetime64[us]")
    o.loc[f, "order_purchase_timestamp"] = o.loc[f, "order_purchase_timestamp"] + pd.DateOffset(years=10)
    # Uniqueness: exact duplicate order rows
    dup_o = o.sample(int(0.002 * n), random_state=1)
    t["orders"] = pd.concat([o, dup_o], ignore_index=True)

    # customers: inconsistent city text, lowercase states
    ci = rng.choice(c.index, int(0.07 * len(c)), replace=False)
    half = np.array_split(ci, 3)
    c.loc[half[0], "customer_city"] = c.loc[half[0], "customer_city"].str.upper() + " "
    c.loc[half[1], "customer_city"] = c.loc[half[1], "customer_city"].str.replace("ã", "a").str.replace("é", "e").str.replace("í", "i").str.replace("ç", "c").str.replace("ó", "o").str.replace("á", "a").str.replace("ô", "o")
    c.loc[half[2], "customer_city"] = " " + c.loc[half[2], "customer_city"].str.lower()
    c.loc[rng.choice(c.index, int(0.01 * len(c)), replace=False), "customer_state"] = c["customer_state"].str.lower()

    # order_items: price x100 data-entry errors, negative freight, duplicate lines
    pe = rng.choice(it.index, 15, replace=False); it.loc[pe, "price"] = (it.loc[pe, "price"] * 100).round(2)
    it.loc[rng.choice(it.index, 12, replace=False), "freight_value"] = -rng.uniform(1, 20, 12).round(2)
    t["order_items"] = pd.concat([it, it.sample(30, random_state=2)], ignore_index=True)

    # payments: undefined type with zero value, negative amounts, 0 instalments on credit card
    t_i = rng.choice(pay.index, 3, replace=False); pay.loc[t_i, ["payment_type", "payment_value"]] = ["not_defined", 0.0]
    pay.loc[rng.choice(pay.index, 5, replace=False), "payment_value"] = -pay["payment_value"].abs().sample(5, random_state=3).to_numpy()
    cc = pay.index[pay["payment_type"].eq("credit_card")]
    pay.loc[rng.choice(cc, 4, replace=False), "payment_installments"] = 0
    # accuracy: payment total does not reconcile with item total (~0.6% of rows)
    pm = rng.choice(pay.index[pay["payment_sequential"].eq(1)], int(0.006 * n), replace=False)
    pay.loc[pm, "payment_value"] = (pay.loc[pm, "payment_value"] * rng.uniform(0.6, 1.5, len(pm))).round(2)

    # reviews: duplicates and impossible scores
    rv.loc[rng.choice(rv.index, 8, replace=False), "review_score"] = rng.choice([0, 6, 7], 8)
    t["reviews"] = pd.concat([rv, rv.sample(int(0.008 * len(rv)), random_state=4)], ignore_index=True)

    # sellers: city casing
    se.loc[rng.choice(se.index, 90, replace=False), "seller_city"] = se["seller_city"].str.upper()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--orders", type=int, default=42000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "raw")
    a = ap.parse_args()
    generate(a.orders, a.seed, a.out)
