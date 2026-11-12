"""Optional, logged exploration so a different ranker can later be judged on real reactions.

Without exploration the app always shows its own top five, so the only thing logged data can say
is how the *shown* ranker did. With a small epsilon, each of the five slots is occasionally given
to a lower-ranked candidate instead, and the probability of that choice is logged. Because the
substitute is drawn at random, comparing exploit slots with explore slots is a randomized
experiment on whether the ranker's order matters (see eval/replay.py).

Safety: substitutes come only from `candidates`, which are already constraint-valid, so exploration
can never show a name that breaks a hard constraint. Off by default (EXPLORE_EPSILON=0).
"""

from __future__ import annotations

import os
import random
from typing import Any

MAX_EPSILON = 0.3          # cap: exploration is a measurement tool, not a product feature


def configured_epsilon() -> float:
    try:
        return min(max(float(os.getenv("EXPLORE_EPSILON", "0")), 0.0), MAX_EPSILON)
    except ValueError:
        return 0.0


def select_with_exploration(
    candidates: list[dict[str, Any]], n: int, epsilon: float, rng: random.Random | None = None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Choose `n` of the ranked `candidates` (best first). Returns (picked, slots).

    Each slot independently, with probability epsilon, is filled by a uniformly random candidate
    ranked below the top n instead of its own. `slots[i]` describes `picked[i]`:
      name, explored, propensity (probability this slot ended up with this item; for explored slots
      epsilon / number of eligible candidates, an approximation because substitutes are drawn
      without replacement), ranker_rank (0-based rank the ranker gave it), displaced (the name it
      replaced, for explored slots).
    """
    rng = rng or random.Random()
    top, rest = candidates[:n], candidates[n:]
    eps = min(max(epsilon, 0.0), MAX_EPSILON) if rest else 0.0
    available = list(range(len(rest)))
    picked: list[dict[str, Any]] = []
    slots: list[dict[str, Any]] = []
    for i, item in enumerate(top):
        if eps and available and rng.random() < eps:
            j = rng.choice(available)
            eligible = len(available)
            available.remove(j)
            picked.append(rest[j])
            slots.append({"name": rest[j]["name"], "explored": True, "propensity": eps / eligible,
                          "ranker_rank": n + j, "displaced": item["name"]})
        else:
            picked.append(item)
            slots.append({"name": item["name"], "explored": False, "propensity": 1.0 - eps,
                          "ranker_rank": i, "displaced": None})
    return picked, slots
