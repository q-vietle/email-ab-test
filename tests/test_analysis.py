import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import analyze as a  # noqa: E402
import experiment as e  # noqa: E402
import targeting as t  # noqa: E402

HEADER = "recency,history_segment,history,mens,womens,zip_code,newbie,channel,segment,visit,conversion,spend\n"
needs_file = pytest.mark.skipif(not (ROOT / "data/raw/hillstrom.csv").exists(), reason="run src/fetch_hillstrom.py first")


def customers(n, seed=1):
    """Random customers whose spending depends strongly on last year's spending and rises by 2 with the men's email."""
    rng = np.random.default_rng(seed)
    history = rng.gamma(2, 100, n)
    arm = rng.choice(e.ARMS, n)
    return pd.DataFrame({"arm": arm, "history": history, "recency": rng.integers(1, 13, n), "bought_mens": rng.random(n) < .5,
                         "bought_womens": rng.random(n) < .5, "new_customer": rng.random(n) < .5,
                         "area": rng.choice(["Urban", "Rural", "Suburban"], n), "channel": rng.choice(["Web", "Phone"], n),
                         "spend": .2 * history + 2 * (arm == e.MENS) + rng.normal(0, 5, n)})


def test_newcombe_matches_published_example():
    # Newcombe (1998), 56/70 versus 48/80: 0.0524 to 0.3339
    est, low, high = e.newcombe(56, 70, 48, 80)
    assert est == pytest.approx(0.2) and low == pytest.approx(0.0524, abs=5e-5) and high == pytest.approx(0.3339, abs=5e-5)


def test_holm_adjustment():
    assert e.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def test_inconsistent_rows_stop_the_run(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text(HEADER + "1,1) $0 - $100,30,1,0,Urban,0,Web,No E-Mail,0,1,20\n")
    with pytest.raises(ValueError, match="order without a visit"):
        e.load(path)


def test_detectable_rate_has_the_stated_power():
    n, p0 = 21333, 0.0057
    gap = e.detectable_rate(p0, n, power=0.8)
    p1 = p0 + gap
    se = np.sqrt((p0 * (1 - p0) + p1 * (1 - p1)) / n)
    assert stats.norm.sf(e.Z - gap / se) == pytest.approx(0.8, abs=1e-6)


def test_detectable_mean_shrinks_with_the_root_of_the_group_size():
    assert e.detectable_mean(10, 10, 400) == pytest.approx(2 * e.detectable_mean(10, 10, 1600))


def test_regression_adjustment_keeps_the_effect_and_gains_precision_when_the_past_predicts_spending():
    d = customers(6000)
    effect, se, adjusted, adjusted_se, change = a.adjusted_effect(d, "spend", e.MENS, e.CONTROL)
    assert effect == pytest.approx(d.spend[d.arm == e.MENS].mean() - d.spend[d.arm == e.CONTROL].mean())
    assert abs(adjusted - 2) < 4 * adjusted_se and adjusted_se < se / 3 and change < -60


def test_policy_value_recovers_the_arm_mean():
    d = pd.DataFrame({"arm": np.repeat(e.ARMS, 4), "spend": [0, 0, 10, 2] * 3})
    value, _ = t.policy_value(d, pd.Series(e.MENS, index=d.index))
    assert value == pytest.approx(e.MARGIN * 3 - e.COST)


def test_cross_fitting_finds_a_rule_that_pays_when_there_is_one():
    d = customers(6000)
    d["past_category"] = np.where(d.bought_mens, "mens only", "womens only")
    d["spend"] = 20 * ((d.arm == e.MENS) & d.bought_mens) + 20 * ((d.arm == e.WOMENS) & ~d.bought_mens)
    table, rule = t.cross_fit(d, folds=3, repeats=2)
    best = table.set_index("policy").loc["Best email per past category"]
    assert best.low > 0 and best.vs_mens_everyone == pytest.approx(e.MARGIN * 10, rel=.1)
    matched = table.set_index("policy").loc["Email matched to past purchases"]
    assert matched.low > 0 and matched.share_getting_mens == pytest.approx(d.bought_mens.mean())
    assert rule == {"rules_learned": 6, "simple_rule_picks_mens_for_everyone": 0}


@needs_file
def test_sql_traits_match_a_direct_count():
    d, _, traits = e.load()
    per_trait = traits.pivot_table(index="trait", columns="arm", values="customers", aggfunc="sum")
    assert len(per_trait) == 11 and (per_trait == d.arm.value_counts()[per_trait.columns]).all(axis=None)
    side = traits.set_index(["trait", "has_trait", "arm"]).loc[("new customer", True)]
    direct = d[d.new_customer].groupby("arm").conversion.agg(["size", "sum", "mean"])
    assert (side.customers == direct["size"]).all() and (side.ordered == direct["sum"]).all()
    assert side.lift[e.WOMENS] == pytest.approx(direct["mean"][e.WOMENS] - direct["mean"][e.CONTROL])


@needs_file
def test_past_purchase_categories_add_up_to_the_whole_test():
    d, funnel, _ = e.load()
    t = a.past_purchases(d)
    against_none = t[t.comparison == f"{e.MENS} vs {e.CONTROL}"]
    assert against_none.n_first.sum() == funnel.customers[e.MENS] and against_none.n_second.sum() == funnel.customers[e.CONTROL]
    row = t[(t.past_category == "womens only") & (t.comparison == f"{e.WOMENS} vs {e.CONTROL}")].iloc[0]
    g = d[d.bought_womens & ~d.bought_mens].groupby("arm").conversion.mean()
    assert row.conversion_diff_pp == pytest.approx(100 * (g[e.WOMENS] - g[e.CONTROL]))


@needs_file
def test_real_file_and_saved_results_agree():
    d, funnel, _ = e.load()
    assert len(d) == 64000 and funnel.customers.sum() == 64000
    raw = pd.read_csv(ROOT / "data/raw/hillstrom.csv").groupby("segment")[["visit", "conversion", "spend"]].sum()
    assert np.allclose(funnel.loc[raw.index, ["visited", "ordered", "revenue"]], raw)
    saved = pd.read_csv(ROOT / "outputs/funnel.csv", index_col="arm")
    assert np.allclose(saved.loc[funnel.index].astype(float), funnel.astype(float))
