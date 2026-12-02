"""Hard constraints for name suggestions.

Scores rank names; constraints decide whether a name may be shown at all.
Every pipeline (fast, ReAct, pool, quick) passes candidates through
`Constraints.violations` so a suggestion can never break a stated parameter.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z'\-]*[A-Za-z]$")
_LENGTH_SYLLABLES = {"short": (1, 2), "medium": (2, 3), "long": (3, 99)}
_MAX_PUNCHY_LEN = 6

# Applied only when the "short_and_punchy" style is chosen.
_HARD_STYLES = {"short_and_punchy"}


_syllable_cache: dict[str, int] = {}


def count_syllables(name: str) -> int:
    """Syllables via CMUdict when the name is known, else a vowel-group heuristic."""
    key = name.lower()
    if key not in _syllable_cache:
        count = None
        try:
            import pronouncing
            phones = pronouncing.phones_for_word(key)
            if phones:
                count = pronouncing.syllable_count(phones[0])
        except Exception:
            pass
        if count is None:
            groups = len(re.findall(r"[aeiouy]+", key))
            # vowel-pair endings like -ia/-io/-ea are two syllables (Mia, Leo)
            count = groups + (1 if re.search(r"(ia|io|ea|eo|ua)$", key) else 0)
        _syllable_cache[key] = max(1, count)
    return _syllable_cache[key]


def _norm(name: str) -> str:
    return name.strip().lower()


# Names an LLM lists as traditional for a stated heritage may be rarer in the US data than the usual floor
# (many are given to a few hundred children, not a few thousand). They must still be in the dataset with
# at least this many recorded uses, so nothing invented gets through.
HERITAGE_MIN_COUNT = 100


@dataclass
class Constraints:
    sex: str                                   # "M" | "F"
    length: Optional[str] = None               # short | medium | long
    starting_letter: Optional[str] = None
    styles: list[str] = field(default_factory=list)
    last_name: Optional[str] = None
    siblings: list[str] = field(default_factory=list)
    exclude: set[str] = field(default_factory=set)   # avoid list + rejected names
    min_known_count: int = 0                   # 0 disables the "is a real name" check
    known_count: Optional[Callable[[str, str], int]] = None
    clash_fn: Optional[Callable[[str, str], dict]] = None
    heritage_names: set[str] = field(default_factory=set)   # lowercase; held to HERITAGE_MIN_COUNT instead of min_known_count

    @classmethod
    def from_request(
        cls,
        data: Any,
        *,
        rejected: set[str] | None = None,
        known_count: Callable[[str, str], int] | None = None,
        min_known_count: int = 1000,
        clash_fn: Callable[[str, str], dict] | None = None,
    ) -> "Constraints":
        gender = (getattr(data, "gender", "") or "").lower()
        letter = (getattr(data, "starting_letter", None) or "").strip()
        return cls(
            sex="F" if gender in ("girl", "female", "f") else "M",
            length=getattr(data, "length", None) or None,
            starting_letter=letter[:1].upper() or None,
            styles=list(getattr(data, "styles", None) or []),
            last_name=(getattr(data, "last_name", None) or "").strip() or None,
            siblings=[s for s in (getattr(data, "siblings", None) or []) if s.strip()],
            exclude={_norm(n) for n in (getattr(data, "names_to_avoid", None) or [])}
            | {_norm(n) for n in (rejected or set())},
            min_known_count=min_known_count if known_count else 0,
            known_count=known_count,
            clash_fn=clash_fn,
        )

    def violations(
        self, name: str, *, allow_novel: bool = False, skip_phonetic: bool = False
    ) -> list[str]:
        """Return human-readable reasons `name` is not allowed (empty list = valid).

        allow_novel skips the real-name check for deliberately invented names.
        skip_phonetic skips the (slower) CMUdict clash checks, for cheap pre-filtering
        of large name lists; run a full check on whatever survives.
        """
        name = name.strip()
        out: list[str] = []

        if not _NAME_RE.match(name) or not 2 <= len(name) <= 15:
            return ["not a plausible name"]
        low = _norm(name)

        if low in self.exclude:
            out.append("on your avoid/rejected list")

        if self.starting_letter and name[0].upper() != self.starting_letter:
            out.append(f"doesn't start with {self.starting_letter}")

        if self.length in _LENGTH_SYLLABLES:
            lo, hi = _LENGTH_SYLLABLES[self.length]
            if not lo <= count_syllables(name) <= hi:
                out.append(f"not {self.length} length")

        if _HARD_STYLES & set(self.styles) and len(name) > _MAX_PUNCHY_LEN:
            out.append("too long for 'short & punchy'")

        for sib in self.siblings:
            if low == _norm(sib):
                out.append(f"same as sibling {sib}")
            elif name[0].upper() == sib.strip()[:1].upper():
                out.append(f"same first letter as sibling {sib}")

        if self.last_name and low == _norm(self.last_name):
            out.append("same as last name")

        if not allow_novel and self.known_count and self.min_known_count:
            floor = min(self.min_known_count, HERITAGE_MIN_COUNT) if low in self.heritage_names else self.min_known_count
            if self.known_count(name, self.sex) < floor:
                out.append("not an established name in the dataset")

        if out or skip_phonetic or not self.clash_fn:
            return out
        for sib in self.siblings:
            if self.clash_fn(name, sib).get("clashes"):
                out.append(f"sounds too much like {sib}")
        if self.last_name and self.clash_fn(name, self.last_name).get("clashes"):
            out.append(f"clashes with last name {self.last_name}")

        return out

    def is_valid(self, name: str, **kw: Any) -> bool:
        return not self.violations(name, **kw)
