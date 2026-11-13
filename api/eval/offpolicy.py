"""Off-policy estimate: how well would ranker B have done, judged from what the app actually showed?

The replay (replay.py) scores a ranker only on names that were shown, ordered within a batch. This
goes further, using the logged exploration: every batch records the full candidate set the app chose
from and the exploration rate, so the chance that each candidate was shown is known. Inverse
propensity scoring then estimates the like rate per slot that a *different* ranker's top-n would have
achieved, including candidates the app's own ranker would not have shown.

  value(B) = mean over batches of (1/n) * sum over shown names a in B's top-n of  liked(a) / q(a)

where q(a) is the probability that name a was shown in that batch:
  top-n of the logged ranker:  1 - epsilon
  lower-ranked candidates:     E[min(Binomial(n, epsilon), m)] / m   (m = candidates below the top n)
Both follow from the selection rule in exploration.py, so they are computed rather than stored.

Limits, stated plainly:
  - Needs epsilon > 0. With epsilon = 0 only rankers whose top-n equals the app's can be judged;
    a batch where B picks a name the app could never have shown is "unsupported" and excluded (counted).
  - Large weights (rare names) make the estimate noisy; weights are clipped, which adds a small bias.
  - Like rate per slot is not the same as satisfaction; it is the signal the app has.

Usage (from api/):  uv run python eval/offpolicy.py [--db URL] [--split dev|test|all]
"""

from __future__ import annotations

import argparse
import math
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import replay as RP  # noqa: E402

MAX_WEIGHT = 20.0


@dataclass
class LoggedBatch:
    session_id: str
    shown_at: object
    epsilon: float
    n: int                                   # slots shown
    shown: list[str]
    candidates: list[tuple[str, float]]      # (name, ranker score), the app's ranker order


def inclusion_probs(epsilon: float, n: int, m: int) -> tuple[float, float]:
    """(P(a top-n name is shown), P(a lower-ranked candidate is shown)) under exploration.select_with_exploration."""
    if m <= 0 or epsilon <= 0:
        return 1.0, 0.0
    pmf = [math.comb(n, k) * epsilon**k * (1 - epsilon) ** (n - k) for k in range(n + 1)]
    rest = sum(p * min(k, m) for k, p in enumerate(pmf)) / m
    return 1.0 - epsilon, rest


def batch_value(b: LoggedBatch, top: list[str], liked: set[str], max_weight: float = MAX_WEIGHT) -> tuple[float, float, int] | None:
    """(IPS value, weight mass, weights clipped) of the policy that would show `top`; None if unsupported."""
    names = [c[0] for c in b.candidates]
    logged_top = set(names[: b.n])
    q_top, q_rest = inclusion_probs(b.epsilon, b.n, len(names) - b.n)
    q = {a: (q_top if a in logged_top else q_rest) for a in names}
    if any(q.get(a, 0.0) <= 0 for a in top):
        return None
    shown = set(b.shown)
    value = mass = 0.0
    clipped = 0
    for a in top:
        if a not in shown:
            continue
        w = 1.0 / q[a]
        if w > max_weight:
            w, clipped = max_weight, clipped + 1
        value += w * (a in liked)
        mass += w
    return value / b.n, mass / b.n, clipped


def evaluate(batches: list[LoggedBatch], events_by_session: dict, sex_by_session: dict, rankers: dict,
             max_weight: float = MAX_WEIGHT) -> dict:
    """Per-session IPS value for the app's own order and each ranker, on batches every policy can be judged on."""
    per: dict[str, dict[str, list[float]]] = {}
    stats = {"batches": 0, "used": 0, "unsupported": 0, "cold_start": 0, "clipped": 0, "weights": 0, "liked_shown": 0}
    for b in batches:
        stats["batches"] += 1
        events = events_by_session.get(b.session_id, [])
        likes, rejects = RP.state_at(events, b.shown_at)
        if not likes and not rejects:
            stats["cold_start"] += 1
            continue
        reacted = RP.reactions_after(events, b.shown_at)
        liked = {a for a, r in reacted.items() if r == "liked"}
        names = [c[0] for c in b.candidates]
        order = {a: i for i, a in enumerate(names)}
        tops = {"app's own order": names[: b.n]}
        for label, ranker in rankers.items():
            sc = ranker(likes, rejects, sex_by_session.get(b.session_id, "F"), names)
            tops[label] = sorted(names, key=lambda a: (-sc[a], order[a]))[: b.n]
        results = {label: batch_value(b, top, liked, max_weight) for label, top in tops.items()}
        if any(r is None for r in results.values()):
            stats["unsupported"] += 1
            continue
        stats["used"] += 1
        stats["liked_shown"] += len(liked & set(b.shown))
        for label, r in results.items():
            assert r is not None
            per.setdefault(b.session_id, {}).setdefault(label, []).append(r[0])
            stats["clipped"] += r[2]
            stats["weights"] += b.n
    return {"per_session": {s: {k: statistics.fmean(v) for k, v in d.items()} for s, d in per.items()}, "stats": stats}


# --------------------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------------------

def load_batches(engine, session_ids: set[str] | None = None) -> tuple[list[LoggedBatch], dict, dict]:
    from sqlmodel import Session, select

    from db import BatchCandidate, ImpressionMeta, NameImpression, RequestTrace

    sessions = {s.session_id: s for s in RP.load_sessions(engine) if session_ids is None or s.session_id in session_ids}
    events = {sid: s.events for sid, s in sessions.items()}
    sex = {sid: s.sex for sid, s in sessions.items()}
    batches = []
    with Session(engine) as db:
        cands: dict[str, list] = {}
        for c in db.exec(select(BatchCandidate).order_by(BatchCandidate.ranker_rank)).all():
            cands.setdefault(c.batch_id, []).append((c.name, c.score))
        shown: dict[str, list[str]] = {}
        eps_of: dict[str, float] = {}
        for m in db.exec(select(ImpressionMeta)).all():
            shown.setdefault(m.batch_id, []).append(m.name)
            eps_of[m.batch_id] = m.epsilon
        owner = {}
        shown_at = {}
        for i in db.exec(select(NameImpression)).all():
            owner[i.batch_id], shown_at[i.batch_id] = i.session_id, i.shown_at
        for t in db.exec(select(RequestTrace)).all():
            if t.batch_id in cands and t.batch_id in shown and owner.get(t.batch_id) in sessions:
                batches.append(LoggedBatch(owner[t.batch_id], shown_at[t.batch_id], eps_of[t.batch_id],
                                           len(shown[t.batch_id]), shown[t.batch_id], cands[t.batch_id]))
    return batches, events, sex


def render(result: dict, split: str) -> str:
    per, st = result["per_session"], result["stats"]
    L = ["# Off-policy estimate (inverse propensity scoring)\n",
         f"Split: `{split}`. {st['used']} of {st['batches']} logged batches used ({st['cold_start']} cold start, "
         f"{st['unsupported']} unsupported: a ranker picked a name the app could not have shown). "
         f"{st['clipped']} of {st['weights']} weights clipped at {MAX_WEIGHT:.0f}.\n"]
    if st["used"] and not st["liked_shown"]:
        L.append("> No shown name was liked in the used batches, so every estimate is 0. Nothing can be learned until users react.\n")
    if len(per) < 25:
        L.append(f"> Only {len(per)} sessions: intervals are wide and the comparison is liberal below about 25 (REPLAY_CALIBRATION.md).\n")
    methods = sorted({m for v in per.values() for m in v}, key=lambda m: -statistics.fmean(v[m] for v in per.values() if m in v))
    ref = "app's own order"
    L += ["Estimated like rate per slot if each policy had chosen the names; 95% t-interval over sessions.\n",
          "| Policy | Like rate per slot | 95% interval | vs app's own (paired) |", "|---|---|---|---|"]
    for m in methods:
        mu, lo, hi = RP.t_interval([v[m] for v in per.values() if m in v])
        lo, hi = max(0.0, lo), min(1.0, hi)          # a rate cannot leave [0, 1]
        diff = ""
        if m != ref and ref in methods:
            d, dlo, dhi = RP.t_interval([v[m] - v[ref] for v in per.values() if m in v and ref in v])
            diff = f"{d:+.3f} ({dlo:+.3f} to {dhi:+.3f})"
        L.append(f"| {m} | {mu:.3f} | {lo:.3f} to {hi:.3f} | {diff} |")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db")
    ap.add_argument("--split", choices=["dev", "test", "all"], default="all")
    ap.add_argument("--out")
    args = ap.parse_args()
    from sqlmodel import create_engine

    import db as app_db
    import run_eval as R

    engine = create_engine(args.db) if args.db else app_db.engine
    ids = {s.session_id for s in RP.load_sessions(engine) if args.split == "all" or RP.split_of(s.session_id) == args.split}
    batches, events, sex = load_batches(engine, ids)
    if not batches:
        sys.exit("No batches with a logged candidate set found (generate requests made after this was added).")
    text = render(evaluate(batches, events, sex, RP.build_rankers(R.World())), args.split)
    print(text)
    if args.out:
        Path(args.out).write_text(text)


if __name__ == "__main__":
    main()
