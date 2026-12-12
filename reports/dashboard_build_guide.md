# Building the Looker Studio dashboard (Lab 4.7)

I cannot publish a Looker Studio report from this repository, so this guide lists exactly what to build from the tidy files in `reports/dashboard_data/`. Add the live link to the main `README.md` when done (set sharing to "Anyone with the link can view").

## 1. Data sources (Add data -> File Upload, or Google Sheets)
| File | Grain | Use |
|---|---|---|
| `sales_by_month_state_category.csv` | month x state group x category group | revenue and order-line trend, state and category breakdowns |
| `delivery_by_month_state.csv` | month x state group | delivery and satisfaction metrics, geo chart (`state_iso` = BR-SP etc.) |
| `customer_segments.csv` | RFM segment | customer value breakdown |
| `kpi_scorecard.csv` | KPI | reference for definitions |

Set `month` to type Date (YYYY-MM-DD), `revenue` to Currency (BRL).

## 2. Calculated fields (on delivery_by_month_state)
- On-time rate = `1 - SUM(late_deliveries) / SUM(valid_deliveries)`
- Late rate = `SUM(late_deliveries) / SUM(valid_deliveries)`
- Avg delivery days = `SUM(delivery_days_sum) / SUM(valid_deliveries)`
- Avg review score = `SUM(review_score_sum) / SUM(reviews)`
- Avg order value = `SUM(revenue) / SUM(delivered_orders)`

## 3. Layout (one page, 16:9)
1. **Header row, scorecards:** Revenue, Delivered orders, Avg order value, On-time rate, Avg review score (use the same blue; one orange highlight only for the metric that needs attention, on-time rate).
2. **Trend:** time series of revenue by month (exclude 2018-08, which is incomplete; use a date-range control ending 2018-07-31).
3. **Breakdown 1:** bar chart, revenue by `state_group` (sorted descending).
4. **Breakdown 2:** bar chart, revenue by `category_group`.
5. **Geo chart:** late rate by `state_iso` (Geo chart, region = Brazil, dimension = `state_iso`).
6. **Segments:** bar chart of `% of revenue` vs `% of customers` by segment (customer_segments).
7. **Filter controls:** date range, `state_group` drop-down, `category_group` drop-down.

## 4. Design checks (Week 4)
Action titles that state the takeaway; one highlight colour; no 3-D or pie charts; consistent number formats (BRL, %); left-aligned titles; legends only where needed; test the filters and the mobile view before sharing.
