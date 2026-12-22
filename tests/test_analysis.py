import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import analyze as a  # noqa: E402

HEADER = "recency,history_segment,history,mens,womens,zip_code,newbie,channel,segment,visit,conversion,spend\n"


def test_newcombe_matches_published_example():
    # Newcombe (1998), 56/70 versus 48/80: 0.0524 to 0.3339
    est, low, high = a.newcombe(56, 70, 48, 80)
    assert est == pytest.approx(0.2) and low == pytest.approx(0.0524, abs=5e-5) and high == pytest.approx(0.3339, abs=5e-5)


def test_holm_adjustment():
    assert a.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def test_inconsistent_rows_stop_the_run(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text(HEADER + "1,1) $0 - $100,30,1,0,Urban,0,Web,No E-Mail,0,1,20\n")
    with pytest.raises(ValueError, match="order without a visit"):
        a.load(path)


def test_policy_value_recovers_the_arm_mean():
    d = pd.DataFrame({"arm": np.repeat(a.ARMS, 4), "spend": [0, 0, 10, 2] * 3})
    value, _ = a.policy_value(d, pd.Series(a.MENS, index=d.index))
    assert value == pytest.approx(a.MARGIN * 3 - a.COST)


@pytest.mark.skipif(not (ROOT / "data/raw/hillstrom.csv").exists(), reason="run src/fetch_hillstrom.py first")
def test_real_file_and_saved_results_agree():
    d, funnel = a.load()
    assert len(d) == 64000 and funnel.customers.sum() == 64000
    raw = pd.read_csv(ROOT / "data/raw/hillstrom.csv").groupby("segment")[["visit", "conversion", "spend"]].sum()
    assert np.allclose(funnel.loc[raw.index, ["visited", "ordered", "revenue"]], raw)
    saved = pd.read_csv(ROOT / "outputs/funnel.csv", index_col="arm")
    assert np.allclose(saved.loc[funnel.index].astype(float), funnel.astype(float))
