"""Refinement agent: scripted tool calls via FunctionModel (no real LLM)."""
import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from app import SmartNameRequest
from refine import refine_agent, run_refine
from tests.test_candidates import _deps


def _script(*steps):
    """Model that emits each (tool, args) in turn, then a final text reply."""
    state = {"i": 0}

    def fn(messages, info):
        i = state["i"]
        state["i"] += 1
        if i < len(steps):
            tool, args = steps[i]
            return ModelResponse(parts=[ToolCallPart(tool, args)])
        return ModelResponse(parts=[TextPart("ok")])

    return FunctionModel(fn)


def _base(**kw):
    return SmartNameRequest(gender="girl", **kw)


async def _run(model, base, msg="hi"):
    with refine_agent.override(model=model):
        return await run_refine(msg, _deps(liked=["Lucy"]), base)


async def test_only_tool_produced_names_become_cards():
    model = _script(
        ("search_names", {"starting_letter": "L"}),
        ("present_names", {"names": ["Luna", "Bogusia", "Emma"]}),   # Emma wasn't an "L" result
    )
    out = await _run(model, _base())
    names = [c.name for c in out.candidates]
    assert "Luna" in names and "Bogusia" not in names and "Emma" not in names


async def test_agent_cannot_loosen_base_constraints():
    model = _script(
        ("search_names", {"starting_letter": "L"}),
        ("present_names", {"names": ["Luna", "Lila", "Lucy", "Lola", "Leah"]}),
    )
    out = await _run(model, _base(names_to_avoid=["Luna", "Lucy"]))
    names = [c.name for c in out.candidates]
    assert "Luna" not in names and "Lucy" not in names and names


async def test_falls_back_to_last_search_when_present_skipped():
    out = await _run(_script(("search_names", {"starting_letter": "L"})), _base())
    assert out.candidates and all(c.name[0] == "L" for c in out.candidates)


async def test_check_name_rejects_violations_and_accepts_valid():
    model = _script(("check_name", {"name": "Hannah"}), ("check_name", {"name": "Lucy"}))
    out = await _run(model, _base(starting_letter="L"))
    assert [c.name for c in out.candidates] == ["Lucy"]


async def test_no_matches_gives_no_cards():
    out = await _run(_script(("search_names", {"starting_letter": "Q"})), _base())
    assert out.candidates == []
