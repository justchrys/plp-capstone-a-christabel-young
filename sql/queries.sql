-- =====================================================================================
-- PLP Capstone (Track A) -- SQL analysis on db/olist.db (SQLite >= 3.25)
-- Revenue definition used throughout: SUM(price + freight_value) = order_items.line_total,
-- delivered orders only unless stated. is_late is NULL when delivery is not measurable,
-- so AVG(is_late) automatically ignores those orders.
-- Each query starts with a "-- Qn | title" marker; notebooks/03_analysis.ipynb runs them by name.
-- =====================================================================================


-- Q1 | Monthly revenue, orders and month-over-month growth
-- Analytical question 1: how has revenue trended and when does it spike?
-- Techniques: CTE + LAG() window function.
-- Caution: the latest month (2018-08) is incomplete (orders still in transit are not 'delivered'),
-- so its revenue and MoM growth are understated and should be excluded from trend statements.
WITH monthly AS (
    SELECT o.purchase_month,
           COUNT(DISTINCT o.order_id)     AS orders,
           ROUND(SUM(i.line_total), 2)    AS revenue
    FROM orders o
    JOIN order_items i ON i.order_id = o.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY o.purchase_month
)
SELECT purchase_month,
       orders,
       revenue,
       ROUND(100.0 * (revenue - LAG(revenue) OVER (ORDER BY purchase_month))
             / LAG(revenue) OVER (ORDER BY purchase_month), 1) AS mom_growth_pct
FROM monthly
ORDER BY purchase_month;


-- Q2 | Top 10 categories by revenue with share and cumulative (Pareto) share
-- Analytical question 1: which products drive revenue?
-- Techniques: 3-table JOIN, SUM() OVER () for the share, running SUM() OVER (ORDER BY ...).
WITH cat AS (
    SELECT p.product_category_name_english AS category,
           COUNT(DISTINCT o.order_id)      AS orders,
           ROUND(SUM(i.line_total), 2)     AS revenue
    FROM orders o
    JOIN order_items i ON i.order_id   = o.order_id
    JOIN products    p ON p.product_id = i.product_id
    WHERE o.order_status = 'delivered'
    GROUP BY p.product_category_name_english
)
SELECT category,
       orders,
       revenue,
       ROUND(100.0 * revenue / SUM(revenue) OVER (), 1)                                  AS share_pct,
       ROUND(100.0 * SUM(revenue) OVER (ORDER BY revenue DESC) / SUM(revenue) OVER (), 1) AS cumulative_share_pct
FROM cat
ORDER BY revenue DESC
LIMIT 10;


-- Q3 | State performance: revenue, basket size and delivery
-- Analytical question 1 and 4: which regions drive revenue, and where is delivery weakest?
-- Techniques: JOINs, GROUP BY ... HAVING (ignore states with fewer than 300 delivered orders so
-- percentages are not driven by tiny samples).
WITH order_rev AS (
    SELECT order_id, SUM(line_total) AS revenue
    FROM order_items
    GROUP BY order_id
)
SELECT c.customer_state                       AS state,
       COUNT(*)                               AS orders,
       ROUND(SUM(r.revenue), 0)               AS revenue,
       ROUND(AVG(r.revenue), 2)               AS avg_order_value,
       ROUND(AVG(o.delivery_days), 1)         AS avg_delivery_days,
       ROUND(100.0 * AVG(o.is_late), 1)       AS late_pct
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
JOIN order_rev r ON r.order_id    = o.order_id
WHERE o.order_status = 'delivered'
GROUP BY c.customer_state
HAVING COUNT(*) >= 300
ORDER BY revenue DESC;


-- Q4 | How many customers buy more than once?
-- Analytical question 2: who are our repeat (high-value) customers?
-- Techniques: nested aggregation (per-customer, then per-frequency), GROUP BY ... HAVING
-- (HAVING keeps only customers with at least one delivered order).
SELECT orders_placed,
       COUNT(*)                                               AS customers,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)     AS pct_of_customers,
       ROUND(SUM(total_spend), 0)                             AS revenue,
       ROUND(AVG(total_spend), 2)                             AS avg_spend_per_customer
FROM (
    SELECT c.customer_unique_id,
           COUNT(DISTINCT o.order_id) AS orders_placed,
           SUM(i.line_total)          AS total_spend
    FROM orders o
    JOIN customers   c ON c.customer_id = o.customer_id
    JOIN order_items i ON i.order_id    = o.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
    HAVING COUNT(DISTINCT o.order_id) >= 1
)
GROUP BY orders_placed
ORDER BY orders_placed;


-- Q5 | Review score by lateness bucket
-- Analytical question 4: does late delivery hurt customer satisfaction?
-- Techniques: JOIN to reviews, CASE bucketing, conditional aggregation.
SELECT CASE
           WHEN o.delay_days <= 0 THEN '1. On time or early'
           WHEN o.delay_days <= 3 THEN '2. 1-3 days late'
           WHEN o.delay_days <= 7 THEN '3. 4-7 days late'
           ELSE                        '4. 8+ days late'
       END                                              AS delivery_outcome,
       COUNT(*)                                         AS reviewed_orders,
       ROUND(AVG(r.review_score), 2)                    AS avg_review_score,
       ROUND(100.0 * AVG(r.review_score <= 2), 1)       AS pct_1_2_star
FROM orders o
JOIN reviews r ON r.order_id = o.order_id
WHERE o.has_valid_delivery = 1
GROUP BY delivery_outcome
ORDER BY delivery_outcome;


-- Q6 | States ranked by late-delivery rate, with their average review score
-- Analytical question 4/5: where should operations effort go first?
-- Techniques: JOINs, GROUP BY ... HAVING, RANK() window function over an aggregate.
SELECT c.customer_state                         AS state,
       COUNT(*)                                 AS reviewed_orders,
       ROUND(100.0 * AVG(o.is_late), 1)         AS late_pct,
       ROUND(AVG(r.review_score), 2)            AS avg_review_score,
       RANK() OVER (ORDER BY AVG(o.is_late) DESC) AS late_rank
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
JOIN reviews   r ON r.order_id    = o.order_id
WHERE o.has_valid_delivery = 1
GROUP BY c.customer_state
HAVING COUNT(*) >= 300
ORDER BY late_rank;


-- Q7 | New versus returning customer revenue by month
-- Analytical question 2: how much revenue comes from repeat buyers?
-- Techniques: ROW_NUMBER() OVER (PARTITION BY customer ...) to number each customer's orders.
WITH ranked AS (
    SELECT o.order_id,
           o.purchase_month,
           ROW_NUMBER() OVER (PARTITION BY c.customer_unique_id
                              ORDER BY o.order_purchase_timestamp) AS order_seq
    FROM orders o
    JOIN customers c ON c.customer_id = o.customer_id
    WHERE o.order_status NOT IN ('canceled', 'unavailable')
),
order_rev AS (
    SELECT order_id, SUM(line_total) AS revenue
    FROM order_items
    GROUP BY order_id
)
SELECT r.purchase_month,
       ROUND(SUM(CASE WHEN r.order_seq = 1 THEN v.revenue ELSE 0 END), 0) AS new_customer_revenue,
       ROUND(SUM(CASE WHEN r.order_seq > 1 THEN v.revenue ELSE 0 END), 0) AS returning_customer_revenue,
       ROUND(100.0 * SUM(CASE WHEN r.order_seq > 1 THEN v.revenue ELSE 0 END) / SUM(v.revenue), 1) AS returning_share_pct
FROM ranked r
JOIN order_rev v ON v.order_id = r.order_id
GROUP BY r.purchase_month
ORDER BY r.purchase_month;


-- Q8 | Which categories are growing fastest? (Jan-Jul 2018 vs Jan-Jul 2017)
-- Analytical question 1 and 5: where should the next promotion go?
-- Same 7-month window in both years so seasonality and partial months do not distort growth.
-- Techniques: conditional aggregation, subquery, HAVING (base-period revenue of at least 20,000 BRL).
SELECT category,
       rev_2017,
       rev_2018,
       ROUND(100.0 * (rev_2018 - rev_2017) / rev_2017, 1) AS yoy_growth_pct,
       ROUND(rev_2018 - rev_2017, 0)                      AS revenue_added
FROM (
    SELECT p.product_category_name_english AS category,
           ROUND(SUM(CASE WHEN o.purchase_month BETWEEN '2017-01' AND '2017-07' THEN i.line_total ELSE 0 END), 0) AS rev_2017,
           ROUND(SUM(CASE WHEN o.purchase_month BETWEEN '2018-01' AND '2018-07' THEN i.line_total ELSE 0 END), 0) AS rev_2018
    FROM orders o
    JOIN order_items i ON i.order_id   = o.order_id
    JOIN products    p ON p.product_id = i.product_id
    WHERE o.order_status = 'delivered'
    GROUP BY p.product_category_name_english
    HAVING SUM(CASE WHEN o.purchase_month BETWEEN '2017-01' AND '2017-07' THEN i.line_total ELSE 0 END) >= 20000
)
ORDER BY yoy_growth_pct DESC;


-- Q9 | Payment mix
-- Supporting question: how do customers pay, and does instalment use change basket size?
-- Techniques: JOIN, GROUP BY, share via SUM() OVER ().
SELECT pay.payment_type,
       COUNT(DISTINCT o.order_id)                                       AS orders,
       ROUND(100.0 * COUNT(DISTINCT o.order_id)
             / SUM(COUNT(DISTINCT o.order_id)) OVER (), 1)              AS share_pct,
       ROUND(SUM(pay.payment_value) / COUNT(DISTINCT o.order_id), 2)    AS avg_paid_per_order,
       ROUND(AVG(pay.payment_installments), 1)                          AS avg_instalments
FROM orders o
JOIN payments pay ON pay.order_id = o.order_id
WHERE o.order_status = 'delivered'
GROUP BY pay.payment_type
ORDER BY orders DESC;
