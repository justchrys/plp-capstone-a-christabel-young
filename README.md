# Where should the next promotion budget go? Retail & E-commerce performance analysis

**PLP Data Analytics Capstone · Track A (Retail and E-commerce)**
Repository: `plp-capstone-a-christabel-young`

> **Data note.** The analysis runs on a **synthetic, Olist-schema dataset** produced by `data/generate_olist_like.py` (seeded, reproducible). Patterns such as "late delivery lowers reviews" were designed into the generator, so the findings below demonstrate the method, not facts about a real retailer. To analyse the real Olist data, put the original CSVs in `data/raw/` (same file names) and re-run the notebooks. See `data/README.md`.

## Business problem
A marketplace's Head of Marketing & Commerce must decide **which customers, categories and regions get the next promotion budget, and who gets a win-back offer.** Growth has been strong, but almost every customer buys only once.

**Analytical questions**
1. Which products, regions and months drive growth?
2. Who are the most valuable customers, and how much revenue comes from repeat buyers?
3. Which high-value customers are at risk of being lost?
4. Does late delivery hurt satisfaction and repeat purchase?
5. Where should the promotion be targeted?

**Success criteria:** name 2–3 specific target segments, categories or regions; quantify the revenue at stake; make every number reproducible; back findings with a correctly interpreted statistical test.

## Key findings
| Finding | Evidence |
|---|---|
| Revenue is growing fast but concentrated | +210% Jan–Jul 2018 vs 2017; SP, RJ, MG = 66% of revenue; top 10 categories = 66% |
| Growth is acquisition-led; customers rarely return | 2.8% repeat purchase rate; returning customers = 3.6% of July 2018 revenue |
| 6,147 high-value customers have lapsed | "At-risk high value" RFM segment = 16% of customers, 27% of historical revenue, ~386 days since last order |
| Late delivery sharply lowers satisfaction | 2.51 vs 4.30 stars; Mann-Whitney U, p < 0.001, rank-biserial r = −0.60 |
| A late first order cuts repeat purchase | 1.1% vs 3.5% reorder within 180 days; chi-square, p < 0.001; −2.4 pp (95% CI −2.9 to −1.9) |
| Late rates are regional | PA 21%, CE 18%, BA 16%, PE 16% vs SP 3.7% |

**Recommendations (assumption-based sizing in `reports/executive_summary.md`):** (1) win back the at-risk high-value segment with a holdout-controlled pilot (≈ BRL 81k at 5% reactivation); (2) direct the next promotion to watches & gifts, health & beauty and sports & leisure (≈ BRL 55k per 7 months at a 5% uplift); (3) fix delivery in PA, CE, BA, PE, mainly a satisfaction lever with small direct revenue.

## Tools
Python 3.12 · pandas · NumPy · SciPy (Mann-Whitney U, chi-square) · matplotlib · SQLite (SQL with CTEs, joins, HAVING, window functions) · openpyxl (Excel) · ReportLab (slides PDF) · Jupyter · Looker Studio (dashboard; see `reports/dashboard_build_guide.md`)

## Repository structure
```
plp-capstone-a-firstname-lastname/
├── README.md
├── requirements.txt
├── data/
│   ├── README.md                  source, licence, grain, Ethics and Privacy Statement
│   ├── generate_olist_like.py     seeded generator (Olist schema, injected quality problems)
│   └── raw/                       8 CSV files (generated)
├── src/
│   ├── cleaning.py                clean_olist() -> (clean tables, cleaning log); quality_audit(); SQLite loader
│   ├── analysis.py                SQL runner, RFM, KPI scorecard, statistical tests, impact scenarios
│   ├── viz.py                     shared chart style
│   └── build_reports.py           builds every file in reports/ from the database
├── notebooks/
│   ├── 01_cleaning.ipynb          six-dimension audit, cleaning log, load to SQLite
│   ├── 02_eda.ipynb               univariate, time series, bivariate, segmentation (RFM)
│   └── 03_analysis.ipynb          SQL results, KPI scorecard, statistical tests, impact sizing
├── sql/queries.sql                9 commented queries (JOINs, GROUP BY/HAVING, window functions)
├── db/olist.db                    created by notebook 01 (git-ignored)
└── reports/
    ├── executive_summary.md       Big Idea, findings, recommendations, impact, limitations
    ├── visual_report.pdf          two-page visual report
    ├── slides.pdf                 10 slides
    ├── stakeholder_summary.xlsx   filterable summary tables with live formulas
    ├── dashboard_build_guide.md   how to build the Looker Studio dashboard from dashboard_data/
    ├── dashboard_data/            aggregated tables for the dashboard
    ├── figures/                   charts used in the report and slides
    ├── cleaning_log.csv · kpi_scorecard.csv
```

## How to run
```bash
git clone https://github.com/justchrys/plp-capstone-a-christabel-young.git
cd plp-capstone-a-christabel-young
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# (optional) regenerate the raw data; the CSVs are already included
python data/generate_olist_like.py --orders 42000 --seed 42 --out data/raw

# run the notebooks IN ORDER (01 creates db/olist.db)
jupyter nbconvert --to notebook --execute --inplace notebooks/01_cleaning.ipynb
jupyter nbconvert --to notebook --execute --inplace notebooks/02_eda.ipynb
jupyter nbconvert --to notebook --execute --inplace notebooks/03_analysis.ipynb

# rebuild the report files (summary, PDFs, Excel, dashboard data)
python src/build_reports.py
```

## Dashboard
https://datastudio.google.com/reporting/8086b464-9487-444e-9c99-45536b64bff1
A static two-page version is in `reports/visual_report.pdf`.

## Author
Christabel  Young · Data Analytics learner, Power Learn Project
LinkedIn:https://www.linkedin.com/in/christabelyoung/ GitHub: https://github.com/justchrys Email: cjchrys23@gmail.com
