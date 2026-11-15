"""Learned preference model: how much does this user like a candidate name?

Combines two signals, both fitted from the session's liked/rejected names:

* kNN on name embeddings — similarity-weighted vote over *all* labelled names
  (nearest likes pull up, nearest rejections push down).
* Naive-Bayes feature profile — syllables, length, endings, the era a name peaked in,
  whether it is a revival, how common it is now, and predicted origin. Each liked/rejected
  example is compared with the *average name* (the background), so likes alone are enough
  to say what makes this parent's taste distinctive; a few examples can't swing the score.

With no labelled names the affinity is None (callers treat that as "no signal"),
and with few examples it stays close to 0.5 rather than overreacting.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Callable, Optional

import numpy as np

from constraints import count_syllables

_KNN_K = 7
_KNN_TEMP = 0.25          # neighbour weight = exp((sim-1)/temp): distant names count little
_KNN_PRIOR = 0.3          # pseudo-weight of a neutral (0.5) vote
# Bump when the scoring changes, so logged impressions can be compared across versions.
RANKER_VERSION = "nb-knn-spelling-history-v2"

_NB_PRIOR = 4.0           # pseudo-examples pulling each feature toward the average name
# Rejections are deliberately discounted: at full strength they made ranking *worse* on the
# offline benchmark (AUC 0.70 vs 0.79 ignoring them), because a few rejected names share features
# with names the parent would like. Chosen by a sweep on the dev personas; see api/eval/TUNING.md.
# (Rejected names are still hard-excluded from results regardless of these weights.)
_NB_REJECT_PRIOR = 12.0   # pseudo-examples pulling the rejected side toward the average name
_NB_REJECT_WEIGHT = 0.25  # how strongly rejected-name features push a candidate down (0 = ignore)
_KNN_REJECT_WEIGHT = 0.5  # weight of rejected neighbours in the embedding vote (0 = ignore)
_NB_SCALE = 0.35          # tempers the summed log-odds before the sigmoid
_NB_CLIP = 1.0            # max |log-ratio| any single feature may contribute
_NB_SHARE = 0.65          # NB's share of the blended affinity (rest is embedding kNN)

# feature name -> (number of possible values, weight)
_FEATURES: dict[str, tuple[int, float]] = {
    "syllables": (4, 1.0),
    "length": (6, 0.5),
    "first_letter": (26, 0.4),
    "last_letter": (26, 0.6),
    "ending": (120, 0.8),
    "era": (5, 0.6),
    "arc": (6, 1.4),
    "now": (6, 0.6),
    "trend": (5, 0.6),        # rising / stable / falling / unknown / none: learned from likes instead of a fixed score term
    "origin": (11, 0.5),
}

# Pre-1970 history (SSA counts; the main dataset starts in 1970). "Vintage" tastes are mostly about
# names that were common a century ago (Harold, Silas, Otis), which the 1970-2021 usage curve can't see.
_HISTORY_FEATURES: dict[str, tuple[int, float]] = {
    "early": (6, 0.6),            # how common the name was 1900-1939
    "mid": (6, 0.6),              # ...and 1940-1969
}
_FEATURES.update(_HISTORY_FEATURES)

# Spelling-structure features: tastes like "double letters" or "sharp, uncommon letters" are not
# visible through first/last letter, endings or semantic embeddings. Each is a generic property of
# the spelling; the per-letter flags let the model pick up "has a K" style preferences.
_LETTERS = "abcdefghijklmnopqrstuvwxyz"
_RARE_LETTERS = set("jkqxz")      # the five least frequent letters in English
_SPELLING_FEATURES: dict[str, tuple[int, float]] = {
    "double": (2, 0.8),           # contains a doubled letter (Ellie, Emma, Bennett)
    "vowel_ratio": (4, 0.5),      # share of letters that are vowels
    "first_class": (2, 0.3),      # starts with a vowel or a consonant
    "last_class": (2, 0.3),
    "cv_start": (4, 0.4),         # consonant/vowel shape of the first two letters
    "cv_end": (4, 0.4),           # ...and of the last two
    "rare_letters": (3, 0.6),     # how many of j k q x z it contains (0, 1, 2+)
    **{f"has_{c}": (2, 0.15) for c in _LETTERS},
}
_FEATURES.update(_SPELLING_FEATURES)
# Strength chosen on the dev rule personas with a regression check on the usage-based personas
# (api/eval/SPELLING.md, SPELLING_PRIOR.md): strong gains on spelling-pattern tastes, at a small cost
# elsewhere that the larger prior (requiring more consistent likes) roughly halves.
_SPELLING_SCALE = 2.0             # multiplies every spelling feature's weight (0 switches them off)
_SPELLING_PRIOR = 16.0            # like-side prior for spelling features (larger = needs more consistent likes)
_DISABLED_FEATURES: set[str] = set()   # features to skip entirely (used by the evaluation ablations)
_PROFILE_FEATURES = [f for f in _FEATURES if f != "origin"]   # computable without a classifier


def _cv(ch: str) -> str:
    return "V" if ch in "aeiouy" else "C"


def spelling_profile(name: str) -> dict[str, str]:
    low = name.strip().lower()
    vowels = sum(1 for c in low if c in "aeiouy") / max(len(low), 1)
    rare = sum(1 for c in low if c in _RARE_LETTERS)
    return {
        "double": "yes" if any(a == b for a, b in zip(low, low[1:])) else "no",
        "vowel_ratio": "low" if vowels < 0.3 else "mid" if vowels < 0.4 else "high" if vowels < 0.5 else "vhigh",
        "first_class": _cv(low[0]),
        "last_class": _cv(low[-1]),
        "cv_start": "".join(_cv(c) for c in low[:2]),
        "cv_end": "".join(_cv(c) for c in low[-2:]),
        "rare_letters": str(min(rare, 2)),
        **{f"has_{c}": "1" if c in low else "0" for c in _LETTERS},
    }


def usage_arc(stats: Optional[dict]) -> str:
    """Where a name sits in its life-cycle, from the shape of its usage curve (1970–2021).

    revival  in use since the 1970s but now far above its old level (Eleanor, Hazel, Mabel)
    rising   in use since the 1970s and clearly growing (Esther, Ruby)
    steady   roughly flat since the 1970s (Florence, Rose)
    faded    much less used than before (Sally, Bonnie, Brittany)
    novel    not in use in the early 1970s (Saylor, Kiaan): a recent coinage or import
    """
    if not stats or "c20" not in stats:
        return "none"
    if stats["first_year"] > 1972:
        return "novel"
    base = max(stats["c70"], stats["c90"], 1.0)
    ratio = stats["c20"] / base
    return ("revival" if ratio >= 3 else "rising" if ratio >= 1.2 else
            "steady" if ratio >= 0.6 else "faded")


def name_profile(name: str, stats: Optional[dict]) -> dict[str, str]:
    """Categorical description of a name from its spelling and its usage history.

    `stats` is the dataset row or None if unknown. The arc/era/now features are what
    separate "vintage names coming back" (Eleanor, Josephine) from names that were big
    once and never returned (Sally, Bonnie) or brand-new coinages (Saylor).
    """
    n = name.strip()
    peak = (stats or {}).get("peak_year")

    def band(x: Optional[float]) -> str:
        return ("none" if x is None else "n0" if x < 50 else "n1" if x < 300 else "n2" if x < 1200
                else "n3" if x < 4000 else "n4")

    if not peak:
        era = "none"
    else:
        era = ("70s-80s" if peak < 1990 else "90s" if peak < 2000 else
               "2000s" if peak < 2010 else "2010s+")

    return {
        "early": band((stats or {}).get("c_early")),
        "mid": band((stats or {}).get("c_mid")),
        "syllables": str(min(count_syllables(n), 4)),
        "length": str(min(max(len(n), 3), 8)),
        "first_letter": n[0].lower(),
        "last_letter": n[-1].lower(),
        "ending": n[-2:].lower(),
        "era": era,
        "arc": usage_arc(stats),
        "now": band((stats or {}).get("c20")),
        "trend": (stats or {}).get("trend") or "none",
        **spelling_profile(n),
    }


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


class PreferenceModel:
    def __init__(
        self,
        liked: list[str],
        rejected: list[str],
        embed: Callable[[str], list[float]],
        origin: Callable[[str], str],
        stats: Optional[Callable[[str], Optional[dict]]] = None,
    ) -> None:
        self.liked = list(liked)
        self.rejected = list(rejected)
        self._embed_fn = embed
        self._origin = origin
        self._stats = stats or (lambda _n: None)
        self._emb_cache: dict[str, np.ndarray] = {}
        self._background: Optional[dict[str, dict[str, float]]] = None   # feature -> value -> share

        self._liked_embs = [self._emb(n) for n in self.liked]
        self._rej_embs = [self._emb(n) for n in self.rejected]
        self._counts: dict[str, dict[str, Counter]] = {
            label: {f: Counter() for f in _FEATURES}
            for label in ("like", "reject")
        }
        for label, names in (("like", self.liked), ("reject", self.rejected)):
            for n in names:
                for f, v in self._features(n, with_origin=True).items():
                    self._counts[label][f][v] += 1

    @property
    def has_signal(self) -> bool:
        return bool(self.liked or self.rejected)

    def _features(self, name: str, with_origin: bool) -> dict[str, str]:
        feats = name_profile(name, self._stats(name))
        if with_origin:
            feats["origin"] = self._origin(name)
        return feats

    def set_background(self, profiles: list[dict[str, str]]) -> None:
        """Describe the average name (from a sample of profiles) so likes are judged against it."""
        bg: dict[str, dict[str, float]] = {}
        for f in _PROFILE_FEATURES:
            counts = Counter(p[f] for p in profiles)
            total = sum(counts.values()) or 1
            bg[f] = {v: c / total for v, c in counts.items()}
        self._background = bg

    def _emb(self, name: str) -> np.ndarray:
        key = name.lower()
        if key not in self._emb_cache:
            self._emb_cache[key] = np.array(self._embed_fn(name))
        return self._emb_cache[key]

    def _knn(self, name: str) -> tuple[float, list[str]]:
        cand = self._emb(name)
        scored = [(_cosine(cand, e), 1, n) for e, n in zip(self._liked_embs, self.liked)]
        scored += [(_cosine(cand, e), 0, n) for e, n in zip(self._rej_embs, self.rejected)]
        scored.sort(key=lambda t: t[0], reverse=True)
        top = scored[:_KNN_K]
        weights = [math.exp((sim - 1.0) / _KNN_TEMP) * (1.0 if label else _KNN_REJECT_WEIGHT)
                   for sim, label, _ in top]
        vote = sum(w * label for w, (_, label, _) in zip(weights, top)) + 0.5 * _KNN_PRIOR
        score = vote / (sum(weights) + _KNN_PRIOR)
        return score, [n for _, label, n in top if label == 1][:3]

    def _naive_bayes(self, name: str, with_origin: bool = True) -> float:
        """P(like) from feature log-odds of the likes vs the rejects (or vs the average name)."""
        feats = self._features(name, with_origin)
        n_like, n_rej = len(self.liked), len(self.rejected)
        log_odds = 0.0
        for f, v in feats.items():
            if f in _DISABLED_FEATURES:
                continue
            k, weight = _FEATURES[f]
            if f in _SPELLING_FEATURES:
                weight *= _SPELLING_SCALE
            base = (self._background or {}).get(f, {}).get(v)
            if base is None:
                base = 1.0 / k if self._background is None or f == "origin" else 0.2 / k
            prior = _SPELLING_PRIOR if f in _SPELLING_FEATURES else _NB_PRIOR
            p_like = (self._counts["like"][f][v] + prior * base) / (n_like + prior)
            p_rej = (self._counts["reject"][f][v] + _NB_REJECT_PRIOR * base) / (n_rej + _NB_REJECT_PRIOR)
            # Evidence for the likes minus (discounted) evidence from the rejects, each relative
            # to the average name. Clipped so one rare coincidence (a shared 2-letter ending)
            # can't dominate.
            ratio = math.log(p_like / base) - _NB_REJECT_WEIGHT * math.log(p_rej / base)
            log_odds += weight * max(-_NB_CLIP, min(_NB_CLIP, ratio))
        return 1 / (1 + math.exp(-_NB_SCALE * log_odds))

    def quick_score(self, name: str) -> float:
        """Cheap taste score (no embedding, no classifier) for ranking thousands of names."""
        return self._naive_bayes(name, with_origin=False) if self.has_signal else 0.5

    def affinity(self, name: str) -> tuple[Optional[float], list[str]]:
        """Return (affinity 0–1 or None when nothing is labelled, nearest liked names)."""
        if not self.has_signal:
            return None, []
        knn, nearest = self._knn(name)
        score = (1 - _NB_SHARE) * knn + _NB_SHARE * self._naive_bayes(name)
        return round(score, 3), nearest


_ORIGIN_LABELS = {"eastasian": "East Asian"}


def summarize_taste(
    liked: list[str],
    syllables: Callable[[str], int],
    origin: Callable[[str], str],
    peak_year: Callable[[str], Optional[int]],
) -> Optional[str]:
    """One plain-English sentence on what the liked names have in common, or None.

    Only states a trait when most liked names share it, so it never over-claims from noise.
    """
    if len(liked) < 2:
        return None
    n = len(liked)
    parts: list[str] = []

    syl, count = Counter(min(syllables(x), 4) for x in liked).most_common(1)[0]
    if count / n >= 0.6:
        parts.append("one-syllable names" if syl == 1 else "four-or-more-syllable names" if syl == 4
                     else f"{syl}-syllable names")

    org, count = Counter(origin(x) for x in liked).most_common(1)[0]
    if count / n >= 0.5 and org not in ("", "unknown"):
        parts.append(f"{_ORIGIN_LABELS.get(org, org.capitalize())} origins")

    years = sorted(y for y in (peak_year(x) for x in liked) if y)
    if len(years) >= 2:
        decade = years[len(years) // 2] // 10 * 10
        spread = years[-1] - years[0]
        if spread <= 50:
            parts.append(f"names that were most popular around the {decade}s")

    if not parts:
        return None
    return "You tend to like " + ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1] + "."
