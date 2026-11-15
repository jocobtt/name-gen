"""The evaluation's re-implementation of the deployed score must match the app's own formula."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import deployed_score_eval as DS  # noqa: E402
from model_source.statistical_model import score_name  # noqa: E402


@pytest.mark.parametrize("trend", ["rising", "stable", "unknown", "falling"])
@pytest.mark.parametrize("affinity", [0.0, 0.37, 1.0])
def test_matches_score_name_at_the_shipped_weights_without_the_bonus(trend, affinity):
    real = score_name("Anna", trend, None, None, [], affinity, stats=None)["total"]
    assert DS.deployed_score(affinity, trend, 5000, 0.0, bonus=False) == pytest.approx(real, abs=1e-3)      # trend term is 0 with likes


def test_trend_zero_without_bonus_ranks_exactly_like_affinity_and_the_bonus_only_adds():
    names = [(0.2, "falling", 10), (0.9, "rising", 50000), (0.5, "stable", 3000)]
    plain = [DS.deployed_score(a, t, c, 0.0, False) for a, t, c in names]
    assert sorted(range(3), key=lambda i: plain[i]) == sorted(range(3), key=lambda i: names[i][0])
    assert all(DS.deployed_score(a, t, c, 0.0, True) >= p for (a, t, c), p in zip(names, plain))
    assert DS.deployed_score(1.0, "rising", 10**9, 0.10, True) <= 1.0


def test_the_before_variant_is_the_old_ten_percent_formula():
    # The old with-likes formula: trend 0.10, length/letter 0.05 each (0.5 constants), style 0.25 (0.5), affinity 0.55.
    old = 1.0 * 0.10 + 0.05 * 0.5 + 0.05 * 0.5 + 0.25 * 0.5 + 0.4 * 0.55
    assert DS.deployed_score(0.4, "rising", 5000, 0.10, bonus=False) == pytest.approx(old)
