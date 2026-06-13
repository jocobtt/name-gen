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
