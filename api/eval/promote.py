"""Should a candidate ranker replace the shipped one? A decision rule, not just a table.

Uses the paired per-session differences from the replay (and the off-policy estimate when exploration
was on) with the calibrated t-interval. Thresholds come from REPLAY_CALIBRATION.md: below about 25
sessions the interval flags equal rankers too often, so no decision is made there.

  PROMOTE       replay interval is entirely above the minimum gain, and the off-policy interval (if any)
                does not point the other way
  REJECT        replay interval is entirely below zero
  KEEP          otherwise: no detectable difference, keep the shipped ranker
  INSUFFICIENT  fewer than MIN_SESSIONS sessions with both scores

Exit code: 0 promote, 1 keep or reject, 2 insufficient data. Evaluate on the `test` split: the `dev` split is
for tuning, so judging a change on it would reuse the data that shaped it.

Usage (from api/):  uv run python eval/promote.py --candidate "<ranker name>" [--db URL] [--min-gain 0.01]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import replay as RP  # noqa: E402

MIN_SESSIONS = 25
SHIPPED = "shipped (embeddings + profile)"


def decide(diffs: list[float], offpolicy_diffs: list[float] | None = None, min_gain: float = 0.0,
           min_sessions: int = MIN_SESSIONS) -> dict:
    """diffs: candidate minus shipped, one per session (AUC for replay, like rate for off-policy)."""
    if len(diffs) < min_sessions:
        return {"decision": "INSUFFICIENT", "n": len(diffs),
                "reason": f"{len(diffs)} sessions; need {min_sessions} before an interval can be trusted"}
    mean, lo, hi = RP.t_interval(diffs)
    out = {"n": len(diffs), "mean": mean, "low": lo, "high": hi}
    if hi < 0:
        return {**out, "decision": "REJECT", "reason": f"candidate is worse: {mean:+.3f} ({lo:+.3f} to {hi:+.3f})"}
    if lo <= min_gain:
        return {**out, "decision": "KEEP", "reason": f"no detectable gain over {min_gain:+.3f}: {mean:+.3f} ({lo:+.3f} to {hi:+.3f})"}
    if offpolicy_diffs is not None and len(offpolicy_diffs) >= min_sessions:
        om, olo, ohi = RP.t_interval(offpolicy_diffs)
        if ohi < 0:
            return {**out, "decision": "KEEP", "reason": f"replay says better but off-policy says worse ({om:+.3f}); investigate"}
    return {**out, "decision": "PROMOTE", "reason": f"better by {mean:+.3f} ({lo:+.3f} to {hi:+.3f}) over {len(diffs)} sessions"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", required=True, help="ranker name as shown in the replay table")
    ap.add_argument("--db")
    ap.add_argument("--split", choices=["dev", "test", "all"], default="test")
    ap.add_argument("--min-gain", type=float, default=0.0)
    args = ap.parse_args()
    from sqlmodel import create_engine

    import db as app_db
    import offpolicy as OP
    import run_eval as R

    engine = create_engine(args.db) if args.db else app_db.engine
    sessions = [s for s in RP.load_sessions(engine) if args.split == "all" or RP.split_of(s.session_id) == args.split]
    rankers = RP.build_rankers(R.World())
    if args.candidate not in rankers:
        sys.exit(f"unknown ranker {args.candidate!r}; choose from {sorted(rankers)}")
    per = RP.evaluate(sessions, rankers)["per_session"]
    diffs = [v[args.candidate] - v[SHIPPED] for v in per.values() if args.candidate in v and SHIPPED in v]

    op_diffs = None
    batches, events, sex = OP.load_batches(engine, {s.session_id for s in sessions})
    if batches and any(b.epsilon > 0 for b in batches):
        op = OP.evaluate(batches, events, sex, {args.candidate: rankers[args.candidate]})["per_session"]
        op_diffs = [v[args.candidate] - v["app's own order"] for v in op.values() if args.candidate in v]

    r = decide(diffs, op_diffs, args.min_gain)
    print(f"{r['decision']}: {r['reason']}")
    sys.exit({"PROMOTE": 0, "KEEP": 1, "REJECT": 1, "INSUFFICIENT": 2}[r["decision"]])


if __name__ == "__main__":
    main()
