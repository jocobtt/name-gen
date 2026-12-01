"""Conversational refinement agent.

The user chats ("more like Eleanor but shorter", "I love Clara, no to Mabel") and the
agent steers the same constraint-checked, preference-ranked search the fast pipeline
uses. Guarantees enforced in code, not by the prompt:

* Base constraints (siblings, last name, avoid/rejected lists, real-name floor) can never
  be loosened by the agent — it may only override starting letter, length and styles.
* A name reaches the user only via `present_names`, which accepts only names that came
  out of a tool and re-validates them against the base constraints.
"""

from __future__ import annotations

import dataclasses
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from pydantic import BaseModel
from pydantic_ai import Agent, RunContext
from pydantic_ai.settings import ModelSettings

from constraints import count_syllables
from agents import (
    family_background,
    NameCandidate,
    NameGenDeps,
    _candidate_from_scored,
    _make_model,
    _make_pref_model,
    build_constraints,
    load_preferences,
    precompute_candidates,
)

_MAX_PRESENTED = 5
_log = logging.getLogger(__name__)

# Real names that are also ordinary sentence-opening words; ignored only at the start of a sentence.
_SENTENCE_START_WORDS = {"will", "may", "hope", "mark", "pat", "art", "bill", "don", "rich", "frank",
                         "dawn", "summer", "autumn"}
_NAME_LIKE = re.compile(r"(?<![A-Za-z'])([A-Z][a-z]{2,14})(?![A-Za-z'])")
_UNGROUNDED_MIN_USES = 1000     # same floor as the "is a real name" constraint


@dataclass
class RefineState:
    deps: NameGenDeps
    base_request: Any                        # SmartNameRequest: saved family parameters
    found: dict[str, dict] = field(default_factory=dict)   # lower name -> scored dict
    presented: list[str] = field(default_factory=list)
    last_results: list[str] = field(default_factory=list)   # names from the latest search/check
    shown: set[str] = field(default_factory=set)             # lower-cased names already displayed


class RefineResult(BaseModel):
    reply: str
    candidates: list[NameCandidate]


_SYSTEM_PROMPT = """\
You help a parent refine baby name suggestions through conversation. You have tools \
backed by real name data and a model of this parent's taste.

Rules:
- Never mention or suggest a name you did not get from a tool result. Do not invent names.
- Only state facts that appear in tool results (syllables, origin, trend). Do not claim \
a name is shorter, rarer, etc. unless the numbers show it.
- Put EVERY preference from the parent's message into search_names arguments, including \
"shorter" (length="short") and "starting with Z" (starting_letter="Z").
- To find names, call search_names. Translate the request into its arguments: \
"more like X" -> similar_to=[X]; "shorter" -> length="short"; "starting with L" -> \
starting_letter="L"; "less trendy"/"more classic" -> styles=["classic"].
- If the parent names a specific name ("what about Clara?"), call check_name on it.
- If the parent says they like or reject a name, call record_feedback so the app learns.
- Finish by calling present_names with the 1-5 best names to show (only names a tool \
returned), then reply in 1-3 short sentences saying why they fit. Do not list every name \
in prose — the app shows them as cards.
- If a tool says a name violates a constraint, tell the parent plainly and why.
- If search_names finds nothing, say which constraint is the problem and suggest relaxing it.\
"""

refine_agent: Agent[RefineState, str] = Agent(
    _make_model(),
    output_type=str,
    deps_type=RefineState,
    system_prompt=_SYSTEM_PROMPT,
    retries=2,
    model_settings=ModelSettings(temperature=0.3),
)


def _summary(c: dict) -> dict:
    return {
        "name": c["name"], "score": c["score"], "origin": c["origin"], "trend": c["trend"],
        "syllables": count_syllables(c["name"]), "letters": len(c["name"]),
        "resembles_liked": c.get("nearest_liked", []),
    }


@refine_agent.tool
async def search_names(
    ctx: RunContext[RefineState],
    similar_to: list[str] = [],
    starting_letter: str = "",
    length: str = "",
    styles: list[str] = [],
    origin: str = "",
    n: int = 8,
) -> list[dict]:
    """Search for valid names that fit this family's saved constraints, ranked by taste.

    Siblings, last name and avoid/rejected lists always apply; you cannot change them.

    Args:
        similar_to: Names to resemble ("more like Eleanor"). Boosts names near them.
        starting_letter: Single letter, or "" to use the family's saved setting.
        length: "short", "medium" or "long", or "" for the saved setting.
        styles: Any of classic, traditional, modern, unique, short_and_punchy.
            Empty uses the saved styles.
        origin: A heritage such as "Irish" or "Japanese", or "" for the saved background.
        n: How many names to return (1-12).

    Returns:
        Names with score, origin, popularity trend and which liked names they resemble.
    """
    st = ctx.deps
    await st.deps.emit("Searching names", ", ".join(similar_to) or "refining")
    req = st.base_request.model_copy(update={
        k: v for k, v in {
            "starting_letter": starting_letter.strip()[:1] or None,
            "length": length or None,
            "styles": styles or None,
        }.items() if v
    })
    constraints = build_constraints(req, st.deps)
    constraints.exclude |= st.shown   # searches return new names; check_name can still re-show one

    deps = st.deps
    if similar_to:
        # Treat the mentioned names as temporary likes so ranking leans toward them
        deps = dataclasses.replace(
            st.deps,
            _liked_names=list(dict.fromkeys(st.deps._liked_names + similar_to)),
        )
        deps.pref_model = _make_pref_model(deps, deps._liked_names, st.deps._rejected_names)

    cands = await precompute_candidates(
        deps,
        constraints,
        cultural_background=origin or family_background(req.background1, req.background2),
        preferred_length=req.length,
        preferred_letter=req.starting_letter,
        styles=req.styles,
        n_candidates=min(max(n, 1), 12),
        sample_size=100,
    )
    for c in cands:
        st.found[c["name"].lower()] = c
    st.last_results = [c["name"] for c in cands]
    return [_summary(c) for c in cands]


@refine_agent.tool
async def check_name(ctx: RunContext[RefineState], name: str) -> dict:
    """Check one specific name against the family's constraints and taste.

    Use when the parent asks about a particular name. If valid, it can then be presented.

    Returns:
        valid flag, reasons it fails (if any), and score/origin/trend when valid.
    """
    st = ctx.deps
    await st.deps.emit("Checking name", name)
    constraints = build_constraints(st.base_request, st.deps)
    problems = constraints.violations(name)
    if problems:
        return {"name": name, "valid": False, "problems": problems}

    # Score it through the same path as search results
    scored = await precompute_candidates(
        st.deps, constraints, n_candidates=1, sample_size=0, only=[name.title()]
    )
    if not scored:
        return {"name": name, "valid": False, "problems": ["could not be scored"]}
    st.found[name.lower()] = scored[0]
    st.last_results = [scored[0]["name"]]
    return {"valid": True, **_summary(scored[0])}


@refine_agent.tool
async def record_feedback(ctx: RunContext[RefineState], name: str, verdict: str) -> str:
    """Record that the parent likes or rejects a name so future rankings learn from it.

    Args:
        name: The name they reacted to.
        verdict: "like" or "reject".
    """
    st = ctx.deps
    d = st.deps
    if not d.session_id or d.db_session is None:
        return "No session — feedback not saved."
    from db import add_liked_name, add_rejected_name, get_or_create_session
    get_or_create_session(d.db_session, d.session_id)
    name = name.strip().title()
    if verdict == "like":
        add_liked_name(d.db_session, d.session_id, name)
    elif verdict == "reject":
        add_rejected_name(d.db_session, d.session_id, name)
    else:
        return "verdict must be 'like' or 'reject'"
    await d.emit("Saved feedback", f"{verdict}: {name}")
    await load_preferences(d)   # refit the taste model with the new example
    return f"Saved: {verdict} {name}"


@refine_agent.tool
async def present_names(ctx: RunContext[RefineState], names: list[str]) -> str:
    """Choose the final 1-5 names to show the parent as cards.

    Only names returned by search_names or validated by check_name are accepted.
    """
    st = ctx.deps
    constraints = build_constraints(st.base_request, st.deps)
    accepted: list[str] = []
    rejected: list[str] = []
    for name in names:
        key = name.lower()
        if key in st.found and not constraints.violations(name):
            if key not in (p.lower() for p in accepted):
                accepted.append(st.found[key]["name"])
        else:
            rejected.append(name)
    st.presented = accepted[:_MAX_PRESENTED]
    if rejected:
        return f"Presented {st.presented}. Not accepted (not from a tool result or invalid): {rejected}"
    return f"Presented {st.presented}."


def _history_text(history: list[dict]) -> str:
    lines = [f"{'Parent' if m.get('role') == 'user' else 'You'}: {m.get('content', '')}"
             for m in history[-6:]]
    return "Conversation so far:\n" + "\n".join(lines) + "\n\n" if lines else ""


def ungrounded_names(reply: str, allowed_text: list[str], allowed_names: set[str],
                     known: Any) -> list[str]:
    """Real names the reply mentions that no tool returned and the parent never mentioned.

    Cards are already gated in code; this closes the same gap for the prose, so the model cannot
    *recommend* a name in text that it was not allowed to show. `known(name)` returns usage count.
    """
    allowed = {w.lower() for t in allowed_text for w in re.findall(r"[A-Za-z']+", t or "")} | allowed_names
    out: list[str] = []
    for m in _NAME_LIKE.finditer(reply):
        word = m.group(1)
        low = word.lower()
        if low in allowed or word in out:
            continue
        before = reply[: m.start()].rstrip()
        if (not before or before[-1] in ".!?:\n") and low in _SENTENCE_START_WORDS:
            continue
        if known(word) >= _UNGROUNDED_MIN_USES:
            out.append(word)
    return out


def _fallback_reply(cards: list[NameCandidate]) -> str:
    if not cards:
        return ("I couldn't find names that fit those constraints. Try relaxing the starting letter, "
                "length or style.")
    return "Here are " + ("a name" if len(cards) == 1 else f"{len(cards)} names") + \
        " that fit your constraints and taste: " + ", ".join(c.name for c in cards) + "."


async def run_refine(
    message: str,
    deps: NameGenDeps,
    base_request: Any,
    history: Optional[list[dict]] = None,
    shown: Optional[list[str]] = None,
) -> RefineResult:
    await deps.emit("Loading preference profile")
    await load_preferences(deps)
    state = RefineState(
        deps=deps, base_request=base_request, shown={n.lower() for n in (shown or [])}
    )

    result = await refine_agent.run(f"{_history_text(history or [])}Parent: {message}", deps=state)

    # Final guard: whatever the agent says, only validated tool-produced names become cards
    constraints = build_constraints(base_request, deps)
    # If the model never called present_names, show what its latest search/check returned
    chosen = state.presented or state.last_results[:_MAX_PRESENTED]
    cards = [
        _candidate_from_scored(state.found[n.lower()])
        for n in chosen
        if n.lower() in state.found and not constraints.violations(n)
    ]
    reply = result.output.strip()

    # The same rule for the prose: a name the model mentions must have come from a tool (or the parent)
    data = deps.dataset
    stray = ungrounded_names(
        reply,
        [message, *(m.get("content", "") for m in (history or [])), *(shown or []), *deps._liked_names,
         *deps._rejected_names, getattr(base_request, "last_name", "") or "",
         *(getattr(base_request, "siblings", None) or []), *(getattr(base_request, "names_to_avoid", None) or [])],
        set(state.found),
        lambda n: max(data.known_count(n, "F"), data.known_count(n, "M")),
    )
    if stray:
        _log.warning("refine reply mentioned ungrounded names %s; replaced with a templated reply", stray)
        reply = _fallback_reply(cards)
    return RefineResult(reply=reply, candidates=cards)
