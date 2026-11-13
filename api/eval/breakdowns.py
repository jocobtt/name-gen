"""Where do users like and reject names, and why? Position effects and reject reasons over time.

Two questions the other reports do not answer:

  Position   Is a name liked more because it was shown first, or because the ranker put it first? The raw
             like rate by shown position mixes the two (the ranker's best names go first). Slots filled by
             a random lower-ranked candidate (exploration) have no ranker quality advantage, so their like
             rate by position is a cleaner read of position alone. It needs EXPLORE_EPSILON > 0 and is
             noisy with few sessions, which the intervals show.
  Reasons    Which reject reasons parents give, and are they shifting over time? A rising share of
             "too_common" says the ranker leans popular; "family_or_ex" is not fixable by ranking at all.

Outcome definition is the same as the replay: the first like or reject of the name after it was shown;
a name never reacted to is "ignored".

Usage (from api/):  uv run python eval/breakdowns.py [--db URL] [--out FILE]
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import replay as RP  # noqa: E402
from trace_report import wilson  # noqa: E402


def by_position(rows: list[dict]) -> dict:
    """rows: position (0-based shown rank), explored (bool or None if unknown), outcome (liked/rejected/ignored).

    Returns {position: {"all": (n, liked, rejected), "explored": (n, liked, rejected)}}.
    """
    out: dict[int, dict[str, list[int]]] = defaultdict(dict)
    for r in rows:
        for key in ("all",) + (("explored",) if r.get("explored") else ()):
            c = out[r["position"]].setdefault(key, [0, 0, 0])
            c[0] += 1
            c[1] += r["outcome"] == "liked"
            c[2] += r["outcome"] == "rejected"
    return {p: {k: tuple(v) for k, v in d.items()} for p, d in sorted(out.items())}


def reasons_over_time(events: list[dict], bucket: str = "week") -> dict:
    """Reject reasons per time bucket, plus how many rejections carry one.

    events: session_id, name, action, reason, created_at. The app records a reason either on the reject
    itself (given at click time) or as a later `reject_reason` event (asked afterwards). Each rejected name
    counts once, in the period of its first rejection, with the last reason given for it.
    """
    def key(ts):
        iso = ts.isocalendar()
        return f"{iso[0]}-W{iso[1]:02d}" if bucket == "week" else ts.strftime("%Y-%m-%d")

    first: dict[tuple, object] = {}
    reason_of: dict[tuple, str] = {}
    for e in sorted(events, key=lambda e: e["created_at"]):
        k = (e.get("session_id"), e.get("name"))
        if e["action"] == "reject":
            first.setdefault(k, e["created_at"])
        if e["action"] in ("reject", "reject_reason") and e["reason"]:
            reason_of[k] = e["reason"]
    reasons: dict[str, Counter] = defaultdict(Counter)
    rejects: Counter = Counter()
    for k, ts in first.items():
        rejects[key(ts)] += 1
        if k in reason_of:
            reasons[key(ts)][reason_of[k]] += 1
    buckets = sorted(rejects)
    return {"buckets": buckets, "reasons": {b: dict(reasons[b]) for b in buckets},
            "reject_n": {b: rejects[b] for b in buckets},
            "with_reason": {b: sum(reasons[b].values()) for b in buckets}}


def load(engine) -> tuple[list[dict], list[dict]]:
    from db import FeedbackEvent, ImpressionMeta, NameImpression
    from sqlmodel import Session, select

    sessions = {s.session_id: s for s in RP.load_sessions(engine)}
    reacted: dict[str, dict[str, str]] = {}
    with Session(engine) as db:
        explored = {(m.batch_id, m.name): m.explored for m in db.exec(select(ImpressionMeta)).all()}
        rows = []
        for i in db.exec(select(NameImpression)).all():
            s = sessions.get(i.session_id)
            if s is None:
                continue
            batch = next((b for b in s.batches if b.batch_id == i.batch_id), None)
            if batch is None:
                continue
            if i.batch_id not in reacted:
                reacted[i.batch_id] = RP.reactions_after(s.events, batch.shown_at)
            rows.append({"session_id": i.session_id, "position": i.rank, "source": i.source,
                         "explored": explored.get((i.batch_id, i.name)),
                         "outcome": reacted[i.batch_id].get(i.name, "ignored")})
        events = [{"session_id": e.session_id, "name": e.name, "action": e.action, "reason": e.reason, "created_at": e.created_at}
                  for e in db.exec(select(FeedbackEvent)).all()]
    return rows, events


def _rate(k: int, n: int) -> str:
    if not n:
        return "n/a"
    lo, hi = wilson(k, n)
    return f"{k / n:.0%} ({lo:.0%} to {hi:.0%})"


def render(pos: dict, reasons: dict) -> str:
    L = ["# Position and reject-reason breakdowns\n",
         "### Like rate by shown position\n",
         "All slots mix position with ranker quality (the best names go first). Explored slots were filled at random, "
         "so they show position alone, but there are few of them. 95% Wilson intervals; they treat slots as independent, "
         "which understates the uncertainty because one parent's slots are correlated.\n",
         "| Position | Slots | Liked | Rejected | Liked, explored slots only |", "|---|---|---|---|---|"]
    for p, d in pos.items():
        n, liked, rejected = d["all"]
        en, eliked, _er = d.get("explored", (0, 0, 0))
        L.append(f"| {p + 1} | {n} | {_rate(liked, n)} | {_rate(rejected, n)} | {_rate(eliked, en)} (n={en}) |")
    L += ["", "### Reject reasons over time\n"]
    if not reasons["buckets"]:
        L.append("No rejections logged yet.")
    elif not sum(reasons["with_reason"].values()):
        L.append(f"{sum(reasons['reject_n'].values())} rejections, none with a reason given yet.")
    else:
        names = sorted({r for b in reasons["reasons"].values() for r in b})
        L += ["| Period | Rejects | With a reason | " + " | ".join(names) + " |", "|---|---|---|" + "---|" * len(names)]
        for b in reasons["buckets"]:
            cells = [str(reasons["reasons"][b].get(r, 0)) for r in names]
            L.append(f"| {b} | {reasons['reject_n'][b]} | {reasons['with_reason'][b]} | " + " | ".join(cells) + " |")
        total_rej = sum(reasons["reject_n"].values())
        total_with = sum(reasons["with_reason"].values())
        L.append(f"\n{total_with} of {total_rej} rejections carry a reason, so these counts describe the parents who bothered to give one.")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db")
    ap.add_argument("--out")
    args = ap.parse_args()
    from sqlmodel import create_engine

    import db as app_db

    engine = create_engine(args.db) if args.db else app_db.engine
    rows, events = load(engine)
    if not rows:
        sys.exit("No logged impressions found.")
    text = render(by_position(rows), reasons_over_time(events))
    print(text)
    if args.out:
        Path(args.out).write_text(text)


if __name__ == "__main__":
    main()
