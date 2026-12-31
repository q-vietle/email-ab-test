"""Draw the README figures from the tables in outputs/. Run after src/analyze.py."""
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from experiment import CONTROL, MENS, OUT, WOMENS, Z, load  # noqa: E402

BLUE, ORANGE, GREY, INK, LIGHT = "#257de0", "#f47230", "#9a9a9a", "#191919", "#c2c2c2"
NAMES = {MENS: "Men's email", WOMENS: "Women's email", CONTROL: "No email"}
COLOURS = {MENS: BLUE, WOMENS: ORANGE, CONTROL: GREY}
plt.rcParams.update({"font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left"})


def clean(ax, left=False):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines["left"].set_visible(left)
    ax.spines[["bottom", "left"]].set_color(LIGHT)
    ax.tick_params(colors="#666666", length=3 if left else 0)


def intervals(ax, labels, estimate, low, high, colours):
    y = np.arange(len(labels))[::-1]
    for i, colour in enumerate(colours):
        ax.plot([low[i], high[i]], [y[i], y[i]], color=colour, lw=2)
        ax.plot(estimate[i], y[i], "o", color=colour, ms=7)
    ax.set(yticks=y, yticklabels=labels, ylim=(-.5, len(labels) - .5))
    clean(ax)


def save(fig, name):
    fig.savefig(OUT / name, dpi=200)
    plt.close(fig)


def result(effects, funnel):
    fig, ax = plt.subplots(1, 2, figsize=(10, 3), layout="constrained")
    arms = [CONTROL, WOMENS, MENS]
    rate = 100 * funnel.order_rate.loc[arms]
    ax[0].barh([NAMES[a] for a in arms], rate, color=[COLOURS[a] for a in arms], height=.6)
    for i, v in enumerate(rate):
        ax[0].text(v + .02, i, f"{v:.2f}%", va="center", color=INK)
    ax[0].set(xticks=[], xlim=(0, 1.45), title="Ordered within two weeks")
    clean(ax[0])
    ax[0].spines["bottom"].set_visible(False)
    intervals(ax[1], ["Men's vs no email", "Women's vs no email", "Men's vs women's"], effects.spend_diff_usd, effects.spend_low,
              effects.spend_high, [BLUE, ORANGE, INK])
    ax[1].axvline(0, color=LIGHT, lw=1)
    ax[1].set(xlabel="US dollars per customer (95% CI)", title="Difference in spending")
    save(fig, "result.png")


def spend(customers, limits):
    n = limits.set_index("measure").value
    orders = customers.spend[customers.spend > 0]
    fig, ax = plt.subplots(figsize=(7, 3), layout="constrained")
    ax.hist(orders, bins=np.arange(20, 511, 10), color=BLUE, edgecolor="white", lw=.6)
    ax.text(75, 105, f"{n['orders at the lowest value']:.0f} orders at\nexactly ${n['lowest order']:.2f}", color=INK)
    ax.annotate(f"{n['orders at the highest value']:.0f} at exactly ${n['highest order']:.0f}", (494, 13), (395, 45), color=INK,
                arrowprops={"arrowstyle": "-", "color": GREY})
    ax.set(xlabel="Order value, US dollars", ylabel="Customers", title=f"What the {n['buyers']:.0f} buyers spent")
    clean(ax, left=True)
    save(fig, "spend.png")


def buyers_or_baskets(funnel, sizes):
    fig, ax = plt.subplots(1, 2, figsize=(9, 2.7), layout="constrained")
    arms = [MENS, WOMENS, CONTROL]
    labels, colours = [NAMES[a] for a in arms], [COLOURS[a] for a in arms]
    rate, n = funnel.order_rate.loc[arms], funnel.customers.loc[arms]
    half = Z * np.sqrt(rate * (1 - rate) / n)
    intervals(ax[0], labels, 100 * rate.to_numpy(), 100 * (rate - half).to_numpy(), 100 * (rate + half).to_numpy(), colours)
    ax[0].set(xlim=(0, 1.5), xlabel="% of customers (95% CI)", title="Share who ordered")
    s = sizes.set_index("arm").loc[arms]
    intervals(ax[1], labels, s.average_order.to_numpy(), s.low.to_numpy(), s.high.to_numpy(), colours)
    ax[1].set(xlim=(0, 150), xlabel="US dollars (95% CI)", title="Average order among buyers")
    save(fig, "buyers_or_baskets.png")


def past_purchases(table):
    names = {"mens only": "Men's items only", "womens only": "Women's items only", "both": "Both"}
    fig, ax = plt.subplots(figsize=(8, 3), layout="constrained")
    for email, shift in ((MENS, .14), (WOMENS, -.14)):
        t = table[table.comparison == f"{email} vs {CONTROL}"].set_index("past_category").loc[list(names)]
        y = np.arange(len(names))[::-1] + shift
        ax.hlines(y, t.conversion_low, t.conversion_high, color=COLOURS[email], lw=2)
        ax.plot(t.conversion_diff_pp, y, "o", color=COLOURS[email], ms=7, label=NAMES[email])
    ax.axvline(0, color=LIGHT, lw=1)
    ax.set(yticks=np.arange(len(names))[::-1], yticklabels=names.values(), ylim=(-.5, len(names) - .5),
           xlabel="Extra orders per 100 customers, compared with no email (95% CI)", title="Effect by what customers bought in the past year")
    ax.legend(frameon=False, loc="upper right")
    clean(ax)
    save(fig, "past_purchases.png")


def power(curve, table):
    fig, ax = plt.subplots(figsize=(7, 3), layout="constrained")
    n = table.customers_per_group.iloc[0]
    ax.axvline(n / 1000, color=LIGHT, lw=1, ls="--")
    ax.text(n / 1000 + 1, .56, "this test", color="#666666")
    for column, label, colour in [("email_vs_none_pp", "an email vs no email", BLUE), ("mens_vs_womens_pp", "men's vs women's email", ORANGE)]:
        ax.plot(curve.customers_per_group / 1000, curve[column], color=colour, lw=2, label=label)
    here = table[table.metric.str.startswith("orders")].detectable_difference
    ax.plot([n / 1000] * 2, here, "o", color=INK, ms=5)
    ax.set(xlabel="Customers per group (thousands)", ylabel="Extra orders per 100", ylim=(0, .62), xlim=(0, 100),
           title="Smallest gap a test can detect with 80% power")
    ax.legend(frameon=False, loc="upper right")
    clean(ax, left=True)
    save(fig, "power.png")


def main():
    read = lambda name: pd.read_csv(OUT / f"{name}.csv")  # noqa: E731
    customers, _, _ = load()
    funnel = read("funnel").set_index("arm")
    result(read("effects"), funnel)
    spend(customers, read("order_values"))
    buyers_or_baskets(funnel, read("order_size"))
    past_purchases(read("past_purchases"))
    power(read("power_curve"), read("power"))


if __name__ == "__main__":
    main()
