"""The promotion rule must not act on noise, and must act on real gains."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import promote as PR  # noqa: E402


def sample(rng, n, mean, sd=0.1):
    return [rng.gauss(mean, sd) for _ in range(n)]


def test_too_few_sessions_never_decides():
    assert PR.decide([0.5] * 10)["decision"] == "INSUFFICIENT"


def test_clear_gain_promotes_and_clear_loss_rejects():
    rng = random.Random(0)
    assert PR.decide(sample(rng, 40, 0.08))["decision"] == "PROMOTE"
    assert PR.decide(sample(rng, 40, -0.08))["decision"] == "REJECT"


def test_a_gain_smaller_than_the_minimum_is_kept_out():
    rng = random.Random(1)
    assert PR.decide(sample(rng, 40, 0.02), min_gain=0.03)["decision"] == "KEEP"


def test_offpolicy_disagreement_blocks_promotion():
    rng = random.Random(2)
    r = PR.decide(sample(rng, 40, 0.08), offpolicy_diffs=sample(rng, 40, -0.2))
    assert r["decision"] == "KEEP" and "off-policy" in r["reason"]


def test_equal_rankers_are_rarely_promoted():
    promoted = sum(PR.decide(sample(random.Random(s), 30, 0.0))["decision"] == "PROMOTE" for s in range(400))
    assert promoted / 400 < 0.09          # nominal 2.5% one-sided; t-interval is slightly liberal
