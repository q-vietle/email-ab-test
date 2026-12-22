"""Settings, data and statistical functions shared by the other scripts."""
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import yaml
from scipy import optimize, stats

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
CFG = yaml.safe_load((ROOT / "config" / "analysis_config.yaml").read_text())
CONTROL, MENS, WOMENS = ARMS = CFG["experiment"]["arms"]
PAIRS = [(MENS, CONTROL), (WOMENS, CONTROL), (MENS, WOMENS)]
LEVEL = CFG["inference"]["confidence_level"]
Z = stats.norm.ppf(0.5 + LEVEL / 2)
MARGIN = CFG["decision"]["gross_margin_rate"]
COST = CFG["decision"]["cost_per_email_usd"]


def load(path=ROOT / "data" / "raw" / "hillstrom.csv"):
    """Return the customer table, the funnel and the table of traits. Stops if a consistency rule fails."""
    db = duckdb.connect()
    db.execute("SET threads = 1")  # keeps the row order, which supplies the customer ID
    db.execute(f"SET VARIABLE path = '{Path(path).as_posix()}'")
    db.execute((ROOT / "sql" / "load.sql").read_text())
    problems = db.sql("SELECT rule, count(*) AS n FROM problems GROUP BY rule").df()
    if len(problems):
        raise ValueError(f"Inconsistent rows:\n{problems}")
    customers = db.sql("SELECT * FROM customers ORDER BY customer_id").df()
    funnel = db.sql((ROOT / "sql" / "funnel.sql").read_text()).df().set_index("arm")
    return customers, funnel, db.sql((ROOT / "sql" / "segments.sql").read_text()).df()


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
    return np.quantile(means(a) - means(b), [(1 - LEVEL) / 2, (1 + LEVEL) / 2])


def holm(p):
    order = np.argsort(p)
    adjusted = np.maximum.accumulate((len(p) - np.arange(len(p))) * np.asarray(p)[order]).clip(max=1)
    return adjusted[np.argsort(order)]


def assignment_p(customers):
    """Chi-square test of the group sizes against the planned shares."""
    share = np.array(CFG["experiment"]["expected_shares"], float)
    return stats.chisquare(customers, share / share.sum() * np.sum(customers)).pvalue


def detectable_mean(sd1, sd0, n, power=CFG["inference"]["power"]):
    """Smallest true difference in means that a test with n customers per group finds with the given power."""
    return (Z + stats.norm.ppf(power)) * np.sqrt((sd1 ** 2 + sd0 ** 2) / n)


def detectable_rate(p0, n, power=CFG["inference"]["power"]):
    """The same for a rate that starts at p0."""
    def shortfall(d):
        p1 = p0 + d
        return (Z + stats.norm.ppf(power)) * np.sqrt((p0 * (1 - p0) + p1 * (1 - p1)) / n) - d
    return optimize.brentq(shortfall, 1e-9, 1 - p0 - 1e-9)


def profit(d):
    """Two-week margin per customer after the cost of an email."""
    return MARGIN * d.spend - COST * (d.arm != CONTROL)
