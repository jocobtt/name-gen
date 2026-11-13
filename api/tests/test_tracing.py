"""Request tracing and logged exploration."""
import json
import random
from types import SimpleNamespace

import pytest
from sqlmodel import Session, select

import agents
import app as app_module
from agents import run_fast_pipeline
from db import ImpressionMeta, RequestTrace, UserSession, impression_outcomes, log_impressions, log_trace
from exploration import MAX_EPSILON, configured_epsilon, select_with_exploration
from tests.test_candidates import _deps
from tests.test_impressions import cand
from tracing import Trace, summarize_request


def ranked(n=15):
    return [{"name": f"N{i}", "score": 1 - i / 100} for i in range(n)]


# ---- exploration -------------------------------------------------------------------------------

def test_epsilon_zero_is_exactly_the_rankers_top_n():
    picked, slots = select_with_exploration(ranked(), 5, 0.0, random.Random(1))
    assert [p["name"] for p in picked] == [f"N{i}" for i in range(5)]
    assert all(not s["explored"] and s["propensity"] == 1.0 and s["displaced"] is None for s in slots)


def test_substitutes_come_only_from_the_validated_candidates_and_never_duplicate():
    cands = ranked()
    for seed in range(200):
        picked, slots = select_with_exploration(cands, 5, 0.3, random.Random(seed))
        names = [p["name"] for p in picked]
        assert len(names) == len(set(names)) == 5
        assert set(names) <= {c["name"] for c in cands}          # exploration can't invent a name
        for s, p in zip(slots, picked):
            assert s["name"] == p["name"]
            if s["explored"]:
                assert s["ranker_rank"] >= 5 and s["displaced"] in {f"N{i}" for i in range(5)}


def test_explored_fraction_matches_epsilon_and_propensities_are_valid():
    explored = total = 0
    for seed in range(1500):
        _, slots = select_with_exploration(ranked(), 5, 0.2, random.Random(seed))
        explored += sum(s["explored"] for s in slots)
        total += len(slots)
        assert all(0 < s["propensity"] <= 1 for s in slots)
    assert explored / total == pytest.approx(0.2, abs=0.02)


def test_epsilon_is_capped_and_needs_spare_candidates():
    _, slots = select_with_exploration(ranked(), 5, 5.0, random.Random(0))
    assert all(abs(s["propensity"] - (1 - MAX_EPSILON)) < 1e-9 or s["explored"] for s in slots)
    picked, slots = select_with_exploration(ranked(5), 5, 0.3, random.Random(0))     # nothing to swap in
    assert [p["name"] for p in picked] == [f"N{i}" for i in range(5)] and not any(s["explored"] for s in slots)


def test_configured_epsilon_defaults_off_and_tolerates_garbage(monkeypatch):
    monkeypatch.delenv("EXPLORE_EPSILON", raising=False)
    assert configured_epsilon() == 0.0
    monkeypatch.setenv("EXPLORE_EPSILON", "banana")
    assert configured_epsilon() == 0.0
    monkeypatch.setenv("EXPLORE_EPSILON", "0.1")
    assert configured_epsilon() == 0.1
    monkeypatch.setenv("EXPLORE_EPSILON", "9")
    assert configured_epsilon() == MAX_EPSILON


# ---- trace -------------------------------------------------------------------------------------

def test_request_summary_has_shape_but_no_names():
    req = SimpleNamespace(gender="Girl", length="short", starting_letter="L", styles=["classic"],
                          siblings=["Mia", "Ava"], names_to_avoid=["Luna"], last_name="Rivera",
                          background1="Irish", background2=None)
    summary = summarize_request(req)
    blob = json.dumps(summary)
    assert summary["n_siblings"] == 2 and summary["has_last_name"] and summary["has_heritage"]
    assert not any(n in blob for n in ("Mia", "Ava", "Luna", "Rivera", "Irish"))


def test_stage_timer_accumulates():
    t = Trace()
    with t.stage("a"):
        pass
    with t.stage("a"):
        pass
    assert set(t.stages) == {"a"} and t.total() >= 0


# ---- pipeline records its trace -----------------------------------------------------------------

def _req(**kw):
    return SimpleNamespace(gender="girl", length=None, starting_letter="L", styles=[], last_name=None,
                           siblings=[], names_to_avoid=[], background1=None, background2=None, **kw)


async def test_fast_pipeline_trace_marks_llm_failure_as_fallback(monkeypatch):
    async def boom(*a, **k):
        raise RuntimeError("ollama unreachable")

    monkeypatch.setattr(agents.synthesis_agent, "run", boom)
    deps = _deps(liked=["Lucy"])
    out = await run_fast_pipeline(_req(), deps, n=3)
    t = deps.trace
    assert out.candidates                                    # the user still gets valid names
    assert t.llm_status == "fallback" and "ollama unreachable" in t.llm_error
    assert {"preferences", "search"} <= set(t.stages) and t.n_candidates >= 3
    assert [s["name"] for s in t.slots] == [c.name for c in out.candidates]


async def test_fast_pipeline_records_llm_ok(monkeypatch):
    async def fine(prompt):
        return SimpleNamespace(output=agents.BlurbsOutput(blurbs=[]))

    monkeypatch.setattr(agents.synthesis_agent, "run", fine)
    deps = _deps(liked=["Lucy"])
    await run_fast_pipeline(_req(), deps, n=3)
    assert deps.trace.llm_status == "ok" and "synthesis" in deps.trace.stages


async def test_exploration_only_shows_valid_names_and_is_logged(monkeypatch):
    async def fine(prompt):
        return SimpleNamespace(output=agents.BlurbsOutput(blurbs=[]))

    monkeypatch.setattr(agents.synthesis_agent, "run", fine)
    monkeypatch.setenv("EXPLORE_EPSILON", "0.3")
    for _ in range(15):
        deps = _deps(liked=["Lucy"])
        out = await run_fast_pipeline(_req(), deps, n=3)
        assert all(c.name[0] == "L" for c in out.candidates)        # the hard letter constraint holds
        assert deps.trace.epsilon == 0.3


# ---- persistence ---------------------------------------------------------------------------------

def test_trace_is_persisted_and_joins_to_impressions(sqlite_engine):
    with Session(sqlite_engine) as db:
        db.add(UserSession(id="s1"))
        db.commit()
        batch = log_impressions(db, "s1", [cand("Ella", 0.9), cand("Mia", 0.8)], "generate", "v-test", "cfg1")
        t = Trace(source="generate", request={"gender": "girl"}, llm_status="fallback", llm_error="x" * 500,
                  epsilon=0.1, n_candidates=15,
                  slots=[{"name": "Ella", "explored": False, "propensity": 0.9, "ranker_rank": 0},
                         {"name": "Mia", "explored": True, "propensity": 0.01, "ranker_rank": 9, "displaced": "Zoe"}])
        t.stages = {"search": 0.1, "synthesis": 30.0}
        log_trace(db, "s1", batch, t, "cfg1")

        tr = db.exec(select(RequestTrace)).one()
        meta = {m.name: m for m in db.exec(select(ImpressionMeta)).all()}
        outcomes = impression_outcomes(db)

    assert tr.batch_id == batch and tr.llm_status == "fallback" and len(tr.llm_error) == 300
    assert tr.total_s == pytest.approx(30.1) and json.loads(tr.stages_json)["synthesis"] == 30.0
    assert meta["Mia"].explored and meta["Mia"].ranker_rank == 9 and not meta["Ella"].explored
    assert {r["batch_id"] for r in outcomes} == {tr.batch_id}


def test_log_trace_never_raises_even_for_an_unknown_session(sqlite_engine):
    with Session(sqlite_engine) as db:
        log_trace(db, "no-such-session", "b", Trace(slots=[{"name": "X"}]))     # FK violation is swallowed
        assert db.exec(select(RequestTrace)).all() == []


def test_log_shown_fills_in_slots_for_non_explored_sources(sqlite_engine):
    with Session(sqlite_engine) as db:
        db.add(UserSession(id="s1"))
        db.commit()
        app_module._log_shown(db, "s1", [cand("Ella", 0.9), cand("Mia", 0.8)], "pool")
        meta = db.exec(select(ImpressionMeta).order_by(ImpressionMeta.ranker_rank)).all()
        trace = db.exec(select(RequestTrace)).one()
    assert [(m.name, m.explored, m.propensity) for m in meta] == [("Ella", False, 1.0), ("Mia", False, 1.0)]
    assert trace.source == "pool"


async def test_llm_error_text_is_capped(monkeypatch):
    """Exceptions can echo model output; only a short fragment is kept."""
    async def boom(*a, **k):
        raise RuntimeError("secret-looking " + "x" * 5000)

    monkeypatch.setattr(agents.synthesis_agent, "run", boom)
    deps = _deps(liked=["Lucy"])
    await run_fast_pipeline(_req(), deps, n=3)
    assert deps.trace.llm_error.startswith("RuntimeError: ") and len(deps.trace.llm_error) <= len("RuntimeError: ") + 120


# ---- ReAct pipeline ---------------------------------------------------------------------------------

async def _react(monkeypatch, extraction_fails: bool):
    monkeypatch.setenv("USE_FAST_PIPELINE", "false")

    async def research(prompt, deps=None):
        return SimpleNamespace(output="".join(f"CANDIDATE {i}\nName: L{n}\nScore: 0.5\n" for i, n in enumerate(["ucy", "ila", "ena"], 1)))

    async def extract(prompt):
        if extraction_fails:
            raise ValueError("bad json " + "x" * 500)
        return SimpleNamespace(output=agents.RankedNamesOutput.model_construct(candidates=[]))

    monkeypatch.setattr(agents.research_agent, "run", research)
    monkeypatch.setattr(agents.extraction_agent, "run", extract)
    deps = _deps(liked=["Lucy"])
    out = await app_module._run_pipeline(app_module.SmartNameRequest(gender="girl", starting_letter="L"), deps)
    return deps.trace, out


async def test_react_pipeline_records_stages_and_ok(monkeypatch):
    t, out = await _react(monkeypatch, extraction_fails=False)
    assert {"research", "extraction", "validation"} <= set(t.stages)
    assert t.llm_status == "ok" and t.request["gender"] == "girl"
    assert t.n_candidates == len(out.candidates) and out.candidates       # constraint backfill still gives names


async def test_react_extraction_failure_is_traced_as_fallback(monkeypatch):
    t, out = await _react(monkeypatch, extraction_fails=True)
    assert t.llm_status == "fallback" and t.llm_error.startswith("ValueError: ")
    assert len(t.llm_error) <= len("ValueError: ") + 120 and "research" in t.stages and "extraction" in t.stages
