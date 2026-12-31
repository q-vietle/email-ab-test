# Email A/B test with 64,000 customers

A retailer randomly assigned 64,000 customers to a men's clothing email, a women's clothing email or no email. Which email should it send, does it pay for itself, and should the choice depend on the customer?

The men's email raised spending by **$0.77 per customer** over two weeks (95% CI $0.49 to $1.05). It pays for itself at any cost below $0.27 per email if the margin is 35%. None of three rules for choosing the email customer by customer does clearly better than sending the men's email to everyone.

<p align="center"><img src="outputs/result.png" width="820" alt="Share who ordered by email, and differences in spending with intervals"></p>

## Data

Kevin Hillstrom's [email challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html) from 2008. All customers had bought from the retailer in the past year. The file has one row per customer with the assigned email, past purchases, area and channel, and whether the customer visited the site, ordered and how much they spent in the following two weeks. Details are in [data/SOURCES.md](data/SOURCES.md).

The groups have the expected sizes (p = 0.90) and similar histories (largest difference 0.02 standard deviations). Only 578 customers ordered. Order values pile up at the lowest amount, $29.99, and at the highest, $499, which suggests that they were limited when the file was made.

<p align="center"><img src="outputs/spend.png" width="640" alt="Histogram of the 578 order values, with 136 at 29.99 dollars and 12 at 499 dollars"></p>

## Methods

- **Outcomes.** The main outcome is spending per assigned customer, the second is the share who ordered. The file comes without a test plan, so this order is my choice. Everyone stays in the group they were assigned to, including customers who never visited the site.
- **Intervals.** Newcombe intervals for rates and normal intervals for spending, which match 5,000 bootstrap draws. Holm's method adjusts the p-values of the three spending comparisons and, separately, of 22 subgroup comparisons (11 traits, two emails).
- **Large orders.** The spending comparison is repeated with the $499 orders counted as zero, and with orders capped at $250 and at $150.
- **Profit.** Margin (35%) and cost per email ($0.05) are assumptions. The [workbook](outputs/email-decision.xlsx) recalculates the decision when they change.
- **Choosing the email by customer.** One rule sends the women's email to customers who bought only women's items and the men's email to the rest. Two rules are learned from the data: the most profitable email for each past purchase category, and a boosted tree model. The learned rules are scored on customers they have not seen (five folds, repeated ten times).

Subgroups and group totals are computed in SQL (DuckDB), the rest in Python.

## Results

| Assigned to | Customers | Visited the site | Ordered | Order rate | Spending per customer |
|---|---:|---:|---:|---:|---:|
| No email | 21,306 | 2,262 | 122 | 0.57% | $0.65 |
| Men's email | 21,307 | 3,894 | 267 | 1.25% | $1.42 |
| Women's email | 21,387 | 3,238 | 189 | 0.88% | $1.08 |

### Which email

Both emails beat no email. The men's email also beats the women's: by 0.37 points on orders (95% CI 0.17 to 0.57) and, less certainly, by $0.35 per customer on spending ($0.03 to $0.66). The spending differences keep their direction, with intervals above zero, in every version that limits large orders.

The gain comes mostly from more buyers. The average order is $114 with the men's email and $114 without, although the difference could be about $23 in either direction. That comparison covers buyers only, a group the email itself helped to select, so it is descriptive.

<p align="center"><img src="outputs/buyers_or_baskets.png" width="760" alt="Share who ordered and average order among buyers, with intervals"></p>

Looking only at site visitors would hide most of the effect. Among the 15% who visited, the men's email raises orders by 27%. Among everyone assigned, it raises them by 119%.

### Does it pay

At a 35% margin and $0.05 per email, the men's email earns a net $0.22 per customer. It breaks even at a cost of $0.27, or $0.17 at the low end of the interval. At $0.05 per email, any margin above 6.5% is enough, or 10.3% at the low end.

The file does not record unsubscribes. These customers spent $242 on average in the past year, about $85 in margin. If more than 1 in 386 emails costs the retailer such a customer for a year, the gain is gone. At the low end of the interval the limit is 1 in 707.

### One email for everyone, or a choice by customer

The men's email raises orders whatever the customer bought before. The women's email shows a clear effect only among customers who bought only women's items, and there the two emails perform about the same: 0.57 extra orders per 100 with the men's, 0.51 with the women's.

<p align="center"><img src="outputs/past_purchases.png" width="700" alt="Extra orders by email and past purchases, with intervals"></p>

So matching the email to past purchases gains nothing measurable, and neither do the learned rules.

| Rule | Profit per customer compared with the men's email to everyone | 95% CI |
|---|---:|---:|
| Women's email to buyers of women's items only | $0.00 | -$0.06 to $0.07 |
| Best email per past purchase category, learned | -$0.03 | -$0.08 to $0.02 |
| Boosted trees | -$0.04 | -$0.10 to $0.03 |

The differences between subgroups are themselves uncertain. The strongest of the 22, a larger effect of the women's email on customers who had bought women's items, has p = 0.006, and p = 0.12 after adjusting for all of them.

### What the test could detect

With about 21,300 customers per group, the test finds a gap of $0.41 in spending against no email with 80% power, and $0.45 between the emails. On orders it finds 0.22 and 0.27 points. With 40,000 per group, a gap of 0.20 points between the emails would be enough.

<p align="center"><img src="outputs/power.png" width="640" alt="Smallest detectable gap in orders by number of customers per group"></p>

Adjusting for past behavior (as in CUPED) changes the standard errors by less than 0.2%, because past purchases say little about who orders in a given two weeks.

## Limitations

- The test covers two weeks. Some orders may have been brought forward from later weeks.
- Margin, cost per email and the value of a lost customer are assumptions.
- The rule based on women's items was chosen with the subgroup results in view, so it needs a new test.
- One retailer, in 2008.

## Reproduce

Python 3.12:

```sh
pip install -r requirements.txt
python src/fetch_hillstrom.py
python src/analyze.py
python src/figures.py
python src/workbook.py
python -m pytest
```

Tables: [effects](outputs/effects.csv) · [large orders](outputs/robustness.csv) · [past purchases](outputs/past_purchases.csv) · [subgroups](outputs/interactions.csv) · [rules](outputs/policies.csv) · [power](outputs/power.csv) · [adjustment](outputs/adjusted.csv) · [profit](outputs/decision.json)
