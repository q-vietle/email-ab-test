# Email experiment: which campaign to send

A retailer took 64,000 customers who had bought in the past year and randomly assigned each of them to a men's clothing email, a women's clothing email, or no email. This memo uses their orders over the next two weeks to recommend a campaign. The analysis is in SQL (DuckDB) and Python: randomization checks, confidence intervals, power, subgroup tests and cross-fitted targeting.

## Recommendation

Send the men's email to all of these customers. It raised spending by **$0.77 per customer** over two weeks (95% CI $0.49 to $1.05) and the share who ordered from 0.57% to 1.25%. Assuming a 35% margin and a cost of $0.05 per email, that is a net gain of $0.22 per email. The email pays for itself up to a cost of $0.27, or $0.17 at the low end of the interval.

<p align="center"><img src="outputs/result.png" width="820" alt="Share who ordered by email, and differences in spending with intervals"></p>

| Assigned to | Customers | Visited the site | Ordered | Order rate | Spending per customer |
|---|---:|---:|---:|---:|---:|
| No email | 21,306 | 2,262 | 122 | 0.57% | $0.65 |
| Men's email | 21,307 | 3,894 | 267 | 1.25% | $1.42 |
| Women's email | 21,387 | 3,238 | 189 | 0.88% | $1.08 |

## How success is measured

The file comes without a test plan, so the roles below are my choice.

| Role | Metric | Smallest gap the test detects with 80% power |
|---|---|---|
| Primary | Spending per assigned customer | $0.41 against no email, $0.45 between emails |
| Secondary | Share of customers who ordered | 0.22 points against no email, 0.27 between emails |
| Guardrail | Unsubscribes | Missing from the file |

Every customer stays in the group they were assigned to, including those who never visited the site. The groups have the expected sizes (p = 0.90) and similar histories (largest difference 0.02 standard deviations).

## Evidence

### Large orders

Only 578 customers ordered, so a few large orders could drive the average. The amounts pile up at the lowest value, $29.99, and at the highest, $499, which suggests that they were limited when the file was made.

<p align="center"><img src="outputs/spend.png" width="640" alt="Histogram of the 578 order values, with 136 at 29.99 dollars and 12 at 499 dollars"></p>

I repeated the comparison with the $499 orders counted as zero, and with orders capped at $250 and at $150. The men's email beats no email each time, by at least $0.35 at the low end of the interval. Its lead over the women's email is less certain: $0.35 per customer as recorded, with an interval from $0.03 to $0.66 that stays just above zero in the other versions.

### Buyers and order size

The gain comes mostly from more buyers. The share who ordered clearly differs between groups. The average order is $114 with the men's email and $114 without, although the difference could be about $23 in either direction. This second comparison covers buyers only, a group the email itself helped to select, so it is descriptive.

<p align="center"><img src="outputs/buyers_or_baskets.png" width="760" alt="Share who ordered and average order among buyers, with intervals"></p>

On orders, the men's email leads the women's by 0.37 points (95% CI 0.17 to 0.57), a firmer result than the one on dollars.

### Site visitors only

Looking only at site visitors would hide most of the effect. Among the 15% who visited, the men's email raises orders by 27%. Among everyone assigned, it raises them by 119%. The email brings many extra visitors, and only about 9 in 100 of those extra visits end in an order.

### Choosing the email for each customer

I tested two rules, each scored on customers it had not seen (five folds, repeated ten times). Compared with sending everyone the men's email, picking the best email for each past purchase category changes profit by -$0.03 per customer (standard error $0.03), and a boosted tree model by -$0.04 (standard error $0.04). The first rule chose the men's email for every category in 26 of 50 versions, so a single split could have pointed either way. Neither rule improves on one email for everyone.

## Risks

- Unsubscribes: these customers spent $242 on average in the past year, about $85 in margin. If more than 1 in 386 emails costs the retailer such a customer for a year, the gain is gone. At the low end of the interval the limit is 1 in 707.
- Timing: the test covers two weeks. Some orders may have been brought forward from later weeks.
- Assumptions: margin and cost per email are assumed. The [workbook](outputs/email-decision.xlsx) recalculates the decision when they change.
- Scope: one retailer, in 2008.

## What to test next

The women's email may suit customers who joined within the past year. It raised their order rate by 0.53 points, against 0.09 points for existing customers.

<p align="center"><img src="outputs/new_customers.png" width="700" alt="Extra orders by email for new and existing customers, with intervals"></p>

The difference has p = 0.008, but it is one of 22 subgroup comparisons, and after adjusting for all of them p = 0.17. That makes it a hypothesis worth a test of its own: both emails and a no-email group among new customers, followed for longer than two weeks, with unsubscribes recorded. With 40,000 customers per group, such a test could detect a gap of 0.20 points between the emails.

<p align="center"><img src="outputs/power.png" width="640" alt="Smallest detectable gap in orders by number of customers per group"></p>

## Notes and files

All intervals are 95% and unadjusted. Holm's method adjusts the p-values of the three spending comparisons and, separately, of the 22 subgroup comparisons. Rates use Newcombe intervals; spending uses normal intervals, which match 5,000 bootstrap draws. Adjusting for past behavior (as in CUPED) changes the standard errors by less than 0.2%, because past purchases say little about who orders in a given two weeks.

[Effects](outputs/effects.csv) · [Robustness](outputs/robustness.csv) · [Power](outputs/power.csv) · [Subgroups](outputs/interactions.csv) · [Targeting](outputs/policies.csv) · [Adjustment](outputs/adjusted.csv) · [Decision numbers](outputs/decision.json) · [Subgroup SQL](sql/segments.sql) · [Source](data/SOURCES.md)

Python 3.12:

```sh
pip install -r requirements.txt
python src/fetch_hillstrom.py
python src/analyze.py
python src/figures.py
python src/workbook.py
python -m pytest
```
