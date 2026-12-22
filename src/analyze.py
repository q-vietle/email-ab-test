"""Which e-mail should the retailer send? Analysis of a real randomized test."""
import json
from itertools import combinations
from pathlib import Path

import duckdb
import matplotlib
import numpy as np
import pandas as pd
import yaml
from scipy import stats
from sklearn.ensemble import HistGradientBoostingRegressor

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
CFG = yaml.safe_load((ROOT / "config" / "analysis_config.yaml").read_text())
CONTROL, MENS, WOMENS = ARMS = CFG["experiment"]["arms"]
Z = stats.norm.ppf(0.5 + CFG["inference"]["confidence_level"] / 2)
MARGIN = CFG["decision"]["gross_margin_rate"]
COST = CFG["decision"]["cost_per_email_usd"]


def load(path=ROOT / "data" / "raw" / "hillstrom.csv"):
    """Return the customer table and the funnel. Stops if a consistency rule fails."""
    db = duckdb.connect()
    db.execute("SET threads = 1")  # keeps the row order, which supplies the customer ID
    db.execute(f"SET VARIABLE path = '{Path(path).as_posix()}'")
    db.execute((ROOT / "sql" / "load.sql").read_text())
    problems = db.sql("SELECT rule, count(*) AS n FROM problems GROUP BY rule").df()
    if len(problems):
        raise ValueError(f"Inconsistent rows:\n{problems}")
    customers = db.sql("SELECT * FROM customers ORDER BY customer_id").df()
    return customers, db.sql((ROOT / "sql" / "funnel.sql").read_text()).df().set_index("arm")


def newcombe(x1, n1, x0, n0, z=Z):
    """Difference of two proportions with Newcombe's hybrid score interval."""
    def wilson(x, n):
        p = x / n
        centre = (p + z * z / (2 * n)) / (1 + z * z / n)
        half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        return p, centre - half, centre + half
    p1, l1, u1 = wilson(x1, n1)
    p0, l0, u0 = wilson(x0, n0)
    d = p1 - p0
    return d, d - np.hypot(p1 - l1, u0 - p0), d + np.hypot(u1 - p1, p0 - l0)


def welch(a, b):
    """Difference in means, normal interval and two-sided p-value."""
    d = a.mean() - b.mean()
    se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return d, d - Z * se, d + Z * se, 2 * stats.norm.sf(abs(d / se))


def bootstrap(a, b, draws, rng):
    """Percentile interval for a difference in means; spend is very skewed."""
    def means(x):
        values, counts = np.unique(x, return_counts=True)
        return rng.multinomial(len(x), counts / len(x), size=draws) @ values / len(x)
    return np.quantile(means(a) - means(b), [(1 - 0.95) / 2, 1 - (1 - 0.95) / 2])


def holm(p):
    order = np.argsort(p)
    adjusted = np.maximum.accumulate((len(p) - np.arange(len(p))) * np.asarray(p)[order]).clip(max=1)
    return adjusted[np.argsort(order)]


def compare(d, rng):
    """All three pairs of arms on visit, order and spend."""
    rows = []
    for treated, base in [(MENS, CONTROL), (WOMENS, CONTROL), (MENS, WOMENS)]:
        a, b = d[d.arm == treated], d[d.arm == base]
        row = {"comparison": f"{treated} vs {base}", "n_first": len(a), "n_second": len(b)}
        for metric in ["visit", "conversion"]:
            est, low, high = newcombe(a[metric].sum(), len(a), b[metric].sum(), len(b))
            row |= {f"{metric}_diff_pp": 100 * est, f"{metric}_low": 100 * low, f"{metric}_high": 100 * high}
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


def segments(d):
    """Effect of each e-mail on spend by what the customer bought in the past year."""
    rows = []
    for name, g in d.groupby("past_category"):
        for arm in [MENS, WOMENS]:
            a, b = g[g.arm == arm], g[g.arm == CONTROL]
            est, low, high, p = welch(a.spend, b.spend)
            rows.append([name, arm, len(a), len(b), est, low, high, p])
    out = pd.DataFrame(rows, columns=["past_category", "email", "n_email", "n_control",
                                      "spend_diff_usd", "low", "high", "p"])
    out["p_holm"] = holm(out.p)
    return out


def profit(d):
    """Two-week margin per customer after the cost of an e-mail."""
    return MARGIN * d.spend - COST * (d.arm != CONTROL)


def policy_value(d, choice):
    """Mean profit had `choice` been followed, using only customers whose random arm agrees with it."""
    share = d.arm.map(d.arm.value_counts(normalize=True))
    y = profit(d)
    weight = (d.arm == choice) / share
    value = (weight * y).sum() / weight.sum()
    return value, weight * (y - value)


def targeting(d, rng):
    """Learn who gets which e-mail on one half; score every policy on the other half."""
    learn = rng.random(len(d)) < CFG["targeting"]["train_share"]
    train, test = d[learn], d[~learn]
    best = train.assign(profit=profit(train)).pivot_table(index="past_category", columns="arm", values="profit").idxmax(axis=1)

    def features(x):
        base = x[["recency", "history", "bought_mens", "bought_womens", "new_customer"]].astype(float)
        return base.assign(web=x.channel.ne("Phone"), phone=x.channel.ne("Web"),
                           urban=x.area.eq("Urban"), rural=x.area.eq("Rural")).astype(float)

    predicted = {}
    for arm in ARMS:
        g = train[train.arm == arm]
        model = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.03, max_iter=150, min_samples_leaf=300,
                                              random_state=CFG["inference"]["seed"])
        predicted[arm] = model.fit(features(g), profit(g)).predict(features(test))
    policies = {
        "Send nothing": pd.Series(CONTROL, index=test.index),
        "Men's e-mail to everyone": pd.Series(MENS, index=test.index),
        "Women's e-mail to everyone": pd.Series(WOMENS, index=test.index),
        "Best e-mail per past category": test.past_category.map(best),
        "Boosted-tree targeting": pd.DataFrame(predicted, index=test.index).idxmax(axis=1),
    }
    scored = {name: policy_value(test, choice) for name, choice in policies.items()}
    reference, ref_term = scored["Men's e-mail to everyone"]
    rows = []
    for name, (value, term) in scored.items():
        se = np.sqrt((term - ref_term).var(ddof=1) / len(test))
        gap = value - reference
        rows.append([name, value, gap, gap - Z * se, gap + Z * se, (policies[name] == MENS).mean()])
    table = pd.DataFrame(rows, columns=["policy", "profit_per_customer", "vs_mens_everyone", "low", "high", "share_mens"])
    return table, best, len(test)


def main():
    rng = np.random.default_rng(CFG["inference"]["seed"])
    OUT.mkdir(exist_ok=True)
    d, funnel = load()
    funnel = funnel.loc[ARMS]
    srm = stats.chisquare(funnel.customers, np.full(3, len(d) / 3)).pvalue
    effects, smd, seg = compare(d, rng), balance(d), segments(d)
    policies, best, n_test = targeting(d, rng)
    funnel.to_csv(OUT / "funnel.csv")
    effects.to_csv(OUT / "effects.csv", index=False)
    smd.to_csv(OUT / "balance.csv")
    seg.to_csv(OUT / "segments.csv", index=False)
    policies.to_csv(OUT / "policies.csv", index=False)

    mens = effects.iloc[0]
    net = MARGIN * mens.spend_diff_usd - COST
    result = {
        "customers": len(d), "assignment_check_p": srm, "largest_covariate_difference_sd": smd.max(),
        "recommended": "Mens E-Mail", "extra_spend_per_customer": mens.spend_diff_usd,
        "extra_spend_low": mens.spend_low, "extra_spend_high": mens.spend_high,
        "gross_margin_rate": MARGIN, "cost_per_email": COST,
        "net_margin_per_email": net, "net_margin_per_email_low": MARGIN * mens.spend_low - COST,
        "break_even_cost_per_email": MARGIN * mens.spend_diff_usd,
        "break_even_cost_per_email_low": MARGIN * mens.spend_low,
        "customers_needed_to_detect_mens_vs_womens": int(np.ceil(
            (Z + stats.norm.ppf(0.8)) ** 2 * (d[d.arm != CONTROL].groupby("arm").spend.var().sum())
            / effects.iloc[2].spend_diff_usd ** 2)),
        "targeting_test_customers": n_test, "learned_segment_rule": best.to_dict(),
    }
    (OUT / "decision.json").write_text(json.dumps(result, default=float, indent=2) + "\n")

    fig, ax = plt.subplots(1, 2, figsize=(10, 3), layout="constrained")
    grey, blue, orange = "#9a9a9a", "#257de0", "#f47230"
    ax[0].barh(["No e-mail", "Women's e-mail", "Men's e-mail"], 100 * funnel.order_rate.loc[[CONTROL, WOMENS, MENS]],
               color=[grey, orange, blue], height=.6)
    for i, v in enumerate(100 * funnel.order_rate.loc[[CONTROL, WOMENS, MENS]]):
        ax[0].text(v + .02, i, f"{v:.2f}%", va="center")
    ax[0].set(xticks=[], xlim=(0, 1.45))
    ax[0].set_title("Ordered within two weeks", loc="left", fontweight="bold")
    names = ["Men's minus none", "Women's minus none", "Men's minus women's"]
    y = np.arange(3)[::-1]
    for i, c in enumerate([blue, orange, "#191919"]):
        ax[1].plot([effects.spend_low[i], effects.spend_high[i]], [y[i], y[i]], color=c, lw=2)
        ax[1].plot(effects.spend_diff_usd[i], y[i], "o", color=c, ms=8)
    ax[1].axvline(0, color="#c2c2c2", lw=1)
    ax[1].set(yticks=y, yticklabels=names, xlabel="US dollars per customer (95% CI)", ylim=(-.5, 2.5))
    ax[1].set_title("Difference in spending", loc="left", fontweight="bold")
    for a in ax:
        a.spines[["top", "right", "left"]].set_visible(False)
        a.spines["bottom"].set_color("#c2c2c2")
        a.tick_params(colors="#666666", length=0)
    ax[0].spines["bottom"].set_visible(False)
    fig.savefig(OUT / "result.png", dpi=200)
    plt.close(fig)
    with pd.option_context("display.width", 200, "display.max_columns", 30):
        print(funnel, effects.T, smd.head(3), seg, policies, best, sep="\n\n")
    print(json.dumps(result, default=float, indent=2))


if __name__ == "__main__":
    main()
