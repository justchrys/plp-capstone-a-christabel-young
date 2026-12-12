# Executive Summary: where should the next promotion budget go?

**For:** Head of Marketing & Commerce  |  **Analyst:** Chr1stabel Young  |  **Data:** marketplace orders, Jan 2017 – Aug 2018 (40,197 delivered orders, 39,088 customers)
**Data note:** the dataset is a synthetic, Olist-schema demonstration set (see Limitations). Methods and code are reproducible; findings describe this dataset only.

## The Big Idea
**Acquisition has been the engine; retention is the opportunity.** Monthly revenue grew about 8x between January 2017 and July 2018, yet 97% of customers have bought only once. The next promotion budget will earn more by **winning back high-value customers who went quiet** and **backing the categories that are already growing**, while fixing the late deliveries that make customers leave unhappy and not return.

## Key findings
1. **Growth is strong but concentrated.** Revenue in Jan–Jul 2018 was 210% above the same months of 2017. SP, RJ, MG generate 66% of revenue and the top ten categories 66%.
2. **The categories adding the most revenue are watches_gifts, health_beauty and sports_leisure** (+BRL 311k, +288k and +208k year-on-year, all above 250% growth).
3. **Customers rarely return.** Only 2.8% of customers have ordered twice, and returning customers account for just 3.6% of July 2018 revenue.
4. **6,147 high-value customers have lapsed.** The "At-risk high value" segment is 16% of customers and 27% of historical revenue; their last order was on average 386 days before the data ends. Champions (recent, high-value) are another 27% of revenue.
5. **Late delivery drives unhappy customers and lost repeat business.** 92% of orders arrive on time, but late rates reach 21% in PA, 18% in CE, 16% in BA and 16% in PE (São Paulo: 3.7%).
   - Late orders average **2.51 stars versus 4.30** on time (difference -1.79, 95% CI -1.84 to -1.73; Mann-Whitney U, p < 0.001; large effect, rank-biserial r = -0.60).
   - Customers whose **first order was late** reordered within 180 days **1.1% of the time versus 3.5%** after an on-time first order (-2.4 percentage points, 95% CI -2.9 to -1.9; chi-square, p < 0.001).

## Recommendations
| # | Action | Who / when | Target and expected impact (assumption-based) |
|---|---|---|---|
| 1 | **Win back the 6,147 "At-risk high value" customers** with a targeted offer. Keep a 10% holdout group to measure true lift. | CRM / Marketing; pilot in the next campaign cycle | Reactivate **5%** (~307 customers): about **+BRL 81,477** (range BRL 32,591–130,363 at 2–8%) |
| 2 | **Put the next promotion budget into watches_gifts, health_beauty, sports_leisure**, launching first in SP, RJ and MG where delivery is fastest and a late order is least likely. | Category managers; next promotion | A **5% uplift** on these categories' Jan–Jul 2018 revenue of BRL 1,093,639 is about **+BRL 54,682** per 7 months |
| 3 | **Fix delivery in PA, CE, BA, PE**: renegotiate carriers on these routes, or set more realistic promised dates, because the penalty comes from missing the promise, not from how slow delivery is. | Operations / Logistics; this quarter | Cut the national late rate by one third (8.1% to 5.4%): about **+1.4 points** of 4–5 star reviews and +0.05 average score |

## Business impact
Central case for the two revenue levers over roughly seven months is about **BRL 136,159**, roughly 25% of one month's revenue (552,224 in July 2018). That is meaningful but modest, which is the honest message: **delivery improvements are chiefly a satisfaction and brand lever** (direct repeat revenue only about BRL 4,170, because few customers repeat), while **retention is the larger lever**. Success measures: reactivation rate versus holdout, repeat purchase rate (now 2.8%), on-time rate (now 91.9%) and average review score (now 4.15).

## Limitations
- **Synthetic data.** The relationships were built into the generator; results show the method, not facts about a real retailer. Re-run the pipeline on the real Olist files for real findings.
- **Association, not proof.** Late orders may differ in unmeasured ways; the gap persists within each large state, which reduces but does not remove this risk.
- **Assumptions drive the impact figures.** Conversion (2–8%), promotion uplift (5%) and late-rate reduction (one third) are assumptions; a controlled pilot would measure them. No cost data was available, so this is revenue impact, not profit or ROI.
- **Incomplete final month.** August 2018 is excluded from trend statements because many of its orders were still in transit.
- **Relative segments.** RFM segments use quintiles, so "at risk" is relative to this customer base, not an absolute threshold.
