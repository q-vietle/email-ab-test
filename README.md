# Which e-mail should a retailer send?

**Send the men's e-mail to everyone.** In a real randomized test of 64,000 customers, it raised spending by **$0.77 per customer** over two weeks (95% CI $0.49 to $1.05) and more than doubled orders, from 0.57% to 1.25% of customers. At a 35% margin it pays for itself at any cost below $0.27 per e-mail. Choosing the e-mail customer by customer added nothing measurable.

![Order rate by e-mail and difference in spend](outputs/result.png)

| Assigned to | Customers | Visited | Ordered | Order rate | Spend per customer |
|---|---:|---:|---:|---:|---:|
| No e-mail | 21,306 | 2,262 | 122 | 0.57% | $0.65 |
| Men's e-mail | 21,307 | 3,894 | 267 | 1.25% | $1.42 |
| Women's e-mail | 21,387 | 3,238 | 189 | 0.88% | $1.08 |

## What I did

1. **Checked the experiment before reading results.** The three groups are the expected size (p = 0.90) and every customer trait is balanced (largest difference 0.02 standard deviations). SQL rules confirm that every order has a visit and a payment.
2. **Kept every assigned customer in the denominator.** Only 15% visited the site. Comparing visitors only would break the randomization.
3. **Used intervals that suit the data.** Newcombe intervals for rates; for spending, where 99% of customers spent nothing, a normal interval checked against 5,000 bootstrap draws. Three comparisons were adjusted with Holm's method.
4. **Tested whether targeting helps.** I learned two targeting rules on half the customers and scored them on the other half: one rule per past purchase category, and a boosted-tree model.

## What the test can and cannot say

- **Men's beats women's, but only just.** The difference is $0.35 per customer (95% CI $0.03 to $0.66, adjusted p = 0.03). A test planned to detect a gap this size would need about 36,000 customers per e-mail; this one had 21,000.
- **Targeting did not pay.** The category rule chose the men's e-mail for every group. The tree model gained $0.004 per customer over sending it to everyone (95% CI −$0.02 to $0.03).
- **The women's e-mail works for past women's buyers** (+$0.63) about as well as the men's e-mail does (+$0.62). For customers who bought only men's items it shows no clear effect.
- **Limits.** One retailer, two weeks, 2008. The data cannot show unsubscribes, repeat purchases or whether orders were only brought forward. Margin and e-mail cost are my assumptions.

## How long should such a test run?

In separate browsing data from OTTO, 1.2 million users were followed from their first visit. Of those who ordered within 14 days, 78% had ordered by day 7, and 60% of first orders within the week came in the first 24 hours. A two-week window catches orders that a one-week window would miss.

## Files

[Decision workbook](outputs/email-decision.xlsx) (change margin and cost, see the recommendation) · [Effects](outputs/effects.csv) · [Segments](outputs/segments.csv) · [Targeting policies](outputs/policies.csv) · [Analysis code](src/analyze.py) · [SQL checks](sql/load.sql) · [Sources](data/SOURCES.md)

## Run it

Python 3.12.

```sh
pip install -r requirements.txt
python src/fetch_hillstrom.py
python src/analyze.py
python src/workbook.py
python -m pytest
```

The OTTO step is optional: `python src/fetch_otto.py` (448 MiB), then `python src/otto_journey.py`.
