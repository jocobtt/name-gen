"""Offline replay: judge rankers on what real sessions actually did.

For every logged batch, rebuild the taste signal the app had *at that moment* (the likes and rejects
recorded before the batch was shown, from the append-only feedback_events), score the names in the
batch with each candidate ranker, and check how well each ranker ordered the names the user then
liked above the ones they rejected (pairwise AUC within the batch). Rankers are compared on the same
batches; uncertainty is a bootstrap over *sessions*, since batches within a session are not
independent. Session ids are split deterministically into dev and test halves so a ranker change can
be tuned on dev and confirmed on test.

What it can and cannot say. It scores rankers on the names the shipped ranker chose to show, so it
measures how well a ranker *orders* a shortlist, not whether it would have found better names
outside it. When EXPLORE_EPSILON > 0 some slots hold randomly drawn lower-ranked names, and
`exploration_summary` uses those randomized slots to estimate how much the ranker's order matters at
all. Counterfactual claims beyond that need much more data than a small pilot.

Usage (from api/, DATABASE_URL pointing at the app database):
    uv run python eval/replay.py [--split dev|test|all] [--db URL]
    uv run python eval/replay.py --simulate 60 --db sqlite:///replay_demo.db   # synthetic sessions,
                                                                                # to check the harness
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE))

Ranker = Callable[[list[str], list[str], str, list[str]], dict[str, float]]   # likes, rejects, sex, names -> scores


# --------------------------------------------------------------------------------------
# Pure logic (unit-tested without any model)
# --------------------------------------------------------------------------------------

@dataclass
class Batch:
    batch_id: str
    shown_at: datetime
    names: list[tuple[str, int, float]]          # (name, rank, logged score)


@dataclass
class SessionLog:
    session_id: str
    sex: str
    events: list[tuple[datetime, int, str, str | None]] = field(default_factory=list)   # (ts, id, action, name)
    batches: list[Batch] = field(default_factory=list)


# The app's real ranking uses more than taste: style, length and letter fit plus small bonuses. The replay can
# rebuild only the taste part from history, and on real traffic the two agree on just 3 of the top 5 picks once a
# parent has reacted. So the reference for "is B better?" is the deployed score the app logged, not the rebuilt model.
DEPLOYED = "deployed ranker (logged scores)"
TASTE_ONLY = "taste model only (rebuilt: no style, length or letter terms)"


def split_of(session_id: str) -> str:
    """Stable dev/test assignment, independent of insertion order or database."""
    return "dev" if int(hashlib.sha1(session_id.encode()).hexdigest(), 16) % 2 == 0 else "test"


def state_at(events: list[tuple[datetime, int, str, str | None]], when: datetime) -> tuple[list[str], list[str]]:
    """(likes, rejects) known strictly before `when`, replaying like/unlike/reject/unreject in order."""
    likes: dict[str, None] = {}
    rejects: dict[str, None] = {}
    for ts, _id, action, name in sorted(events, key=lambda e: (e[0], e[1])):
        if ts >= when or not name:
            continue
        if action == "like":
            likes[name] = None
        elif action == "unlike":
            likes.pop(name, None)
        elif action == "reject":
            rejects[name] = None
        elif action == "unreject":
            rejects.pop(name, None)
    return list(likes), list(rejects)


def reactions_after(events: list[tuple[datetime, int, str, str | None]], when: datetime) -> dict[str, str]:
    """First like or reject of each name at or after `when` ("liked" / "rejected")."""
    out: dict[str, str] = {}
    for ts, _id, action, name in sorted(events, key=lambda e: (e[0], e[1])):
        if ts < when or not name or name in out:
            continue
        if action in ("like", "reject"):
            out[name] = "liked" if action == "like" else "rejected"
    return out


def pairwise_auc(scores: dict[str, float], positives: set[str], negatives: set[str]) -> float:
    wins = 0.0
    for p in positives:
        for n in negatives:
            wins += 1.0 if scores[p] > scores[n] else 0.5 if scores[p] == scores[n] else 0.0
    return wins / (len(positives) * len(negatives))


def evaluate(
    sessions: list[SessionLog], rankers: dict[str, Ranker], include_logged: bool = True
) -> dict:
    """Per-session mean batch-AUC for every method, plus coverage counts."""
    per_session: dict[str, dict[str, float]] = {}
    stats = {"sessions": 0, "batches_total": 0, "batches_eligible": 0, "skipped_cold_start": 0,
             "skipped_no_contrast": 0, "labelled_impressions": 0}
    for s in sessions:
        stats["sessions"] += 1
        collected: dict[str, list[float]] = {}
        for b in s.batches:
            stats["batches_total"] += 1
            likes, rejects = state_at(s.events, b.shown_at)
            if not likes and not rejects:
                stats["skipped_cold_start"] += 1
                continue
            reacted = reactions_after(s.events, b.shown_at)
            names = [n for n, _r, _sc in b.names]
            pos = {n for n in names if reacted.get(n) == "liked"}
            neg = {n for n in names if reacted.get(n) == "rejected"}
            if not pos or not neg:
                stats["skipped_no_contrast"] += 1
                continue
            stats["batches_eligible"] += 1
            stats["labelled_impressions"] += len(pos) + len(neg)
            for name, ranker in rankers.items():
                collected.setdefault(name, []).append(pairwise_auc(ranker(likes, rejects, s.sex, names), pos, neg))
            if include_logged:
                logged = {n: sc for n, _r, sc in b.names}
                collected.setdefault(DEPLOYED, []).append(pairwise_auc(logged, pos, neg))
        if collected:
            per_session[s.session_id] = {m: statistics.fmean(v) for m, v in collected.items()}
    return {"per_session": per_session, "stats": stats}


def bootstrap_ci(values: list[float], reps: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    """(mean, low, high) 95% percentile bootstrap over the values (here: over sessions)."""
    rng = random.Random(seed)
    n = len(values)
    means = sorted(statistics.fmean(rng.choices(values, k=n)) for _ in range(reps))
    return statistics.fmean(values), means[int(0.025 * reps)], means[int(0.975 * reps) - 1]


def t_interval(values: list[float]) -> tuple[float, float, float]:
    """(mean, low, high) 95% t-interval over the values (here: per-session scores or paired differences).

    Used for the report instead of the percentile bootstrap: calibration_study shows the bootstrap
    claims differences too often with few sessions (15% false positives at 10 sessions), which is
    where early real data will be.
    """
    from scipy import stats

    n = len(values)
    mean = statistics.fmean(values)
    if n < 3:
        return mean, float("nan"), float("nan")
    half = stats.t.ppf(0.975, n - 1) * statistics.stdev(values) / math.sqrt(n)
    return mean, mean - half, mean + half


def exploration_summary(rows: list[dict], reps: int = 2000, seed: int = 0) -> dict | None:
    """Like rate of exploit vs explore slots, from impressions joined with their selection metadata.

    `rows` need: session_id, explored (bool), epsilon (float), outcome ("liked" / "rejected" / "ignored").
    Only batches produced with epsilon > 0 are comparable; each slot was randomized independently.
    The interval is a bootstrap over *sessions*: slots in one session share a parent's taste, so
    treating them as independent would understate the uncertainty.
    """
    rows = [r for r in rows if r["epsilon"] > 0]
    if not any(r["explored"] for r in rows) or all(r["explored"] for r in rows):
        return None
    per: dict[str, list[int]] = {}           # session -> [exploit_n, exploit_liked, explore_n, explore_liked]
    for r in rows:
        c = per.setdefault(r["session_id"], [0, 0, 0, 0])
        i = 2 if r["explored"] else 0
        c[i] += 1
        c[i + 1] += r["outcome"] == "liked"
    totals = [sum(c[i] for c in per.values()) for i in range(4)]
    lift = totals[1] / totals[0] - totals[3] / totals[2]

    rng = random.Random(seed)
    sessions = list(per.values())
    lifts = []
    for _ in range(reps):
        t = [0, 0, 0, 0]
        for c in rng.choices(sessions, k=len(sessions)):
            for i in range(4):
                t[i] += c[i]
        if t[0] and t[2]:
            lifts.append(t[1] / t[0] - t[3] / t[2])
    lifts.sort()
    nan = float("nan")
    lo, hi = (lifts[int(0.025 * len(lifts))], lifts[int(0.975 * len(lifts)) - 1]) if len(lifts) >= 20 else (nan, nan)
    return {"exploit_n": totals[0], "explore_n": totals[2], "exploit_like_rate": totals[1] / totals[0],
            "explore_like_rate": totals[3] / totals[2], "lift": lift, "lift_ci_95": (lo, hi), "sessions": len(per)}


# --------------------------------------------------------------------------------------
# Loading from the database
# --------------------------------------------------------------------------------------

def load_sessions(engine) -> list[SessionLog]:
    from sqlmodel import Session, select

    from db import FeedbackEvent, NameImpression, SessionPreferences
    from sqlmodel import col

    logs: dict[str, SessionLog] = {}
    with Session(engine) as db:
        for p in db.exec(select(SessionPreferences)).all():
            gender = (json.loads(p.preferences_json).get("gender") or "").lower()
            logs[p.session_id] = SessionLog(p.session_id, "M" if gender in ("boy", "male", "m") else "F")
        for e in db.exec(select(FeedbackEvent)).all():
            logs.setdefault(e.session_id, SessionLog(e.session_id, "F")).events.append(
                (e.created_at, e.id or 0, e.action, e.name))
        by_batch: dict[str, Batch] = {}
        owner: dict[str, str] = {}
        for i in db.exec(select(NameImpression).order_by(col(NameImpression.id))).all():
            b = by_batch.setdefault(i.batch_id, Batch(i.batch_id, i.shown_at, []))
            b.names.append((i.name, i.rank, i.score))
            owner[i.batch_id] = i.session_id
        for bid, b in by_batch.items():
            logs.setdefault(owner[bid], SessionLog(owner[bid], "F")).batches.append(b)
    for s in logs.values():
        s.batches.sort(key=lambda b: b.shown_at)
    return [s for s in logs.values() if s.batches]


def exploration_rows(engine, session_ids: set[str] | None = None) -> list[dict]:
    """Impressions joined with how they were selected, optionally restricted to some sessions (so a
    dev-split report never includes test-split sessions).

    The outcome uses the same definition as the replay: the user's *first* like or reject of the name
    after it was shown, so a later un-like does not rewrite what happened.
    """
    from db import ImpressionMeta
    from sqlmodel import Session, select

    by_batch: dict[str, tuple[SessionLog, Batch]] = {}
    for s in load_sessions(engine):
        if session_ids is None or s.session_id in session_ids:
            for b in s.batches:
                by_batch[b.batch_id] = (s, b)
    reacted: dict[str, dict[str, str]] = {}
    rows = []
    with Session(engine) as db:
        for m in db.exec(select(ImpressionMeta)).all():
            if m.batch_id not in by_batch:
                continue
            s, b = by_batch[m.batch_id]
            if m.batch_id not in reacted:
                reacted[m.batch_id] = reactions_after(s.events, b.shown_at)
            rows.append({"session_id": s.session_id, "explored": m.explored, "epsilon": m.epsilon,
                         "outcome": reacted[m.batch_id].get(m.name, "ignored")})
    return rows


# --------------------------------------------------------------------------------------
# Real rankers (need the name dataset and embedding model)
# --------------------------------------------------------------------------------------

def build_rankers(world) -> dict[str, Ranker]:
    import run_eval as R

    def model(likes, rejects, sex):
        return R.make_model(world, sex, likes, rejects)

    def shipped(likes, rejects, sex, names):
        m = model(likes, rejects, sex)
        return {n: (m.affinity(n)[0] or 0.0) for n in names}

    def knn_only(likes, rejects, sex, names):
        m = model(likes, rejects, sex)
        return {n: m._knn(n)[0] for n in names}

    def profile_only(likes, rejects, sex, names):
        m = model(likes, rejects, sex)
        return {n: m.quick_score(n) for n in names}

    def popularity(likes, rejects, sex, names):
        rows = world.rows[sex]
        return {n: float(rows.get(n.title(), {}).get("total_count", 0)) for n in names}

    def rand(likes, rejects, sex, names):
        r = random.Random(",".join(sorted(names)))
        return {n: r.random() for n in names}

    return {TASTE_ONLY: shipped, "embeddings only": knn_only, "profile only": profile_only,
            "popularity": popularity, "random": rand}


# --------------------------------------------------------------------------------------
# Synthetic sessions, to check the harness end to end (NOT evidence about real users)
# --------------------------------------------------------------------------------------

def simulate(world, engine, n_sessions: int, epsilon: float = 0.15, rounds: int = 6, seed: int = 7) -> None:
    """Synthetic logged sessions from rule-defined parents (every name is definitively a fit or not).

    The parent is session_sim.py's "realistic" user: likes a fitting name 70% of the time, likes a
    non-fitting one 10% of the time, rejects a non-fitting one 40% of the time. Mirrors what the app
    writes: impressions, selection metadata, append-only events, and the liked/rejected tables.
    """
    from datetime import timedelta, timezone

    import rule_benchmark as RB
    import run_eval as R
    import session_sim as SS
    from db import (BatchCandidate, RequestTrace, FeedbackEvent, ImpressionMeta, LikedName, NameImpression, RejectedName, SessionPreferences,
                    SQLModel, UserSession)
    from exploration import select_with_exploration
    from sqlmodel import Session

    SQLModel.metadata.create_all(engine)
    rng = random.Random(seed)
    clock = datetime(2026, 1, 1, tzinfo=timezone.utc)
    personas = RB.build_personas(world)
    labels = sorted(personas)
    cond = SS.CONDITIONS["realistic"]
    with Session(engine) as db:
        for i in range(n_sessions):
            pers = personas[labels[i % len(labels)]]
            sex, members = pers["sex"], set(pers["members"])
            sid = f"sim-{i:04d}"
            db.add(UserSession(id=sid))
            db.add(SessionPreferences(session_id=sid, preferences_json=json.dumps({"gender": "girl" if sex == "F" else "boy"})))
            db.commit()
            likes = rng.sample(pers["members"], 2)
            rejects: list[str] = []
            shown: set[str] = set(likes)

            def like(n: str) -> None:
                nonlocal clock
                clock += timedelta(seconds=2)
                db.add(FeedbackEvent(session_id=sid, action="like", name=n, created_at=clock))
                db.add(LikedName(session_id=sid, name=n, added_at=clock))

            def reject(n: str) -> None:
                nonlocal clock
                clock += timedelta(seconds=2)
                db.add(FeedbackEvent(session_id=sid, action="reject", name=n, created_at=clock))
                db.add(RejectedName(session_id=sid, name=n, added_at=clock))

            for n in likes:
                like(n)
            for r in range(rounds):
                m = R.make_model(world, sex, likes, rejects)
                cands = [n for n in world.universe[sex] if n not in shown]
                ranked = sorted(cands, key=lambda n: -(m.affinity(n)[0] or 0.0))[:15]
                picked, slots = select_with_exploration([{"name": n} for n in ranked], 5, epsilon, rng)
                clock += timedelta(seconds=30)
                batch = f"{sid}-b{r}"
                names = [p["name"] for p in picked]
                for k, (n, slot) in enumerate(zip(names, slots)):
                    db.add(NameImpression(session_id=sid, batch_id=batch, name=n, rank=k, score=m.affinity(n)[0] or 0.0,
                                          score_breakdown_json="{}", source="generate", ranker_version="sim",
                                          n_likes=len(likes), n_rejects=len(rejects), shown_at=clock))
                    db.add(ImpressionMeta(batch_id=batch, name=n, explored=slot["explored"], propensity=slot["propensity"],
                                          epsilon=epsilon, ranker_rank=slot["ranker_rank"]))
                for k, n in enumerate(ranked):               # the full candidate set, as the app now logs it
                    db.add(BatchCandidate(batch_id=batch, name=n, ranker_rank=k, score=m.affinity(n)[0] or 0.0))
                db.add(RequestTrace(trace_id=f"sim-{sid}-{r}", session_id=sid, batch_id=batch, source="generate",
                                    request_json="{}", stages_json="{}", total_s=0.0, llm_status="n/a",
                                    n_candidates=len(ranked)))
                shown.update(names)
                new_likes, new_rejects = SS.react(names, members, cond, rng)
                for n in new_likes:
                    like(n)
                for n in new_rejects:
                    reject(n)
                likes += new_likes
                rejects += new_rejects
                db.commit()


# --------------------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------------------

def render(result: dict, split: str, expl: dict | None, simulated: bool) -> str:
    per = result["per_session"]
    st = result["stats"]
    L = ["# Replay of logged sessions\n"]
    if simulated:
        L.append("**These are synthetic sessions generated to check the harness; they say nothing about real users.**\n")
    L.append(f"Split: `{split}`. {len(per)} sessions with at least one eligible batch of {st['sessions']}; "
             f"{st['batches_eligible']} of {st['batches_total']} batches eligible "
             f"({st['skipped_cold_start']} skipped for no taste signal yet, {st['skipped_no_contrast']} for no liked-and-rejected pair); "
             f"{st['labelled_impressions']} labelled impressions.\n")
    if len(per) < 20:
        L.append(f"> Only {len(per)} sessions: intervals below are wide and rankings between close methods are not reliable.\n")
    methods = sorted({m for v in per.values() for m in v}, key=lambda m: -statistics.fmean(v[m] for v in per.values() if m in v))
    L += ["Mean within-batch AUC of liked over rejected names (0.5 = chance); 95% t-interval over sessions "
          "(close to nominal coverage but slightly liberal below about 25 sessions, see REPLAY_CALIBRATION.md).\n",
          "| Method | AUC | 95% interval | vs deployed (paired) |", "|---|---|---|---|"]
    ref = DEPLOYED
    for m in methods:
        vals = [v[m] for v in per.values() if m in v]
        mu, lo, hi = t_interval(vals)
        lo, hi = max(0.0, lo), min(1.0, hi)          # an AUC cannot leave [0, 1]; the t-interval can with few sessions
        diff = ""
        if m != ref and ref in methods:
            pairs = [v[m] - v[ref] for v in per.values() if m in v and ref in v]
            if pairs:
                d, dlo, dhi = t_interval(pairs)
                diff = f"{d:+.3f} ({dlo:+.3f} to {dhi:+.3f})"
        L.append(f"| {m} | {mu:.3f} | {lo:.3f} to {hi:.3f} | {diff} |")
    L.append("")
    if expl:
        lo, hi = expl["lift_ci_95"]
        ci = f"95% interval {lo:+.1%} to {hi:+.1%}" if lo == lo else "interval unavailable (too few sessions)"
        L += ["### Does the ranker's order matter? (randomized exploration slots)\n",
              f"Like rate of the ranker's own pick in a slot: {expl['exploit_like_rate']:.1%} (n={expl['exploit_n']}); "
              f"of a randomly drawn lower-ranked candidate in a slot: {expl['explore_like_rate']:.1%} (n={expl['explore_n']}). "
              f"Lift {expl['lift']:+.1%}, {ci} (percentile bootstrap over {expl['sessions']} sessions; "
              "this interval is too narrow below about 25 sessions).\n"]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", help="database URL (default: the app's DATABASE_URL)")
    ap.add_argument("--split", choices=["dev", "test", "all"], default="all")
    ap.add_argument("--simulate", type=int, metavar="N", help="first generate N synthetic sessions into --db")
    ap.add_argument("--out", help="also write the report to this file")
    args = ap.parse_args()

    from sqlmodel import create_engine

    import run_eval as R

    import db as app_db

    engine = create_engine(args.db) if args.db else app_db.engine
    world = R.World()
    if args.simulate:
        if not args.db:
            sys.exit("--simulate writes sessions; pass a scratch --db (e.g. sqlite:///replay_demo.db), not the app database")
        simulate(world, engine, args.simulate)
    sessions = [s for s in load_sessions(engine) if args.split == "all" or split_of(s.session_id) == args.split]
    if not sessions:
        sys.exit("No logged sessions with impressions found.")
    result = evaluate(sessions, build_rankers(world))
    text = render(result, args.split, exploration_summary(exploration_rows(engine, {s.session_id for s in sessions})), simulated=bool(args.simulate))
    print(text)
    if args.out:
        Path(args.out).write_text(text)


if __name__ == "__main__":
    main()
