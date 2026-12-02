"""Operational report from logged request traces: how often the LLM step fails, where time goes.

Answers the questions an offline benchmark cannot: in real traffic, how often does the LLM fall back
to plain text, which stage is slow, does either differ by model or build (`config_id`), and which
errors recur. Pairs with impressions_report.py (what users did) and replay.py (how rankers would
have ordered it).

Usage (from api/, DATABASE_URL pointing at the app database):
    uv run python eval/trace_report.py [--db URL]
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson interval for a proportion; sane for small n and for 0 or n successes."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centre - half), min(1.0, centre + half)


def pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def summarize(rows: list[dict]) -> dict:
    """rows: source, llm_status, llm_error, stages (dict), total_s, config_id, llm_model."""
    llm_rows = [r for r in rows if r["llm_status"] in ("ok", "fallback")]
    fallbacks = [r for r in llm_rows if r["llm_status"] == "fallback"]
    by_model: dict[str, list[dict]] = defaultdict(list)
    for r in llm_rows:
        by_model[r.get("llm_model") or "unknown"].append(r)
    stage_times: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        for stage, secs in r["stages"].items():
            stage_times[stage].append(secs)
    failed = [r for r in rows if r["llm_status"] == "error"]
    return {
        "failed_n": len(failed),
        "failed_ci": wilson(len(failed), len(rows)),
        "failed_by_source": Counter(r["source"] for r in failed),
        "failed_errors": Counter((r["llm_error"] or "")[:90] for r in failed).most_common(5),
        "n": len(rows),
        "by_source": Counter(r["source"] for r in rows),
        "llm_n": len(llm_rows),
        "fallback_n": len(fallbacks),
        "fallback_ci": wilson(len(fallbacks), len(llm_rows)),
        "by_model": {m: (len(v), sum(r["llm_status"] == "fallback" for r in v)) for m, v in by_model.items()},
        "errors": Counter((r["llm_error"] or "")[:90] for r in fallbacks).most_common(5),
        "stages": {s: (len(v), statistics.median(v), pct(v, 0.95)) for s, v in sorted(stage_times.items())},
    }


def check(s: dict, max_fallback: float | None, max_failure: float | None, min_requests: int = 20) -> list[str]:
    """Alerts for rates that are confidently above a limit: the *lower* end of the 95% interval must exceed it,
    so a couple of unlucky requests in a small sample do not fire an alert."""
    alerts = []
    if max_failure is not None and s["n"] >= min_requests and s["failed_ci"][0] > max_failure:
        alerts.append(f"failure rate {s['failed_n']}/{s['n']} (95% interval from {s['failed_ci'][0]:.0%}) is above {max_failure:.0%}")
    if max_fallback is not None and s["llm_n"] >= min_requests and s["fallback_ci"][0] > max_fallback:
        alerts.append(f"LLM fallback rate {s['fallback_n']}/{s['llm_n']} (95% interval from {s['fallback_ci'][0]:.0%}) is above {max_fallback:.0%}")
    return alerts


def render(s: dict) -> str:
    L = [f"{s['n']} request traces", "", "By source: " + ", ".join(f"{k} {v}" for k, v in s["by_source"].most_common())]
    if s["failed_n"]:
        lo, hi = s["failed_ci"]
        L += ["", f"Requests that failed outright (no names returned): {s['failed_n']} of {s['n']} "
                  f"({s['failed_n'] / s['n']:.0%}; 95% interval {lo:.0%} to {hi:.0%}); by source: "
                  + ", ".join(f"{k} {v}" for k, v in s["failed_by_source"].most_common())]
        L += [f"  x{c}  {err or '(no message)'}" for err, c in s["failed_errors"]]
    if s["llm_n"]:
        lo, hi = s["fallback_ci"]
        L += ["", f"LLM description step: {s['llm_n'] - s['fallback_n']} ok, {s['fallback_n']} fell back to plain text "
                  f"({s['fallback_n'] / s['llm_n']:.0%}; 95% interval {lo:.0%} to {hi:.0%})"]
        for m, (n, f) in s["by_model"].items():
            L.append(f"  {m}: {n} runs, {f} fallbacks")
        for err, c in s["errors"]:
            L.append(f"  x{c}  {err or '(no message)'}")
    L += ["", f"{'stage':18}{'n':>6}{'p50 s':>10}{'p95 s':>10}"]
    L += [f"{st:18}{n:>6}{p50:>10.2f}{p95:>10.2f}" for st, (n, p50, p95) in s["stages"].items()]
    return "\n".join(L)


def load_rows(engine) -> list[dict]:
    from sqlmodel import Session, select

    from db import RequestTrace, RunConfig

    with Session(engine) as db:
        models = {c.config_id: json.loads(c.config_json).get("llm_model") for c in db.exec(select(RunConfig)).all()}
        return [{"source": t.source, "llm_status": t.llm_status, "llm_error": t.llm_error,
                 "stages": json.loads(t.stages_json), "total_s": t.total_s, "config_id": t.config_id,
                 "llm_model": models.get(t.config_id)} for t in db.exec(select(RequestTrace)).all()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", help="database URL (default: the app's DATABASE_URL)")
    ap.add_argument("--max-fallback-rate", type=float, help="exit 1 if the LLM fallback rate is confidently above this (e.g. 0.1)")
    ap.add_argument("--max-failure-rate", type=float, help="exit 1 if requests that failed outright are confidently above this")
    ap.add_argument("--min-requests", type=int, default=20, help="never alert on fewer requests than this")
    args = ap.parse_args()
    from sqlmodel import create_engine

    import db as app_db

    rows = load_rows(create_engine(args.db) if args.db else app_db.engine)
    if not rows:
        print("No request traces logged yet.")
        return
    summary = summarize(rows)
    print(render(summary))
    alerts = check(summary, args.max_fallback_rate, args.max_failure_rate, args.min_requests)
    for a in alerts:
        print(f"ALERT: {a}")
    if alerts:
        sys.exit(1)


if __name__ == "__main__":
    main()
