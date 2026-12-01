"""Summarise logged impressions: how often shown names are liked or rejected, by rank, source and ranker version.

This is the real-user counterpart to run_eval.py. With few sessions the numbers are noisy, so every
row carries its n; treat differences between ranker versions as meaningful only with a large n.

Usage (from api/, DATABASE_URL pointing at the app database):  uv run python eval/impressions_report.py
"""

from __future__ import annotations

import math
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from sqlmodel import Session  # noqa: E402

from db import engine, impression_outcomes  # noqa: E402


def rate(rows: list[dict], outcome: str) -> tuple[float, float]:
    """Share with this outcome and a 95% normal-approximation half-width."""
    n = len(rows)
    p = sum(r["outcome"] == outcome for r in rows) / n
    return p, 1.96 * math.sqrt(p * (1 - p) / n)


def table(title: str, rows: list[dict], key) -> list[str]:
    groups: dict = defaultdict(list)
    for r in rows:
        groups[key(r)].append(r)
    out = [f"\n{title}", f"{'':16}{'n':>6}{'liked':>16}{'rejected':>16}"]
    for k in sorted(groups):
        g = groups[k]
        (pl, wl), (pr, wr) = rate(g, "liked"), rate(g, "rejected")
        out.append(f"{str(k):16}{len(g):>6}{pl:>9.1%} ±{wl:>4.1%}{pr:>9.1%} ±{wr:>4.1%}")
    return out


def main() -> None:
    with Session(engine) as db:
        rows = impression_outcomes(db)
    if not rows:
        print("No impressions logged yet.")
        return
    sessions = len({r["session_id"] for r in rows})
    print(f"{len(rows)} impressions across {sessions} sessions")
    lines = table("By rank within batch (0 = first card)", rows, lambda r: r["rank"])
    lines += table("By source", rows, lambda r: r["source"])
    lines += table("By ranker version", rows, lambda r: r["ranker_version"])
    lines += table("By full config (ranker + prompts + LLM + data + build; see run_configs)", rows, lambda r: r["config_id"] or "(none)")
    lines += table("By likes known when shown", rows, lambda r: min(r["n_likes"], 5))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
