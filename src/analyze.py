"""Which email should the retailer send? Main analysis of a randomized test. Writes the tables in outputs/."""
import json
from itertools import combinations

import numpy as np
import pandas as pd
from scipy import stats

from experiment import (ARMS, CFG, CONTROL, COST, MARGIN, MENS, OUT, PAIRS, WOMENS, Z, assignment_p, bootstrap, detectable_mean,
                        detectable_rate, holm, load, newcombe, welch)
from targeting import cross_fit


def compare(d, rng):
    """All three pairs of arms on spend, orders and visits. Only the spend p-values are adjusted (Holm)."""
    rows = []
    for treated, base in PAIRS:
        a, b = d[d.arm == treated], d[d.arm == base]
        row = {"comparison": f"{treated} vs {base}", "n_first": len(a), "n_second": len(b)}
        for metric in ["visit", "conversion"]:
            est, low, high = newcombe(a[metric].sum(), len(a), b[metric].sum(), len(b))
            row |= {f"{metric}_diff_pp": 100 * est, f"{metric}_low": 100 * low, f"{metric}_high": 100 * high}
        among_visitors = a[a.visit == 1].conversion.mean() / b[b.visit == 1].conversion.mean()
        row |= {"order_lift_pct": 100 * (a.conversion.mean() / b.conversion.mean() - 1),
                "order_lift_among_visitors_only_pct": 100 * (among_visitors - 1),
                "extra_orders_per_extra_visit": row["conversion_diff_pp"] / row["visit_diff_pp"]}
        est, low, high, p = welch(a.spend, b.spend)
        blow, bhigh = bootstrap(a.spend, b.spend, CFG["inference"]["bootstrap_draws"], rng)
        row |= {"spend_diff_usd": est, "spend_low": low, "spend_high": high,
                "spend_boot_low": blow, "spend_boot_high": bhigh, "spend_p": p}
        rows.append(row)
    out = pd.DataFrame(rows)
    out["spend_p_holm"] = holm(out.spend_p)
    return out


def balance(d):
    """Largest standardized mean difference between any two arms for each covariate."""
    x = pd.get_dummies(d[["recency", "history", "bought_mens", "bought_womens", "new_customer", "area", "channel"]],
                       columns=["area", "channel"]).astype(float)
    g = x.groupby(d.arm)
    m, v = g.mean(), g.var()
    return pd.Series({c: max(abs(m.loc[a, c] - m.loc[b, c]) / np.sqrt((v.loc[a, c] + v.loc[b, c]) / 2)
                             for a, b in combinations(ARMS, 2)) for c in x}, name="largest_smd").sort_values(ascending=False)


def order_values(d):
    """How many orders sit exactly at the lowest and highest value, and the average order in each arm."""
    b = d[d.spend > 0]
    limits = pd.DataFrame([["buyers", len(b)], ["lowest order", b.spend.min()], ["orders at the lowest value", (b.spend == b.spend.min()).sum()],
                           ["highest order", b.spend.max()], ["orders at the highest value", (b.spend == b.spend.max()).sum()]],
                          columns=["measure", "value"])
    rows = []
    for arm in ARMS:
        a, c = b[b.arm == arm].spend, b[b.arm == CONTROL].spend
        half = Z * a.std() / np.sqrt(len(a))
        gap = welch(a, c)[:3] if arm != CONTROL else (np.nan,) * 3
        rows.append([arm, len(a), a.mean(), a.mean() - half, a.mean() + half, *gap])
    return limits, pd.DataFrame(rows, columns=["arm", "buyers", "average_order", "low", "high", "vs_no_email", "vs_low", "vs_high"])


def robustness(d):
    """Do the largest orders drive the result? The top value seems to be a cap, so it is removed or lowered."""
    top = d.spend.max()
    versions = {"As recorded": d.spend, f"Orders at ${top:.0f} counted as zero": d.spend.where(d.spend < top, 0),
                "Orders capped at $250": d.spend.clip(upper=250), "Orders capped at $150": d.spend.clip(upper=150)}
    rows = [[name, f"{a} vs {b}", *welch(spend[d.arm == a], spend[d.arm == b])]
            for name, spend in versions.items() for a, b in PAIRS]
    return pd.DataFrame(rows, columns=["version", "comparison", "spend_diff_usd", "low", "high", "p"])


def interactions(traits):
    """Does the effect of an email on orders depend on a trait? One test per trait and email, Holm across all of them."""
    t = traits.set_index(["trait", "has_trait", "arm"]).sort_index()
    variance = t.order_rate * (1 - t.order_rate) / t.customers
    rows = []
    for trait in traits.trait.unique():
        for email in [MENS, WOMENS]:
            effect, low, high = zip(*[newcombe(t.ordered[trait, side, email], t.customers[trait, side, email],
                                               t.ordered[trait, side, CONTROL], t.customers[trait, side, CONTROL]) for side in (True, False)])
            se = np.sqrt(sum(variance[trait, side, arm] for side in (True, False) for arm in (email, CONTROL)))
            rows.append([trait, email, *(100 * np.array([effect[0], low[0], high[0], effect[1], low[1], high[1]])),
                         2 * stats.norm.sf(abs(effect[0] - effect[1]) / se)])
    out = pd.DataFrame(rows, columns=["trait", "email", "with_trait_pp", "with_low", "with_high",
                                      "without_trait_pp", "without_low", "without_high", "p"])
    out["p_holm"] = holm(out.p)
    return out.sort_values("p")


def past_purchases(d):
    """Every pair of arms within each past purchase category, on orders and spend."""
    rows = []
    for category in ["mens only", "womens only", "both"]:
        g = d[d.past_category == category]
        for treated, base in PAIRS:
            a, b = g[g.arm == treated], g[g.arm == base]
            orders = newcombe(a.conversion.sum(), len(a), b.conversion.sum(), len(b))
            rows.append([category, f"{treated} vs {base}", len(a), len(b), *(100 * np.array(orders)), *welch(a.spend, b.spend)[:3]])
    return pd.DataFrame(rows, columns=["past_category", "comparison", "n_first", "n_second", "conversion_diff_pp", "conversion_low",
                                       "conversion_high", "spend_diff_usd", "spend_low", "spend_high"])


def adjusted_effect(d, metric, treated, base):
    """Effect of an email with and without regression on what was known before the test (the idea behind CUPED)."""
    g = d[d.arm.isin([treated, base])]
    x = pd.get_dummies(g[["history", "recency", "bought_mens", "bought_womens", "new_customer", "area", "channel"]],
                       columns=["area", "channel"], drop_first=True).astype(float)
    email = (g.arm == treated).to_numpy(float)
    y = g[metric].to_numpy(float)

    def fit(columns):
        q = np.column_stack([np.ones(len(y)), email, *columns])
        bread = np.linalg.inv(q.T @ q)
        residual = y - q @ (bread @ q.T @ y)
        meat = (q * residual[:, None] ** 2).T @ q * len(y) / (len(y) - q.shape[1])  # HC1
        return (bread @ q.T @ y)[1], np.sqrt((bread @ meat @ bread)[1, 1])
    plain, adjusted = fit([]), fit([((x - x.mean()) / x.std()).to_numpy()])
    return [*plain, *adjusted, 100 * (adjusted[1] / plain[1] - 1)]


def power_table(d, funnel):
    n = len(d) / len(ARMS)
    sd = d.groupby("arm").spend.std()
    rows = []
    for name, a, b in [("An email vs no email", MENS, CONTROL), ("Men's email vs women's email", MENS, WOMENS)]:
        base = funnel.order_rate[b]
        gap = detectable_rate(base, n)
        rows.append([name, "orders per 100 customers", n, 100 * base, 100 * gap, 100 * gap / base])
        base, gap = funnel.revenue_per_customer[b], detectable_mean(sd[a], sd[b], n)
        rows.append([name, "dollars per customer", n, base, gap, 100 * gap / base])
    return pd.DataFrame(rows, columns=["comparison", "metric", "customers_per_group", "base_level", "detectable_difference",
                                       "as_percent_of_base"])


def power_curve(d, funnel):
    """The same for planning: detectable gap in orders between two emails or an email and nothing, by customers per group."""
    grid = np.arange(5, 101) * 1000
    return pd.DataFrame({"customers_per_group": grid.astype(int),
                         "email_vs_none_pp": [100 * detectable_rate(funnel.order_rate[CONTROL], n) for n in grid],
                         "mens_vs_womens_pp": [100 * detectable_rate(funnel.order_rate[WOMENS], n) for n in grid]})


def main():
    rng = np.random.default_rng(CFG["inference"]["seed"])
    OUT.mkdir(exist_ok=True)
    d, funnel, traits = load()
    funnel = funnel.loc[ARMS]
    srm = assignment_p(funnel.customers)
    if srm < CFG["inference"]["srm_alpha"]:
        raise ValueError(f"The group sizes do not fit the planned shares (p = {srm:.2g}).")
    by_side = traits.pivot(index=["trait", "has_trait"], columns="arm", values="customers")[ARMS]
    effects, smd, tests = compare(d, rng), balance(d), interactions(traits)
    limits, sizes = order_values(d)
    policies, rule = cross_fit(d)
    adjusted = pd.DataFrame([[f"{a} vs {b}", metric, *adjusted_effect(d, metric, a, b)] for metric in ["conversion", "spend"] for a, b in PAIRS],
                            columns=["comparison", "metric", "effect", "se", "adjusted_effect", "adjusted_se", "se_change_pct"])
    funnel.to_csv(OUT / "funnel.csv", float_format="%.10g")
    smd.to_csv(OUT / "balance.csv", float_format="%.10g")
    for name, table in {"effects": effects, "segments": traits, "interactions": tests, "past_purchases": past_purchases(d), "order_values": limits, "order_size": sizes,
                        "robustness": robustness(d), "power": power_table(d, funnel), "power_curve": power_curve(d, funnel),
                        "adjusted": adjusted, "policies": policies}.items():
        table.to_csv(OUT / f"{name}.csv", index=False, float_format="%.10g")

    mens = effects.iloc[0]
    net, net_low = MARGIN * mens.spend_diff_usd - COST, MARGIN * mens.spend_low - COST
    yearly_margin = MARGIN * d.history.mean()
    result = {
        "customers": len(d), "assignment_check_p": srm,
        "smallest_assignment_p_within_a_trait": min(assignment_p(row) for row in by_side.to_numpy()),
        "largest_covariate_difference_sd": smd.max(), "share_who_visited": d.visit.mean(),
        "recommended": MENS, "extra_spend_per_customer": mens.spend_diff_usd,
        "extra_spend_low": mens.spend_low, "extra_spend_high": mens.spend_high,
        "assumed_gross_margin_rate": MARGIN, "assumed_cost_per_email": COST,
        "net_margin_per_email": net, "net_margin_per_email_low": net_low,
        "break_even_cost_per_email": MARGIN * mens.spend_diff_usd, "break_even_cost_per_email_low": MARGIN * mens.spend_low,
        "break_even_margin_rate": COST / mens.spend_diff_usd, "break_even_margin_rate_low": COST / mens.spend_low,
        "past_year_spend_per_customer": d.history.mean(), "yearly_margin_per_customer": yearly_margin,
        "emails_per_lost_customer_at_break_even": yearly_margin / net,
        "emails_per_lost_customer_at_break_even_low": yearly_margin / net_low,
        "targeting": rule,
    }
    (OUT / "decision.json").write_text(json.dumps(result, default=float, indent=2) + "\n")
    with pd.option_context("display.width", 220, "display.max_columns", 40):
        print(funnel, effects.T, limits, sizes, robustness(d), power_table(d, funnel), adjusted, tests, policies, sep="\n\n")
    print(json.dumps(result, default=float, indent=2))


if __name__ == "__main__":
    main()
