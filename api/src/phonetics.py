"""Phonetic clash detection between two names (CMUdict phonemes, string-metric fallback)."""

from __future__ import annotations

_VOWELS = {"AA", "AE", "AH", "AO", "AW", "AY", "EH", "ER", "EY", "IH", "IY", "OW", "OY", "UH", "UW"}


def _phones(name: str) -> list[str] | None:
    import pronouncing

    entries = pronouncing.phones_for_word(name.lower())
    if entries:
        return [p.rstrip("012") for p in entries[0].split()]
    return None


def _phoneme_dist(a: list[str], b: list[str]) -> float:
    m, n = len(a), len(b)
    row = list(range(n + 1))
    for i in range(1, m + 1):
        prev, row[0] = row[0], i
        for j in range(1, n + 1):
            prev, row[j] = row[j], prev if a[i - 1] == b[j - 1] else 1 + min(prev, row[j], row[j - 1])
    return row[n] / max(m, n, 1)


def _rhyme_tail(phones: list[str]) -> tuple:
    for i in range(len(phones) - 1, -1, -1):
        if phones[i] in _VOWELS:
            return tuple(phones[i:])
    return ()


def _suffix_overlap(a: list[str], b: list[str]) -> bool:
    """True if the shorter sequence is a phonemic suffix of the longer (≥3 phonemes)."""
    short, long = (a, b) if len(a) <= len(b) else (b, a)
    return len(short) >= 3 and list(long[-len(short):]) == list(short)


def check_clash(name_a: str, name_b: str) -> dict:
    """Assess whether two names sound too alike when spoken aloud."""
    import jellyfish

    phones_a = _phones(name_a)
    phones_b = _phones(name_b)
    jw = round(jellyfish.jaro_winkler_similarity(name_a.lower(), name_b.lower()), 3)

    if phones_a and phones_b:
        dist = round(_phoneme_dist(phones_a, phones_b), 3)
        tail_a, tail_b = _rhyme_tail(phones_a), _rhyme_tail(phones_b)
        rhymes = len(tail_a) >= 2 and tail_a == tail_b
        suffix = _suffix_overlap(phones_a, phones_b)
        clashes = dist < 0.45 or rhymes or suffix

        if dist < 0.45:
            reason = (
                f"Phonemically very similar (distance={dist:.2f}) — "
                f"/{' '.join(phones_a)}/ vs /{' '.join(phones_b)}/"
            )
        elif suffix:
            reason = "One name is phonemically contained in the other — easily confused when called together"
        elif rhymes:
            reason = f"Names rhyme (…{' '.join(tail_a)}) — easily confused when called together"
        else:
            reason = f"No significant clash (phoneme distance={dist:.2f}, Jaro-Winkler={jw:.2f})"

        return {
            "name_a": name_a,
            "name_b": name_b,
            "phonemes_a": phones_a,
            "phonemes_b": phones_b,
            "phoneme_distance": dist,
            "rhymes": rhymes,
            "suffix_overlap": suffix,
            "jaro_winkler": jw,
            "clashes": clashes,
            "reason": reason,
        }

    # Fallback for names not in CMUdict (foreign-origin names)
    meta_a = jellyfish.metaphone(name_a)
    meta_b = jellyfish.metaphone(name_b)
    soundex_a = jellyfish.soundex(name_a)
    soundex_b = jellyfish.soundex(name_b)
    clashes = (meta_a == meta_b) or (soundex_a == soundex_b) or (jw > 0.85)

    if meta_a == meta_b:
        reason = f"Same Metaphone code ({meta_a}) — names sound identical (string fallback)"
    elif soundex_a == soundex_b:
        reason = f"Same Soundex code ({soundex_a}) — phonetically equivalent (string fallback)"
    elif jw > 0.85:
        reason = f"High string similarity ({jw:.2f}) — easily confused (string fallback)"
    else:
        reason = f"No significant clash (Jaro-Winkler={jw:.2f}, string fallback — not in CMUdict)"

    return {
        "name_a": name_a,
        "name_b": name_b,
        "phonemes_a": None,
        "phonemes_b": None,
        "phoneme_distance": None,
        "rhymes": None,
        "jaro_winkler": jw,
        "clashes": clashes,
        "reason": reason,
    }
