"""Replay harness and trace report: the pure logic, with hand-built sessions."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlmodel import Session

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import replay as RP  # noqa: E402
import trace_report as TR  # noqa: E402
from db import FeedbackEvent, ImpressionMeta, LikedName, NameImpression, RejectedName, SessionPreferences, UserSession  # noqa: E402

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def at(s: int) -> datetime:
    return T0 + timedelta(seconds=s)


def ev(s: int, action: str, name: str, i: int = 0):
    return (at(s), i, action, name)


# ---- state reconstruction ------------------------------------------------------------------------

def test_state_replays_undo_and_ignores_the_future():
    events = [ev(1, "like", "Emma"), ev(2, "like", "Mia"), ev(3, "unlike", "Emma"), ev(4, "reject", "Zoe"),
              ev(5, "unreject", "Zoe"), ev(6, "reject", "Ava"), ev(99, "like", "Future")]
    likes, rejects = RP.state_at(events, at(10))
    assert likes == ["Mia"] and rejects == ["Ava"]              # Emma undone, Zoe un-rejected, Future not yet
    assert RP.state_at(events, at(2)) == (["Emma"], [])         # strictly before the batch time
    assert RP.state_at(list(reversed(events)), at(10)) == (["Mia"], ["Ava"])   # order of rows doesn't matter


def test_reactions_are_the_first_like_or_reject_after_the_batch():
    events = [ev(1, "like", "Old"), ev(10, "like", "Ella"), ev(11, "reject", "Ella"), ev(12, "reject", "Zoe"),
              ev(13, "reject_reason", "Zoe"), ev(14, "rate", "Mia")]
    assert RP.reactions_after(events, at(10)) == {"Ella": "liked", "Zoe": "rejected"}


def test_pairwise_auc_counts_ties_as_half():
    assert RP.pairwise_auc({"a": 3, "b": 2, "c": 1}, {"a"}, {"b", "c"}) == 1.0
    assert RP.pairwise_auc({"a": 1, "b": 2}, {"a"}, {"b"}) == 0.0
    assert RP.pairwise_auc({"a": 1, "b": 1}, {"a"}, {"b"}) == 0.5


def test_split_is_stable_and_roughly_balanced():
    assert RP.split_of("abc") == RP.split_of("abc")
    halves = [RP.split_of(f"s{i}") for i in range(400)]
    assert 160 < halves.count("dev") < 240


# ---- evaluation -----------------------------------------------------------------------------------

def session(sid="s", sex="F"):
    """Seed like at t=1; batch at t=10 shows A..D with logged scores; user likes A,B and rejects C,D."""
    s = RP.SessionLog(sid, sex)
    s.events = [ev(1, "like", "Seed"), ev(11, "like", "A"), ev(12, "like", "B"), ev(13, "reject", "C"), ev(14, "reject", "D")]
    s.batches = [RP.Batch("b1", at(10), [("A", 0, .9), ("B", 1, .8), ("C", 2, .7), ("D", 3, .6)])]
    return s


def oracle(likes, rejects, sex, names):
    return {n: 1.0 if n in "AB" else 0.0 for n in names}


def anti(likes, rejects, sex, names):
    return {n: 0.0 if n in "AB" else 1.0 for n in names}


def test_evaluate_scores_rankers_against_what_the_user_did():
    out = RP.evaluate([session()], {"oracle": oracle, "anti": anti})
    per = out["per_session"]["s"]
    assert per["oracle"] == 1.0 and per["anti"] == 0.0
    assert per["as shown (logged score)"] == 1.0                # the shipped order put the liked names first
    assert out["stats"]["batches_eligible"] == 1 and out["stats"]["labelled_impressions"] == 4


def test_rankers_only_see_the_state_before_the_batch():
    seen = {}

    def spy(likes, rejects, sex, names):
        seen["likes"], seen["rejects"] = list(likes), list(rejects)
        return {n: 0.0 for n in names}

    RP.evaluate([session()], {"spy": spy})
    assert seen == {"likes": ["Seed"], "rejects": []}           # A, B, C, D reactions are not leaked in


def test_cold_start_and_no_contrast_batches_are_skipped_not_scored():
    cold = session("cold")
    cold.events = cold.events[1:]                                # no taste signal before the batch
    flat = session("flat")
    flat.events = [ev(1, "like", "Seed"), ev(11, "like", "A")]  # nothing rejected: no pair to compare
    out = RP.evaluate([cold, flat], {"oracle": oracle})
    assert out["per_session"] == {}
    assert out["stats"]["skipped_cold_start"] == 1 and out["stats"]["skipped_no_contrast"] == 1


def test_bootstrap_interval_brackets_the_mean():
    mean, lo, hi = RP.bootstrap_ci([0.5, 0.6, 0.7, 0.8, 0.9, 0.55, 0.65])
    assert lo <= mean <= hi and lo < hi


def test_exploration_summary_compares_randomised_slots_only():
    rows = ([{"explored": False, "epsilon": 0.1, "outcome": "liked"}] * 60 + [{"explored": False, "epsilon": 0.1, "outcome": "ignored"}] * 40
            + [{"explored": True, "epsilon": 0.1, "outcome": "liked"}] * 20 + [{"explored": True, "epsilon": 0.1, "outcome": "ignored"}] * 80
            + [{"explored": False, "epsilon": 0.0, "outcome": "liked"}] * 500)      # epsilon=0 batches excluded
    s = RP.exploration_summary(rows)
    assert s["exploit_n"] == 100 and s["explore_n"] == 100
    assert s["lift"] == pytest.approx(0.4) and s["lift_half_width_95"] > 0
    assert RP.exploration_summary([{"explored": False, "epsilon": 0.1, "outcome": "liked"}]) is None


def test_load_sessions_reads_events_batches_and_gender_from_the_database(sqlite_engine):
    import json
    with Session(sqlite_engine) as db:
        db.add(UserSession(id="s1"))
        db.commit()
        db.add(SessionPreferences(session_id="s1", preferences_json=json.dumps({"gender": "boy"})))
        db.commit()
        db.add(FeedbackEvent(session_id="s1", action="like", name="Leo", created_at=at(1)))
        db.add(NameImpression(session_id="s1", batch_id="b", name="Max", rank=0, score=.5, score_breakdown_json="{}",
                              source="generate", ranker_version="v", n_likes=1, n_rejects=0, shown_at=at(5)))
        db.add(ImpressionMeta(batch_id="b", name="Max", explored=True, propensity=.02, epsilon=.1, ranker_rank=8))
        db.add(LikedName(session_id="s1", name="Max"))
        db.add(RejectedName(session_id="s1", name="Zed"))
        db.commit()
    logs = RP.load_sessions(sqlite_engine)
    assert len(logs) == 1 and logs[0].sex == "M"
    assert [e[2:] for e in logs[0].events] == [("like", "Leo")]
    assert logs[0].batches[0].names == [("Max", 0, .5)]
    rows = RP.exploration_rows(sqlite_engine)
    assert rows == [{"explored": True, "epsilon": .1, "outcome": "liked"}]


# ---- trace report ---------------------------------------------------------------------------------

def trow(status, model="gemma4", err="", stages=None, source="generate"):
    return {"source": source, "llm_status": status, "llm_error": err, "stages": stages or {"search": .1, "synthesis": 30.0},
            "total_s": 30.1, "config_id": "c", "llm_model": model}


def test_trace_summary_reports_fallback_rate_by_model_and_error():
    rows = [trow("ok")] * 9 + [trow("fallback", err="RuntimeError: boom")] + [trow("ok", model="qwen3")] * 5 \
        + [trow("n/a", source="pool", stages={"pool_pop": .01})]
    s = TR.summarize(rows)
    assert s["n"] == 16 and s["llm_n"] == 15 and s["fallback_n"] == 1
    assert s["by_model"] == {"gemma4": (10, 1), "qwen3": (5, 0)}
    assert s["errors"] == [("RuntimeError: boom", 1)]
    lo, hi = s["fallback_ci"]
    assert 0 < lo < 1 / 15 < hi < 1
    assert "gemma4: 10 runs, 1 fallbacks" in TR.render(s)


def test_wilson_interval_is_sane_at_the_extremes():
    assert TR.wilson(0, 0) == (0.0, 1.0)
    lo, hi = TR.wilson(0, 20)
    assert lo == 0.0 and 0 < hi < 0.2
    lo, hi = TR.wilson(20, 20)
    assert hi == 1.0 and lo > 0.8


def test_exploration_rows_can_be_restricted_to_one_split(sqlite_engine):
    with Session(sqlite_engine) as db:
        for sid in ("a", "b"):
            db.add(UserSession(id=sid))
        db.commit()
        for sid, name in (("a", "Max"), ("b", "Leo")):
            db.add(NameImpression(session_id=sid, batch_id=f"b-{sid}", name=name, rank=0, score=.5, score_breakdown_json="{}",
                                  source="generate", ranker_version="v", n_likes=0, n_rejects=0, shown_at=at(5)))
            db.add(ImpressionMeta(batch_id=f"b-{sid}", name=name, explored=sid == "a", propensity=.1, epsilon=.1, ranker_rank=7))
        db.add(LikedName(session_id="a", name="Max"))
        db.commit()
    assert len(RP.exploration_rows(sqlite_engine)) == 2
    only_a = RP.exploration_rows(sqlite_engine, {"a"})
    assert only_a == [{"explored": True, "epsilon": .1, "outcome": "liked"}]
    assert RP.exploration_rows(sqlite_engine, set()) == []
