# Data

## Source, licence and date
| Item | Detail |
|---|---|
| Dataset used in this repository | **Synthetic**, Olist-schema e-commerce data created by `data/generate_olist_like.py` (seed 42, 42,000 base orders plus follow-up orders). Generated on 12 December 2026. |
| Why synthetic | Lets any reviewer re-create every number offline, and lets realistic data-quality problems be injected and counted. |
| Real dataset this mimics | *Brazilian E-Commerce Public Dataset by Olist* (Kaggle). Listed on Kaggle under **CC BY-NC-SA 4.0**; check the licence on the Kaggle page before reuse. Not downloaded or redistributed here. |
| Using the real data | Download it, place the CSVs in `data/raw/` using the same file names, and re-run the notebooks. Audit thresholds may need adjusting. |
| Size | About 24 MB of CSV (under the 50 MB limit); the generator is included. |

## Tables and grain
| File | One row per | Key |
|---|---|---|
| `olist_customers_dataset.csv` | order's customer record (`customer_id` is new for each order; `customer_unique_id` identifies the person) | `customer_id` |
| `olist_orders_dataset.csv` | order | `order_id` |
| `olist_order_items_dataset.csv` | product line within an order | `order_id` + `order_item_id` |
| `olist_order_payments_dataset.csv` | payment on an order | `order_id` + `payment_sequential` |
| `olist_order_reviews_dataset.csv` | review | `review_id` |
| `olist_products_dataset.csv` | product | `product_id` |
| `olist_sellers_dataset.csv` | seller | `seller_id` |
| `product_category_name_translation.csv` | category | `product_category_name` |

Date range: 1 Jan 2017 – 31 Aug 2018. Currency: BRL. Revenue = item price + freight, delivered orders only.

## Injected data-quality problems (found by the audit in `notebooks/01_cleaning.ipynb`)
70 delivered orders with no delivery date · 56 products with no category · 25 deliveries dated before purchase · 6 purchase dates 10 years in the future · 86 duplicate order rows · 30 duplicate order lines · 15 prices inflated ×100 · 12 negative freight values · 316 duplicate reviews · 8 invalid review scores · 8 undefined or negative payments · 4 card payments with 0 instalments · about 280 payment totals that do not match item totals · about 2,500 city names in variant spellings · 431 lower-case state codes.

## Ethics and Privacy Statement (Kenya Data Protection Act, 2019; Section 3.23)
**Nature of the data.** No real individuals are represented: every customer, ID, order and review is simulated. The pipeline is nevertheless written as if the data were real, so it can be reused on the real Olist data or on a client's data.

**Personal or sensitive fields and how each is handled**
| Field | Risk | Treatment |
|---|---|---|
| `customer_unique_id` | persistent identifier of a person | **Pseudonymised**: re-hashed with salted SHA-256 (16 hex characters); the salt comes from the `CAPSTONE_SALT` environment variable (a demo default is in code and must be changed for real data). Joins still work; the original ID is not stored in the clean tables. |
| `customer_zip_code_prefix`, `seller_zip_code_prefix` | quasi-identifier (location precise enough to single out a person) | **Removed** (data minimisation). City and state remain for regional analysis. |
| `review_comment_message` / `review_comment_title` | free text can contain names, phone numbers or addresses (some generated comments deliberately contain phone-like numbers to show this) | **Removed**; only a `has_comment` flag and the 1–5 score are kept. |
| `customer_city`, `customer_state` | coarse location | Kept; analysed only in aggregate. |
| Order, item and payment amounts | commercial, not personal on their own | Kept; analysed in aggregate. |

**Why published outputs cannot identify individuals**
- Reports, slides, the dashboard data and the Excel pack contain **only aggregated tables and charts** (by month, state, category, segment); no row-level or customer-level data is published.
- Groups with fewer than 30 orders are merged into "Other" in the Excel pack (small-cell suppression); the dashboard export collapses states and categories into larger groups.
- RFM segments are reported as counts, shares and averages, never as lists of customers.
- Health data and special-category data are not used.

**Other safeguards.** Data are used only for the stated analytical purpose; the cleaning log documents every transformation; `db/olist.db` is git-ignored and rebuilt locally. If real customer data were used, the raw files should not be committed to a public repository.
