import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import ranker_fidelity as RF  # noqa: E402

DEPLOYED = [("A", 0.9), ("B", 0.8), ("C", 0.7), ("D", 0.6), ("E", 0.5)]


def test_identical_order_agrees_fully():
    overlap, rho = RF.agreement(DEPLOYED, {a: s for a, s in DEPLOYED}, 2)
    assert overlap == 2 and abs(rho - 1.0) < 1e-9


def test_reversed_order_shares_nothing_in_the_top_and_anticorrelates():
    overlap, rho = RF.agreement(DEPLOYED, {a: -s for a, s in DEPLOYED}, 2)
    assert overlap == 0 and abs(rho + 1.0) < 1e-9


def test_constant_scores_give_no_correlation_and_fall_back_to_deployed_order():
    overlap, rho = RF.agreement(DEPLOYED, {a: 0.0 for a, _ in DEPLOYED}, 2)
    assert overlap == 2 and math.isnan(rho)             # ties are broken by the deployed order, not arbitrarily


def test_summary_separates_warm_and_cold_batches():
    rows = [{"warm": True, "overlap": 3, "n": 5, "rho": 0.5}, {"warm": True, "overlap": 4, "n": 5, "rho": float("nan")},
            {"warm": False, "overlap": 5, "n": 5, "rho": 1.0}]
    s = RF.summarize(rows)
    assert s["with taste signal"]["top_n_overlap"] == 0.7 and s["with taste signal"]["spearman"] == 0.5
    assert s["cold start (not comparable)"]["batches"] == 1 and "n/a" in RF.render(s)
