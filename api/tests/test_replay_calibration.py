"""The replay's 'is B better than A?' decision must be calibrated before anyone acts on it."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import replay as RP  # noqa: E402
import replay_calibration as RC  # noqa: E402


def test_t_interval_matches_the_textbook_value():
    mean, lo, hi = RP.t_interval([1, 2, 3, 4, 5])
    assert mean == 3 and lo == pytest.approx(1.0368, abs=1e-3) and hi == pytest.approx(4.9632, abs=1e-3)
    m, lo, hi = RP.t_interval([0.4, 0.6])                    # two points: no honest interval
    assert m == 0.5 and lo != lo and hi != hi


def test_equal_rankers_are_rarely_flagged_and_show_no_bias():
    r = RC.study(150, 25, 1.0, 1.0, seed0=700_000)
    assert r["t"] <= 0.14                                    # nominal 5%; generous bound for 150 draws
    assert abs(r["mean_diff"]) < 0.02                        # no systematic favour for either ranker


def test_a_clearly_better_ranker_is_usually_detected_with_enough_sessions():
    r = RC.study(100, 25, 1.0, 1.5, seed0=800_000)
    assert r["t"] >= 0.65 and r["mean_diff"] > 0.05


def test_more_sessions_means_more_power():
    few = RC.study(100, 10, 1.0, 1.5, seed0=900_000)["t"]
    many = RC.study(100, 60, 1.0, 1.5, seed0=910_000)["t"]
    assert many > few + 0.2


def test_synthetic_logs_are_eligible_for_replay():
    import random
    logs, fits = RC.make_logs(random.Random(1), 5)
    out = RP.evaluate(logs, {"x": RC.fake_ranker(fits, 1.0, "x")}, include_logged=False)
    assert out["stats"]["batches_eligible"] == 15 and out["stats"]["skipped_cold_start"] == 0
