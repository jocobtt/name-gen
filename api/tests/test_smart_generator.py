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

    # Patch the local binding in app.py (from agents import run_smart_pipeline)
    monkeypatch.setattr(
        app_module,
        "run_smart_pipeline",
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
        "run_smart_pipeline",
        AsyncMock(side_effect=RuntimeError("LLM unavailable")),
    )

    r = await client.post("/smart_generator_stream", json={"gender": "girl"})
    assert r.status_code == 200
    events = _collect_sse(r.text)

    error_events = [e for e in events if e.get("type") == "error"]
    assert error_events, "No error event in SSE stream"
    assert "LLM unavailable" in error_events[0]["message"]
