"""Replay harness and trace report: the pure logic, with hand-built sessions."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlmodel import Session

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import replay as RP  # noqa: E402
import trace_report as TR  # noqa: E402
from db import FeedbackEvent, ImpressionMeta, NameImpression, SessionPreferences, UserSession  # noqa: E402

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
    assert per[RP.DEPLOYED] == 1.0                # the shipped order put the liked names first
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



def _slot(sid, explored, outcome, eps=0.1):
    return {"session_id": sid, "explored": explored, "epsilon": eps, "outcome": outcome}


def test_exploration_summary_compares_randomised_slots_only():
    rows = []
    for i in range(20):                                   # 20 sessions, each with 5 exploit and 5 explore slots
        rows += [_slot(f"s{i}", False, "liked" if j < 3 else "ignored") for j in range(5)]
        rows += [_slot(f"s{i}", True, "liked" if j < 1 else "ignored") for j in range(5)]
    rows += [_slot("x", False, "liked", eps=0.0)] * 500       # epsilon=0 batches excluded
    s = RP.exploration_summary(rows)
    assert s["exploit_n"] == 100 and s["explore_n"] == 100 and s["sessions"] == 20
    assert s["lift"] == pytest.approx(0.4)
    lo, hi = s["lift_ci_95"]
    assert lo <= s["lift"] <= hi
    assert RP.exploration_summary([_slot("a", False, "liked")]) is None          # nothing explored
    assert RP.exploration_summary([_slot("a", True, "liked")]) is None           # nothing to compare against


def test_exploration_interval_accounts_for_slots_sharing_a_session():
    """Slots from one parent move together, so the honest interval is wider than the one that treats
    every slot as independent."""
    import math
    rows = []
    for i in range(12):        # half the parents like only the ranker's picks, half only the random ones
        favours_ranker = i % 2 == 0
        rows += [_slot(f"s{i}", False, "liked" if favours_ranker else "ignored") for _ in range(8)]
        rows += [_slot(f"s{i}", True, "ignored" if favours_ranker else "liked") for _ in range(8)]
    s = RP.exploration_summary(rows)
    p1, p0, n1, n0 = s["exploit_like_rate"], s["explore_like_rate"], s["exploit_n"], s["explore_n"]
    naive = 1.96 * math.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0)
    lo, hi = s["lift_ci_95"]
    assert s["lift"] == pytest.approx(0.0)
    assert (hi - lo) / 2 > naive * 1.5                    # independent-slots interval would be badly overconfident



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
        db.add(FeedbackEvent(session_id="s1", action="like", name="Max", created_at=at(9)))
        db.commit()
    logs = RP.load_sessions(sqlite_engine)
    assert len(logs) == 1 and logs[0].sex == "M"
    assert [e[2:] for e in logs[0].events] == [("like", "Leo"), ("like", "Max")]
    assert logs[0].batches[0].names == [("Max", 0, .5)]
    assert RP.exploration_rows(sqlite_engine) == [{"session_id": "s1", "explored": True, "epsilon": .1, "outcome": "liked"}]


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



def _seed_two_sessions(db):
    for sid in ("a", "b"):
        db.add(UserSession(id=sid))
    db.commit()
    for sid, name in (("a", "Max"), ("b", "Leo")):
        db.add(NameImpression(session_id=sid, batch_id=f"b-{sid}", name=name, rank=0, score=.5, score_breakdown_json="{}",
                              source="generate", ranker_version="v", n_likes=0, n_rejects=0, shown_at=at(5)))
        db.add(ImpressionMeta(batch_id=f"b-{sid}", name=name, explored=sid == "a", propensity=.1, epsilon=.1, ranker_rank=7))
    db.commit()


def test_exploration_rows_can_be_restricted_to_one_split(sqlite_engine):
    with Session(sqlite_engine) as db:
        _seed_two_sessions(db)
        db.add(FeedbackEvent(session_id="a", action="like", name="Max", created_at=at(8)))
        db.commit()
    assert len(RP.exploration_rows(sqlite_engine)) == 2
    assert RP.exploration_rows(sqlite_engine, {"a"}) == [{"session_id": "a", "explored": True, "epsilon": .1, "outcome": "liked"}]
    assert RP.exploration_rows(sqlite_engine, set()) == []


def test_outcome_is_the_first_reaction_so_a_later_unlike_does_not_rewrite_it(sqlite_engine):
    """Replay and the exploration summary share one definition of outcome."""
    with Session(sqlite_engine) as db:
        _seed_two_sessions(db)
        db.add(FeedbackEvent(session_id="a", action="like", name="Max", created_at=at(8)))
        db.add(FeedbackEvent(session_id="a", action="unlike", name="Max", created_at=at(9)))
        db.add(FeedbackEvent(session_id="b", action="reject", name="Leo", created_at=at(8)))
        db.add(FeedbackEvent(session_id="b", action="like", name="Leo", created_at=at(9)))     # changed mind later
        db.commit()
    by_session = {r["session_id"]: r["outcome"] for r in RP.exploration_rows(sqlite_engine)}
    assert by_session == {"a": "liked", "b": "rejected"}




def test_trace_summary_counts_outright_failures_separately_from_fallbacks():
    rows = [trow("ok")] * 6 + [trow("fallback", err="RuntimeError: slow")] \
        + [trow("error", err="ValueError: No names satisfy all of your constraints", stages={"search": .2})] * 2 \
        + [trow("error", source="refine", err="APIConnectionError: refused", stages={})]
    s = TR.summarize(rows)
    assert s["n"] == 10 and s["failed_n"] == 3 and s["llm_n"] == 7 and s["fallback_n"] == 1
    assert s["failed_by_source"] == {"generate": 2, "refine": 1}
    text = TR.render(s)
    assert "failed outright" in text and "No names satisfy" in text and "3 of 10" in text


def test_alerts_fire_only_when_the_rate_is_confidently_above_the_limit():
    def rows(n_ok, n_fb):
        return [{"source": "generate", "llm_status": "ok", "llm_error": "", "stages": {}, "total_s": 1, "config_id": "c", "llm_model": "m"}] * n_ok + \
               [{"source": "generate", "llm_status": "fallback", "llm_error": "e", "stages": {}, "total_s": 1, "config_id": "c", "llm_model": "m"}] * n_fb

    assert TR.check(TR.summarize(rows(95, 5)), 0.10, None) == []          # 5% observed, limit 10%
    assert TR.check(TR.summarize(rows(3, 2)), 0.10, None) == []           # 40% observed but only 5 requests
    assert TR.check(TR.summarize(rows(60, 40)), 0.10, None)               # 40% of 100: confidently above
    assert TR.check(TR.summarize(rows(95, 5)), None, None) == []          # no limits set, never alerts
