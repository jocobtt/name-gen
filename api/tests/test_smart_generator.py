import json
import pytest
from unittest.mock import AsyncMock, MagicMock


def _fake_output():
    from agents import RankedNamesOutput, NameCandidate, ScoreBreakdown

    def _c(name):
        return NameCandidate(
            name=name, meaning="Test", origin="latin", uniqueness=0.7,
            nickname=name[:3], score=0.85,
            score_breakdown=ScoreBreakdown(trend=0.9, length=0.8, letter=0.8, style=0.8),
            why_this_name=f"{name} scored 0.85 — rising trend",
        )

    return RankedNamesOutput(candidates=[_c("Aurora"), _c("Luna"), _c("Iris")])


def _collect_sse(response_text: str) -> list[dict]:
    events = []
    for line in response_text.splitlines():
        if line.startswith("data: "):
            events.append(json.loads(line[6:]))
    return events


async def test_smart_generator_stream_returns_candidates(client, monkeypatch):
    import app as app_module

    # Patch the local binding in app.py (fast pipeline is the default path)
    monkeypatch.setattr(
        app_module,
        "run_fast_pipeline",
        AsyncMock(return_value=_fake_output()),
    )

    r = await client.post("/smart_generator_stream", json={"gender": "girl"})
    assert r.status_code == 200
    events = _collect_sse(r.text)

    result_events = [e for e in events if e.get("type") == "result"]
    assert result_events, "No result event in SSE stream"
    candidates = result_events[0]["data"]["candidates"]
    assert len(candidates) == 3
    assert candidates[0]["name"] == "Aurora"


async def test_smart_generator_stream_error_on_failure(client, monkeypatch):
    import app as app_module

    monkeypatch.setattr(
        app_module,
        "run_fast_pipeline",
        AsyncMock(side_effect=RuntimeError("LLM unavailable")),
    )

    r = await client.post("/smart_generator_stream", json={"gender": "girl"})
    assert r.status_code == 200
    events = _collect_sse(r.text)

    error_events = [e for e in events if e.get("type") == "error"]
    assert error_events, "No error event in SSE stream"
    assert "LLM unavailable" in error_events[0]["message"]


async def test_unknown_session_id_does_not_500(client, monkeypatch):
    """A browser can hold a session id this DB has never seen; the FK must not break generation."""
    import app as app_module

    monkeypatch.setattr(app_module, "run_fast_pipeline", AsyncMock(return_value=_fake_output()))
    r = await client.post("/smart_generator_stream", json={"gender": "girl", "session_id": "never-seen-before"})
    assert r.status_code == 200
    events = _collect_sse(r.text)
    assert any(e.get("type") == "result" for e in events), events

    prefs = await client.get("/sessions/never-seen-before/preferences")
    assert prefs.json()["preferences"]["gender"] == "girl"


async def test_later_rounds_exclude_names_already_shown(client, monkeypatch):
    """Round 2 must be told to avoid everything shown in round 1 (and liked/rejected names)."""
    import app as app_module

    mock = AsyncMock(return_value=_fake_output())          # shows Aurora, Luna, Iris
    monkeypatch.setattr(app_module, "run_fast_pipeline", mock)
    body = {"gender": "girl", "session_id": "s-repeat"}

    def stream_calls():
        # the background refill also calls the pipeline, but without a session_id on its request
        return [c.args[0] for c in mock.call_args_list if c.args[0].session_id == "s-repeat"]

    await client.post("/smart_generator_stream", json=body)
    first_avoid = set(stream_calls()[-1].names_to_avoid or [])
    assert not {"Aurora", "Luna", "Iris"} & first_avoid       # nothing shown yet

    await client.post("/smart_generator_stream", json=body)
    second_avoid = set(stream_calls()[-1].names_to_avoid or [])
    assert {"Aurora", "Luna", "Iris"} <= second_avoid


async def test_shown_flag_flips_for_already_pooled_names(sqlite_engine):
    from sqlmodel import Session
    import db as dbm

    out = _fake_output()
    with Session(sqlite_engine) as s:
        dbm.get_or_create_session(s, "s1")
        dbm.save_pool_entries(s, "s1", out.candidates)                 # pooled, not yet shown
        assert dbm.get_shown_names(s, "s1") == []
        dbm.save_pool_entries(s, "s1", out.candidates, shown=True)     # now displayed
        assert sorted(dbm.get_shown_names(s, "s1")) == ["Aurora", "Iris", "Luna"]
