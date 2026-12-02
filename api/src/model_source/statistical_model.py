import math

from constraints import count_syllables as _count_syllables

_TREND_SCORES = {"rising": 1.0, "stable": 0.7, "unknown": 0.5, "falling": 0.2}
_LENGTH_SYLLABLES = {"short": (1, 2), "medium": (2, 3), "long": (3, 99)}


def _length_score(name: str, preferred_length: str | None) -> float:
    if not preferred_length:
        return 0.5
    lo, hi = _LENGTH_SYLLABLES.get(preferred_length, (0, 99))
    return 1.0 if lo <= _count_syllables(name) <= hi else 0.0


def _style_score(name: str, styles: list[str], stats: dict | None) -> float:
    """Average fit to the chosen styles, from the name's own usage history.

    classic/traditional: in use since the 1970s and still used; modern: recent coinages / recent peak;
    unique: rarely used; short_and_punchy: compact. Other styles (elegant, nature,
    international) have no objective signal here and are left to the LLM's wording.
    """
    parts: list[float] = []
    for st in styles:
        if st == "short_and_punchy":
            parts.append(1.0 if len(name) <= 6 else 0.3)
        elif not stats:
            continue
        elif st in ("classic", "traditional"):
            # Established names: already well used in the 1970s and still in use today
            rooted = min(1.0, math.log10(stats.get("c70", 0) + 1) / 2.7)   # ~500/yr in the 70s = 1.0
            legacy = 1.0 if stats.get("first_year", 9999) <= 1972 else 0.0
            longevity = min(1.0, stats.get("n_years", 0) / 50)
            faded = stats.get("c20", 0) < 0.4 * max(stats.get("c70", 0), 1.0)
            parts.append(0.4 * rooted + 0.25 * legacy + 0.2 * longevity + 0.15 * (0.3 if faded else 1.0))
        elif st == "modern" and stats.get("peak_year"):
            novel = 1.0 if stats.get("first_year", 0) > 1972 else 0.0
            recent = max(0.0, min(1.0, (stats["peak_year"] - 1990) / 30))
            parts.append(0.6 * recent + 0.4 * novel)
        elif st == "unique":
            parts.append(max(0.0, min(1.0, 1 - math.log10(max(stats.get("total_count", 1), 1)) / 6.5)))
    return sum(parts) / len(parts) if parts else 0.5


def score_name(
    name: str,
    trend: str,
    preferred_length: str | None = None,
    preferred_letter: str | None = None,
    styles: list[str] | None = None,
    preference_affinity: float | None = None,
    stats: dict | None = None,
) -> dict:
    """Score a candidate baby name on objective features (0–1, higher is better).

    Length/letter are hard-filtered upstream (constraints.py), so style and learned
    preference do the real ranking. With preference_affinity (PreferenceModel, 0–1):
    length 5%, letter 5%, style 25%, affinity 65%. Without it (no likes yet):
    trend 25%, length 15%, letter 15%, style 45%.

    Once there are likes the trend term is 0: a fixed bonus for rising names cost about 0.05 AUC on tastes that
    do not care about trend (eval/DEPLOYED_SCORE.md), and the taste model now learns a trend preference from the
    likes instead (the "trend" feature in preferences.py). `scores["trend"]` is still reported for display.
    """
    trend_s = _TREND_SCORES.get(trend, 0.5)
    length_s = _length_score(name, preferred_length)
    letter_s = 1.0 if (preferred_letter and name[0].upper() == preferred_letter.upper()) else 0.5
    style_s = round(_style_score(name, styles or [], stats), 3)

    if preference_affinity is not None:
        total = round(
            length_s * 0.05 + letter_s * 0.05
            + style_s * 0.25 + preference_affinity * 0.65,
            3,
        )
        scores = {
            "trend": trend_s, "length": length_s,
            "letter": letter_s, "style": style_s,
            "affinity": round(preference_affinity, 3),
        }
    else:
        total = round(trend_s * 0.25 + length_s * 0.15 + letter_s * 0.15 + style_s * 0.45, 3)
        scores = {"trend": trend_s, "length": length_s, "letter": letter_s, "style": style_s}

    return {"name": name, "scores": scores, "total": total}
