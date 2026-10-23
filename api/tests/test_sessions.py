import pytest


async def test_create_session(client):
    r = await client.post("/sessions")
    assert r.status_code == 200
    data = r.json()
    assert "session_id" in data
    assert len(data["session_id"]) == 36  # UUID format


async def test_liked_names_empty_for_new_session(client):
    r = await client.post("/sessions")
    sid = r.json()["session_id"]

    r = await client.get(f"/sessions/{sid}/liked-names")
    assert r.status_code == 200
    assert r.json() == {"liked_names": []}


async def test_like_and_retrieve_name(client):
    r = await client.post("/sessions")
    sid = r.json()["session_id"]

    r = await client.post(f"/sessions/{sid}/liked-names/Emma")
    assert r.json() == {"ok": True}

    r = await client.get(f"/sessions/{sid}/liked-names")
    assert r.json()["liked_names"] == ["Emma"]


async def test_unlike_name(client):
    r = await client.post("/sessions")
    sid = r.json()["session_id"]

    await client.post(f"/sessions/{sid}/liked-names/Emma")
    r = await client.delete(f"/sessions/{sid}/liked-names/Emma")
    assert r.json() == {"ok": True}

    r = await client.get(f"/sessions/{sid}/liked-names")
    assert r.json()["liked_names"] == []


async def test_duplicate_like_is_deduplicated(client):
    r = await client.post("/sessions")
    sid = r.json()["session_id"]

    await client.post(f"/sessions/{sid}/liked-names/Emma")
    await client.post(f"/sessions/{sid}/liked-names/Emma")

    r = await client.get(f"/sessions/{sid}/liked-names")
    assert r.json()["liked_names"].count("Emma") == 1


async def test_shown_names_and_taste_endpoints(client):
    from agents import NameCandidate

    await client.post("/sessions/s9/liked-names/Eleanor")
    await client.post("/sessions/s9/liked-names/Josephine")

    import app as app_module
    from sqlmodel import Session
    from db import save_pool_entries
    eng = app_module.db_engine
    with Session(eng) as s:
        c = NameCandidate(name="Clara", meaning="bright", origin="latin", uniqueness=0.4,
                          nickname="Clara", score=0.8, why_this_name="x")
        save_pool_entries(s, "s9", [c], shown=True)
        save_pool_entries(s, "s9", [c.model_copy(update={"name": "Hidden"})], shown=False)

    shown = (await client.get("/sessions/s9/shown-names")).json()["shown"]
    assert [n["name"] for n in shown] == ["Clara"]            # unshown pool entries stay private

    taste = (await client.get("/sessions/s9/taste")).json()
    assert taste["liked_count"] == 2 and taste["rejected_count"] == 0
    assert taste["summary"] is None or taste["summary"].startswith("You tend to like")


async def test_users_own_avoid_list_is_persisted(client, monkeypatch):
    import app as app_module
    from unittest.mock import AsyncMock
    from tests.test_smart_generator import _fake_output

    monkeypatch.setattr(app_module, "run_fast_pipeline", AsyncMock(return_value=_fake_output()))
    await client.post("/smart_generator_stream",
                      json={"gender": "girl", "session_id": "s10", "names_to_avoid": ["Karen"]})
    await client.post("/sessions/s10/rejected-names/Brittany")
    prefs = (await client.get("/sessions/s10/preferences")).json()["preferences"]
    assert prefs["names_to_avoid"] == ["Karen"]               # own list only — not rejected/shown
