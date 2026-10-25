from sqlmodel import Session, select

import versioning
from db import FeedbackEvent, RunConfig


def _events(engine):
    with Session(engine) as db:
        return [(e.action, e.name, e.reason, e.value) for e in db.exec(select(FeedbackEvent).order_by(FeedbackEvent.id)).all()]


async def test_undo_keeps_history(client, sqlite_engine):
    sid = (await client.post("/sessions")).json()["session_id"]
    await client.post(f"/sessions/{sid}/liked-names/Emma")
    await client.delete(f"/sessions/{sid}/liked-names/Emma")
    assert (await client.get(f"/sessions/{sid}/liked-names")).json()["liked_names"] == []   # state is gone...
    assert _events(sqlite_engine) == [("like", "Emma", None, None), ("unlike", "Emma", None, None)]   # ...history isn't


async def test_reject_reason_is_recorded_and_validated(client, sqlite_engine):
    sid = (await client.post("/sessions")).json()["session_id"]
    assert (await client.post(f"/sessions/{sid}/rejected-names/Brad?reason=too_common")).status_code == 200
    assert (await client.post(f"/sessions/{sid}/rejected-names/Kyle")).status_code == 200
    assert (await client.post(f"/sessions/{sid}/rejected-names/Chad?reason=banana")).status_code == 422
    assert _events(sqlite_engine) == [("reject", "Brad", "too_common", None), ("reject", "Kyle", None, None)]
    assert (await client.get(f"/sessions/{sid}/rejected-names")).json()["rejected_names"] == ["Brad", "Kyle"]


async def test_rating_bounds(client, sqlite_engine):
    sid = (await client.post("/sessions")).json()["session_id"]
    assert (await client.post(f"/sessions/{sid}/rating?score=4")).status_code == 200
    assert (await client.post(f"/sessions/{sid}/rating?score=6")).status_code == 422
    assert _events(sqlite_engine) == [("rate", None, None, 4)]


def test_config_id_tracks_prompts_and_model(monkeypatch):
    versioning.current_config.cache_clear()
    base_id, details = versioning.current_config()
    assert {"ranker", "prompts", "llm_model", "embedding_model", "history_data", "app"} <= set(details)

    versioning.current_config.cache_clear()
    monkeypatch.setenv("LLM_MODEL", "some-other-model")
    other_id, _ = versioning.current_config()
    assert other_id != base_id

    versioning.current_config.cache_clear()
    monkeypatch.setattr(versioning, "_prompt_texts", lambda: ["a changed prompt"])
    assert versioning.current_config()[1]["prompts"] != details["prompts"]
    versioning.current_config.cache_clear()


async def test_impressions_carry_config_id(client, sqlite_engine):
    from agents import NameCandidate
    from db import save_pool_entries, impression_outcomes
    sid = (await client.post("/sessions")).json()["session_id"]
    with Session(sqlite_engine) as db:
        save_pool_entries(db, sid, [NameCandidate(name=n, meaning="m", origin="o", uniqueness=.5, nickname="n",
                                                  score=.8, why_this_name="w") for n in ("Ella", "Mia", "Zoe")])
    await client.post("/next_names", json={"session_id": sid, "gender": "girl", "count": 3})
    with Session(sqlite_engine) as db:
        rows = impression_outcomes(db)
        cfg = db.exec(select(RunConfig)).all()
    assert rows and all(r["config_id"] == versioning.current_config()[0] for r in rows)
    assert len(cfg) == 1 and cfg[0].config_id == rows[0]["config_id"]


async def test_reason_after_click_is_its_own_event(client, sqlite_engine):
    sid = (await client.post("/sessions")).json()["session_id"]
    await client.post(f"/sessions/{sid}/rejected-names/Brad")                       # the click
    await client.post(f"/sessions/{sid}/rejected-names/Brad?reason=dislike_sound")  # the chip, a moment later
    assert _events(sqlite_engine) == [("reject", "Brad", None, None), ("reject_reason", "Brad", "dislike_sound", None)]
    assert (await client.get(f"/sessions/{sid}/rejected-names")).json()["rejected_names"] == ["Brad"]
