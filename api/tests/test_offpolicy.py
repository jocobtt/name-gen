"""Off-policy estimator: checked against synthetic logs where the true value of every policy is known."""
import random
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlmodel import Session

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import offpolicy as OP  # noqa: E402
from exploration import select_with_exploration  # noqa: E402

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_inclusion_probabilities_match_the_selection_rule_by_simulation():
    n, m, eps = 5, 10, 0.3
    cands = [{"name": f"N{i}"} for i in range(n + m)]
    hits = {i: 0 for i in range(n + m)}
    reps = 20000
    for seed in range(reps):
        picked, _ = select_with_exploration(cands, n, eps, random.Random(seed))
        for p in picked:
            hits[int(p["name"][1:])] += 1
    q_top, q_rest = OP.inclusion_probs(eps, n, m)
    assert hits[0] / reps == pytest.approx(q_top, abs=0.012)
    assert hits[n + 3] / reps == pytest.approx(q_rest, abs=0.012)
    assert OP.inclusion_probs(0.0, n, m) == (1.0, 0.0)


def synthetic(rng, n_sessions, eps, n=5, m=10):
    """Sessions whose names each have a hidden like probability; the app's ranker is noisy, B's is better."""
    batches, events, sex, truth = [], {}, {}, {"app": [], "good": [], "bad": []}
    rankers_scores = {}
    for s in range(n_sessions):
        sid = f"s{s}"
        t = T0 + timedelta(minutes=10 * s)
        events[sid] = [(t, 0, "like", "seed")]
        sex[sid] = "F"
        for b in range(3):
            t += timedelta(minutes=1)
            true_p = {f"{sid}b{b}n{k}": rng.random() for k in range(n + m)}
            names = list(true_p)
            app_score = {a: true_p[a] + rng.gauss(0, 0.5) for a in names}      # noisy app ranker
            order = sorted(names, key=lambda a: -app_score[a])
            picked, _ = select_with_exploration([{"name": a, "score": app_score[a]} for a in order], n, eps, rng)
            shown = [p["name"] for p in picked]
            batches.append(OP.LoggedBatch(sid, t, eps, n, shown, [(a, app_score[a]) for a in order]))
            for a in shown:
                t += timedelta(seconds=1)
                events[sid].append((t, len(events[sid]), "like" if rng.random() < true_p[a] else "reject", a))
            for label, sc in (("app", app_score), ("good", {a: true_p[a] + rng.gauss(0, 0.05) for a in names}),
                              ("bad", {a: -true_p[a] for a in names})):
                top = sorted(names, key=lambda a: -sc[a])[:n]
                truth[label].append(statistics.fmean(true_p[a] for a in top))
                rankers_scores.setdefault(label, {}).update(sc)
    return batches, events, sex, truth, rankers_scores


def test_ips_recovers_the_true_value_of_other_rankers():
    est = {"good": [], "bad": [], "app": []}
    true = {"good": [], "bad": [], "app": []}
    for seed in range(40):
        rng = random.Random(seed)
        batches, events, sex, truth, scores = synthetic(rng, 40, eps=0.3)
        rankers = {lab: (lambda likes, rejects, s, names, sc=scores[lab]: {a: sc[a] for a in names}) for lab in ("good", "bad")}
        out = OP.evaluate(batches, events, sex, rankers, max_weight=1000)
        for lab, key in (("good", "good"), ("bad", "bad"), ("app", "app's own order")):
            est[lab].append(statistics.fmean(v[key] for v in out["per_session"].values()))
            true[lab].append(statistics.fmean(truth[lab]))
    for lab in est:
        assert statistics.fmean(est[lab]) == pytest.approx(statistics.fmean(true[lab]), abs=0.03), lab
    assert statistics.fmean(est["good"]) > statistics.fmean(est["app"]) > statistics.fmean(est["bad"])


def test_without_exploration_only_the_apps_own_choice_is_judgeable():
    rng = random.Random(1)
    batches, events, sex, _t, scores = synthetic(rng, 10, eps=0.0)
    good = lambda likes, rejects, s, names: {a: scores["good"][a] for a in names}             # noqa: E731
    out = OP.evaluate(batches, events, sex, {"good": good})
    assert out["stats"]["unsupported"] > 0 and out["stats"]["used"] < out["stats"]["batches"]
    same = OP.evaluate(batches, events, sex, {"same": lambda l, r, s, names: {a: 0 for a in names}})   # ties -> app order
    assert same["stats"]["unsupported"] == 0 and same["stats"]["used"] == same["stats"]["batches"]


def test_candidate_set_is_persisted_and_loadable(sqlite_engine):
    from db import UserSession, log_impressions, log_trace
    from tests.test_impressions import cand
    from tracing import Trace

    with Session(sqlite_engine) as db:
        db.add(UserSession(id="s1"))
        db.commit()
        batch = log_impressions(db, "s1", [cand("Ella", 0.9), cand("Mia", 0.8)], "generate", "v", "cfg")
        t = Trace(source="generate", epsilon=0.2, n_candidates=3,
                  slots=[{"name": "Ella", "ranker_rank": 0}, {"name": "Mia", "ranker_rank": 1}],
                  candidates=[{"name": "Ella", "score": 0.9}, {"name": "Mia", "score": 0.8}, {"name": "Zoe", "score": 0.7}])
        log_trace(db, "s1", batch, t, "cfg")
    batches, _e, _s = OP.load_batches(sqlite_engine)
    assert len(batches) == 1 and batches[0].epsilon == 0.2 and batches[0].n == 2
    assert [c[0] for c in batches[0].candidates] == ["Ella", "Mia", "Zoe"]


def test_report_warns_when_nobody_liked_anything_and_keeps_intervals_in_range():
    out = {"per_session": {"a": {"app's own order": 0.0, "x": 0.0}, "b": {"app's own order": 0.0, "x": 0.0}},
           "stats": {"batches": 4, "used": 4, "unsupported": 0, "cold_start": 0, "clipped": 0, "weights": 20, "liked_shown": 0}}
    text = OP.render(out, "all")
    assert "No shown name was liked" in text
    out2 = {"per_session": {s: {"app's own order": v, "x": v} for s, v in zip("abcd", (0.0, 0.1, 1.0, 0.95))},
            "stats": {**out["stats"], "liked_shown": 3}}
    assert "-0." not in OP.render(out2, "all").split("| Policy")[1].split("\n")[2].split("|")[3]      # interval clamped at 0
