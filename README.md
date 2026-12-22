# Which e-mail should a retailer send?

A retailer picked 64,000 past customers at random. A third got an e-mail about men's clothes, a third one about women's clothes, and a third got nothing. Two weeks later, who had bought more?

The averages give a quick answer. What lies behind them decides how far to trust it.

<p align="center"><img src="outputs/result.png" width="820" alt="Order rate by e-mail, and difference in spending with intervals"></p>

## Only 578 people bought anything

That is what 64,000 customers come down to. Their orders also stop dead at two values:

<p align="center"><img src="outputs/spend.png" width="680" alt="Histogram of the 578 order values, with peaks at 29.99 and 499 dollars"></p>

136 orders are exactly $29.99 and 12 are exactly $499.00, so the amounts were probably clipped. Leaving out the $499 orders, or capping orders at $250 or $150, does not change the picture: the men's e-mail stays clearly ahead of silence each time. Its lead over the women's e-mail always clears zero, but only just.

## More buyers, not bigger orders

Spending per customer can rise because more people buy or because they buy more. Here it is only the first:

<p align="center"><img src="outputs/buyers_or_baskets.png" width="780" alt="Share who ordered differs by e-mail, average order does not"></p>

That makes the number of orders the steadier measure. On orders the men's e-mail beats the women's by 0.37 points (95% CI 0.17 to 0.57). On dollars the lead is $0.35 per customer, with an interval from $0.03 to $0.66.

## The comparison that goes wrong

Only 15% of customers visited the website, and it is tempting to look at them alone. Do that, and the men's e-mail seems to raise orders by 27%. Among all customers it is 119%.

The e-mail itself brings people to the site, many of them only curious. Visitors with and without an e-mail are therefore different kinds of people, and the random assignment no longer protects the comparison. Everyone who was assigned stays in.

## Would it help to choose the e-mail for each customer?

Two rules were built on half of the customers and scored on the other half. One used past purchases, the other was a boosted-tree model. The first rule picked the men's e-mail for every group. The second gained $0.004 per customer over sending it to everyone (95% CI -$0.02 to $0.03). That is nothing.

New and older customers do react differently:

<p align="center"><img src="outputs/new_customers.png" width="720" alt="Extra orders by e-mail for new and older customers"></p>

The women's e-mail works on customers who joined within the past year and hardly at all on older ones (p = 0.008 for the difference). This comparison was not planned before the test, so it is an idea for the next one and not a result of this one.

## What I would send

**The men's e-mail, to everyone.** It brings $0.77 more per customer over two weeks (95% CI $0.49 to $1.05). At a 35% margin it pays for itself at any cost below $0.27 per e-mail. The [workbook](outputs/email-decision.xlsx) lets you change the margin and the cost.

What could change my mind:

- **Unsubscribes.** The file does not have them, and they are the main price of writing to everyone.
- **Timing.** Some orders may only have been brought forward. In separate browsing data from OTTO, 22% of people who ordered within 14 days did so after day 7, so I would not run a test shorter than two weeks.
- **The size of the test.** Telling the two e-mails apart on dollars needs about 36,000 customers for each. This test had 21,000.
- **Its age.** One retailer, 2008.

<details>
<summary><b>How it was checked, files and how to run it</b></summary>

The three groups have the expected size (p = 0.90) and are balanced on every trait (largest difference 0.02 standard deviations). SQL rules confirm that every order has a visit and a payment. Rates use Newcombe intervals. Spending uses a normal interval, checked against 5,000 bootstrap draws. The three comparisons are adjusted with Holm's method.

| Assigned to | Customers | Visited | Ordered | Order rate | Spend per customer |
|---|---:|---:|---:|---:|---:|
| No e-mail | 21,306 | 2,262 | 122 | 0.57% | $0.65 |
| Men's e-mail | 21,307 | 3,894 | 267 | 1.25% | $1.42 |
| Women's e-mail | 21,387 | 3,238 | 189 | 0.88% | $1.08 |

[Effects](outputs/effects.csv) · [Segments](outputs/segments.csv) · [Targeting](outputs/policies.csv) · [Analysis code](src/analyze.py) · [SQL checks](sql/load.sql) · [Sources](data/SOURCES.md)

Python 3.12.

```sh
pip install -r requirements.txt
python src/fetch_hillstrom.py
python src/analyze.py
python src/workbook.py
python -m pytest
```

The OTTO step is optional: `python src/fetch_otto.py` (448 MiB), then `python src/otto_journey.py`.

</details>
