"""The whole loop through the real HTTP endpoints: serve -> trace -> user reacts -> replay reads it back.

Unit tests cover each piece; these check the pieces agree with each other on a real database, in
particular that timestamps written by different endpoints order correctly for the replay.
"""
import json
import sys
from pathlib import Path

from sqlmodel import Session, select

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import replay as RP  # noqa: E402
import agents  # noqa: E402
import app as app_module  # noqa: E402
from db import BatchCandidate, ImpressionMeta, RequestTrace, RunConfig, save_pool_entries  # noqa: E402
from tests.test_candidates import FakeDataset, FakeVectors  # noqa: E402
from tests.test_impressions import cand  # noqa: E402


def names(rows):
    return [r.name for r in rows]


async def _serve_and_react(client, sqlite_engine):
    sid = (await client.post("/sessions")).json()["session_id"]
    await client.post(f"/sessions/{sid}/liked-names/Seed")            # taste signal before the batch
    with Session(sqlite_engine) as db:
        save_pool_entries(db, sid, [cand(n, 0.9 - i / 10) for i, n in enumerate(["Ella", "Mia", "Zoe", "Ava"])])
    served = (await client.post("/next_names", json={"session_id": sid, "gender": "girl", "count": 4})).json()
    assert [c["name"] for c in served["results"]] == ["Ella", "Mia", "Zoe", "Ava"]
    await client.post(f"/sessions/{sid}/liked-names/Ella")
    await client.post(f"/sessions/{sid}/liked-names/Mia")
    await client.post(f"/sessions/{sid}/rejected-names/Zoe", params={"reason": "too_common"})
    await client.post(f"/sessions/{sid}/rejected-names/Ava")
    return sid


async def test_served_batch_is_traced_with_selection_metadata(client, sqlite_engine):
    await _serve_and_react(client, sqlite_engine)
    with Session(sqlite_engine) as db:
        trace = db.exec(select(RequestTrace)).one()
        meta = db.exec(select(ImpressionMeta).order_by(ImpressionMeta.ranker_rank)).all()
    assert trace.source == "pool" and trace.llm_status == "n/a"
    assert names(meta) == ["Ella", "Mia", "Zoe", "Ava"]
    assert all(not m.explored and m.propensity == 1.0 for m in meta)          # pool order, no exploration


async def test_replay_sees_the_state_before_the_batch_and_the_reactions_after_it(client, sqlite_engine):
    sid = await _serve_and_react(client, sqlite_engine)
    sessions = RP.load_sessions(sqlite_engine)
    assert [s.session_id for s in sessions] == [sid]

    seen = {}

    def oracle(likes, rejects, sex, names_):
        seen["state"] = (list(likes), list(rejects))
        return {n: 1.0 if n in ("Ella", "Mia") else 0.0 for n in names_}

    def anti(likes, rejects, sex, names_):
        return {n: 0.0 if n in ("Ella", "Mia") else 1.0 for n in names_}

    out = RP.evaluate(sessions, {"oracle": oracle, "anti": anti})
    per = out["per_session"][sid]
    assert out["stats"]["batches_eligible"] == 1 and out["stats"]["labelled_impressions"] == 4
    assert per["oracle"] == 1.0 and per["anti"] == 0.0
    assert seen["state"] == (["Seed"], [])        # reactions made after the batch are not leaked into the model
    assert per["as shown (logged score)"] == 1.0   # the served order put the liked names first


async def test_undo_through_the_api_changes_replay_state_but_not_history(client, sqlite_engine):
    sid = (await client.post("/sessions")).json()["session_id"]
    await client.post(f"/sessions/{sid}/liked-names/Seed")
    await client.delete(f"/sessions/{sid}/liked-names/Seed")                # changed their mind
    await client.post(f"/sessions/{sid}/liked-names/Real")
    log = RP.load_sessions(sqlite_engine)
    assert log == []                                                       # no batches yet: nothing to replay
    from db import FeedbackEvent
    with Session(sqlite_engine) as db:
        actions = [(e.action, e.name) for e in db.exec(select(FeedbackEvent).order_by(FeedbackEvent.id)).all()]
    assert actions == [("like", "Seed"), ("unlike", "Seed"), ("like", "Real")]    # history kept
    events = [(e.created_at, e.id, e.action, e.name) for e in _events(sqlite_engine)]
    import datetime as dt
    assert RP.state_at(events, dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) + dt.timedelta(minutes=1)) == (["Real"], [])


def _events(engine):
    from db import FeedbackEvent
    with Session(engine) as db:
        return db.exec(select(FeedbackEvent)).all()


async def test_generate_endpoint_survives_an_llm_failure_and_records_why(client, sqlite_engine, monkeypatch):
    """The user still gets valid names when the LLM step fails, and the trace says it fell back."""
    async def boom(*a, **k):
        raise RuntimeError("ollama unreachable")

    monkeypatch.setattr(agents.synthesis_agent, "run", boom)
    monkeypatch.setattr(app_module, "_name_dataset", FakeDataset())
    monkeypatch.setattr(app_module, "_vector_search", FakeVectors())
    monkeypatch.setenv("USE_FAST_PIPELINE", "true")

    sid = (await client.post("/sessions")).json()["session_id"]
    r = await client.post("/smart_generator_stream",
                          json={"gender": "girl", "starting_letter": "L", "session_id": sid})
    events = [json.loads(line[5:]) for line in r.text.splitlines() if line.startswith("data:")]
    results = [e for e in events if e["type"] == "result"]
    assert results, [e for e in events if e["type"] == "error"]
    shown = [c["name"] for c in results[0]["data"]["candidates"]]
    assert shown and all(n.startswith("L") for n in shown)                 # constraint held without the LLM

    with Session(sqlite_engine) as db:
        trace = db.exec(select(RequestTrace)).one()
        cfg = db.get(RunConfig, trace.config_id)
        meta = names(db.exec(select(ImpressionMeta)).all())
        pool = names(db.exec(select(BatchCandidate).order_by(BatchCandidate.ranker_rank)).all())
    assert set(meta) <= set(pool) and len(pool) >= len(meta)            # the full candidate set is logged for off-policy use
    assert trace.source == "generate" and trace.llm_status == "fallback"
    assert "ollama unreachable" in trace.llm_error and {"preferences", "search"} <= set(json.loads(trace.stages_json))
    assert cfg is not None and "ranker" in json.loads(cfg.config_json)     # traces tie back to the build
    assert meta == shown
    blob = trace.request_json
    assert "Rivera" not in blob and json.loads(blob)["gender"] == "girl"


async def test_analytics_failure_never_breaks_serving(client, sqlite_engine, monkeypatch):
    """If computing the build fingerprint (or any logging) blows up, the user still gets their names."""
    def broken():
        raise RuntimeError("fingerprint failed")

    monkeypatch.setattr(app_module, "current_config", broken)
    sid = (await client.post("/sessions")).json()["session_id"]
    with Session(sqlite_engine) as db:
        save_pool_entries(db, sid, [cand(n, 0.9 - i / 10) for i, n in enumerate(["Ella", "Mia", "Zoe"])])
    r = await client.post("/next_names", json={"session_id": sid, "gender": "girl", "count": 3})
    assert r.status_code == 200 and [c["name"] for c in r.json()["results"]] == ["Ella", "Mia", "Zoe"]


async def test_failed_generation_is_traced_with_its_reason(client, sqlite_engine, monkeypatch):
    """Failures are the most important thing to see in traces; they used to leave no record."""
    monkeypatch.setattr(app_module, "_name_dataset", FakeDataset())
    monkeypatch.setattr(app_module, "_vector_search", FakeVectors())
    sid = (await client.post("/sessions")).json()["session_id"]
    r = await client.post("/smart_generator_stream",
                          json={"gender": "girl", "starting_letter": "Q", "session_id": sid})   # no Q names exist
    events = [json.loads(line[5:]) for line in r.text.splitlines() if line.startswith("data:")]
    assert any(e["type"] == "error" for e in events) and not any(e["type"] == "result" for e in events)

    with Session(sqlite_engine) as db:
        trace = db.exec(select(RequestTrace)).one()
    assert trace.source == "generate" and trace.llm_status == "error"
    assert "No names satisfy" in trace.llm_error and trace.batch_id.startswith("failed-")
    assert "stages_json" in trace.model_dump() and {"preferences", "search"} <= set(json.loads(trace.stages_json))
