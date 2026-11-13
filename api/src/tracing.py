"""Per-request trace: what was asked, how long each stage took, and whether the LLM step worked.

A `Trace` rides along on `NameGenDeps` for one request. The pipeline fills it in; the endpoint that
logs the impressions persists it (see `db.log_trace`), joined to impressions by batch id. It records
the *shape* of a request (counts and flags), never the family's names, so traces can be shared and
analysed without exposing who asked.
"""

from __future__ import annotations

import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator


@dataclass
class Trace:
    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    source: str = ""                                   # generate | refine | pool | quick | pool+quick
    request: dict[str, Any] = field(default_factory=dict)
    stages: dict[str, float] = field(default_factory=dict)   # stage name -> seconds
    llm_status: str = "n/a"                            # n/a | ok | fallback (LLM step failed, ML text used)
    llm_error: str = ""
    n_candidates: int = 0                              # validated candidates the selection chose from
    epsilon: float = 0.0                               # exploration rate in force for this request
    slots: list[dict[str, Any]] = field(default_factory=list)   # per shown slot, see exploration.py
    candidates: list[dict[str, Any]] = field(default_factory=list)   # full candidate set {name, score}, ranker order

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            self.stages[name] = round(self.stages.get(name, 0.0) + time.perf_counter() - start, 4)

    def total(self) -> float:
        return round(sum(self.stages.values()), 4)


def summarize_request(data: Any) -> dict[str, Any]:
    """Structure of the request without any names: which constraints were active and how many."""
    def n(attr: str) -> int:
        return len(getattr(data, attr, None) or [])

    return {
        "gender": (getattr(data, "gender", "") or "").lower() or None,
        "length": getattr(data, "length", None) or None,
        "starting_letter": bool(getattr(data, "starting_letter", None)),
        "styles": sorted(getattr(data, "styles", None) or []),
        "n_siblings": n("siblings"),
        "n_avoid": n("names_to_avoid"),
        "has_last_name": bool(getattr(data, "last_name", None)),
        "has_heritage": bool(getattr(data, "background1", None) or getattr(data, "background2", None)),
    }
