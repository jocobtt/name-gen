import re

_TREND_SCORES = {"rising": 1.0, "stable": 0.7, "unknown": 0.5, "falling": 0.2}
_LENGTH_SYLLABLES = {"short": (1, 2), "medium": (2, 3), "long": (3, 99)}


def _count_syllables(name: str) -> int:
    return max(1, len(re.findall(r"[aeiouAEIOU]+", name)))


def _length_score(name: str, preferred_length: str | None) -> float:
    if not preferred_length:
        return 0.5
    lo, hi = _LENGTH_SYLLABLES.get(preferred_length, (0, 99))
    return 1.0 if lo <= _count_syllables(name) <= hi else 0.0


def score_name(
    name: str,
    trend: str,
    preferred_length: str | None = None,
    preferred_letter: str | None = None,
    styles: list[str] | None = None,
    preference_affinity: float | None = None,
) -> dict:
    """Score a candidate baby name on objective features.

    When preference_affinity is provided (kNN vote 0–1 from liked/rejected name
    embeddings), weights shift to incorporate it: trend 30%, length 22%, letter 16%,
    style 12%, affinity 20%. Without it: trend 40%, length 25%, letter 20%, style 15%.
    """
    trend_s = _TREND_SCORES.get(trend, 0.5)
    length_s = _length_score(name, preferred_length)
    letter_s = 1.0 if (preferred_letter and name[0].upper() == preferred_letter.upper()) else 0.5
    style_s = 0.3 if ("short_and_punchy" in (styles or []) and len(name) > 6) else 0.8

    if preference_affinity is not None:
        total = round(
            trend_s * 0.30
            + length_s * 0.22
            + letter_s * 0.16
            + style_s * 0.12
            + preference_affinity * 0.20,
            3,
        )
        scores = {
            "trend": trend_s, "length": length_s,
            "letter": letter_s, "style": style_s,
            "affinity": round(preference_affinity, 3),
        }
    else:
        total = round(trend_s * 0.40 + length_s * 0.25 + letter_s * 0.20 + style_s * 0.15, 3)
        scores = {"trend": trend_s, "length": length_s, "letter": letter_s, "style": style_s}

    return {"name": name, "scores": scores, "total": total}
