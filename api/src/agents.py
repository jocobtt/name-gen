"""
Pydantic AI agents for baby name generation.

Three agents:
- basic_name_agent: fast single-shot generation, no tools, no deps → BasicNameOutput
- research_agent: ReAct-style agent with 6 tools → plaintext research report (str)
- extraction_agent: no tools, converts research report → RankedNamesOutput

Two-phase pipeline (run_smart_pipeline):
  research_agent (tools + text output) → extraction_agent (JSON output)

This two-phase design allows local models (e.g. gemma4) to handle the tool-calling
ReAct loop without also needing to produce complex structured JSON in the same context.

Adding more tools: use @research_agent.tool (see existing tools as examples).
"""

from __future__ import annotations

import asyncio
import pathlib
import pickle
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Optional

import math
import os

import httpx
import numpy as np
from openai import AsyncOpenAI
from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings

from exploration import configured_epsilon, select_with_exploration
from tracing import Trace, summarize_request

if TYPE_CHECKING:
    from name_dataset import NameDataset
    from vector_search import VectorSearchService


_TRAIN_DIR = pathlib.Path(__file__).parent / "train"
_markov_cache: dict[str, Any] = {}


def _load_markov(pkl: str) -> Any:
    if pkl not in _markov_cache:
        with open(_TRAIN_DIR / pkl, "rb") as f:
            _markov_cache[pkl] = pickle.load(f)
    return _markov_cache[pkl]


def _count_syllables(name: str) -> int:
    return max(1, len(re.findall(r"[aeiouAEIOU]+", name)))


class OllamaChatModel(OpenAIChatModel):
    """OpenAI-compatible chat model that never sends Ollama an assistant turn with null content.

    Ollama answers HTTP 400 "invalid message content type: <nil>" to an assistant message that has
    neither text nor tool calls (reproduced against Ollama directly; `content: ""` is accepted). A live
    run hit exactly that 400 once in 20 synthesis calls. I could not reproduce it from the agent (24
    direct runs, plus fake-server replays of empty, null, thinking-only and invalid-argument replies, none
    produced such a message), so this is a guard against the one confirmed mechanism, not a proven
    fix. It logs when it fires, and `last_request_shape` is printed on failure, so the next occurrence
    shows whether this was the cause.
    """

    last_request_shape: str = ""

    async def _map_messages(self, messages, model_request_parameters):  # type: ignore[no-untyped-def]
        mapped = await super()._map_messages(messages, model_request_parameters)
        for m in mapped:
            if m.get("role") == "assistant" and m.get("content") is None and not m.get("tool_calls"):
                m["content"] = ""     # type: ignore[typeddict-item]
                print("[agents] replaced null assistant content with '' (Ollama rejects null)", flush=True)
        self.last_request_shape = ",".join(
            f"{m.get('role')}{'(tools)' if m.get('tool_calls') else ''}{'(null)' if m.get('content') is None else ''}"
            for m in mapped)
        return mapped


def _make_model() -> OpenAIChatModel:
    model_name = os.getenv("LLM_MODEL", "gemma4:latest")
    base_url = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434/v1")
    # Short connect timeout so an unreachable Ollama fails in seconds, not minutes; long read
    # timeout because local models can take a while to answer.
    client = AsyncOpenAI(
        base_url=base_url, api_key="ollama", max_retries=0,
        timeout=httpx.Timeout(180.0, connect=5.0),
    )
    return OllamaChatModel(model_name, provider=OpenAIProvider(openai_client=client))


# ---------------------------------------------------------------------------
# Output models
# ---------------------------------------------------------------------------

class BasicNameOutput(BaseModel):
    name: str
    meaning: str
    origin: str
    uniqueness: float = Field(ge=0.0, le=1.0, description="0 = very common, 1 = very rare")


class ScoreBreakdown(BaseModel):
    trend: float = Field(ge=0.0, le=1.0)
    length: float = Field(ge=0.0, le=1.0)
    letter: float = Field(ge=0.0, le=1.0)
    style: float = Field(ge=0.0, le=1.0)
    affinity: float = Field(default=0.0, ge=0.0, le=1.0)


class NameCandidate(BaseModel):
    name: str
    meaning: str
    origin: str
    uniqueness: float = Field(ge=0.0, le=1.0, description="0 = very common, 1 = very rare")
    nickname: str
    score: float = Field(ge=0.0, le=1.0, description="Objective score from score_name_tool")
    score_breakdown: Optional[ScoreBreakdown] = Field(
        default=None,
        description="Per-feature scores from score_name_tool — copy trend/length/letter/style/affinity values directly from the tool result"
    )
    why_this_name: str = Field(
        description="1-2 sentences grounded in tool findings (trend, clash check, score)"
    )


class RankedNamesOutput(BaseModel):
    candidates: list[NameCandidate] = Field(
        min_length=3, max_length=5, description="Top 3-5 candidates ordered best first"
    )


class PreferenceProfile(BaseModel):
    liked_count: int
    rejected_count: int
    avg_syllables: float
    preferred_trend: str
    liked_embeddings_count: int
    rejected_embeddings_count: int
    liked_names: list[str]
    rejected_names: list[str]


def _make_pref_model(deps: "NameGenDeps", liked: list[str], rejected: list[str]):
    from model_source.origin_classifier import predict_origin
    from preferences import PreferenceModel

    return PreferenceModel(
        liked, rejected,
        embed=deps.vector_search.get_embedding,
        origin=lambda n: predict_origin(n)["origin"],
        stats=deps.dataset.best_stats,
    )


def build_constraints(data: Any, deps: "NameGenDeps"):
    """Hard constraints for a request, using the dataset to verify names are real."""
    from constraints import Constraints
    from phonetics import check_clash

    return Constraints.from_request(
        data,
        rejected=set(deps._rejected_names),
        known_count=deps.dataset.known_count,
        clash_fn=check_clash,
    )


# ---------------------------------------------------------------------------
# Agent deps (injected at call time by app.py)
# ---------------------------------------------------------------------------

@dataclass
class NameGenDeps:
    vector_search: VectorSearchService
    dataset: NameDataset
    progress_queue: Optional[asyncio.Queue] = field(default=None)
    session_id: Optional[str] = field(default=None)
    db_session: Optional[Any] = field(default=None)
    _liked_embeddings: list = field(default_factory=list)    # list[np.ndarray]
    _rejected_embeddings: list = field(default_factory=list)  # list[np.ndarray]
    _liked_names: list = field(default_factory=list)          # list[str], parallel to _liked_embeddings
    _rejected_names: list = field(default_factory=list)       # list[str], parallel to _rejected_embeddings
    _reject_reasons: dict = field(default_factory=dict)       # reason -> names currently rejected for it
    _sound_rejected: list = field(default_factory=list)       # rejected with the reason "dislike the sound"
    pref_model: Optional[Any] = field(default=None)           # preferences.PreferenceModel
    trace: Trace = field(default_factory=Trace)               # per-request timings and LLM outcome

    async def emit(self, message: str, detail: str = "") -> None:
        if self.progress_queue is not None:
            await self.progress_queue.put({"type": "progress", "message": message, "detail": detail})


# ---------------------------------------------------------------------------
# System prompts
# ---------------------------------------------------------------------------

_BASIC_SYSTEM_PROMPT = (
    "You are an expert baby name consultant with deep knowledge of etymology, "
    "cultural traditions, and global naming trends. When given context about a baby, "
    "suggest one perfect name. Be creative — avoid overly common choices unless specifically requested."
)

_RESEARCH_SYSTEM_PROMPT = """\
You are an expert baby name consultant with 8 data tools. \
Use your tools step by step, then write a plaintext research report — do NOT output JSON.

Required steps:
0. Call get_preference_profile ONCE at the start. \
   Treat rejected_names like names_to_avoid. \
   If liked_count > 0, call search_similar_names for up to 3 liked names to seed candidates.
1. Seed the candidate pool: \
   If the family stated a cultural background (e.g. Irish, Arabic) or liked names share a \
   dominant origin (call classify_name_origin on a liked name to check), \
   call generate_cultural_candidates with that origin to get culturally-authentic seeds. \
   Otherwise call generate_markov_candidates for phonetically diverse seeds.
2. Call search_similar_names using a parent name or cultural style to add culturally-matched names.
3. For each top candidate (aim for 7): \
   a. Call get_name_popularity for trend direction. \
   b. Call classify_name_origin to get the grounded origin label — use this in the Origin field. \
   c. Call score_name_tool with the trend and any stated length/letter/style preferences. \
   d. If siblings are listed, call check_phonetic_clash — skip clashing names.
4. Write your report with the TOP 5 candidates ordered best first. Use EXACTLY this format:

CANDIDATE 1
Name: [name]
Meaning: [brief meaning]
Origin: [origin from classify_name_origin — do not guess]
Uniqueness: [0.00-1.00]
Nickname: [common short form or same as name]
Score: [0.00-1.00 total from score_name_tool]
Breakdown: trend=[x] length=[x] letter=[x] style=[x] affinity=[x]
Why: [1-2 sentences citing tool findings — trend, score, clash result]

CANDIDATE 2
[same format]

CANDIDATE 3
[same format]

CANDIDATE 4
[same format]

CANDIDATE 5
[same format]\
"""

_EXTRACTION_SYSTEM_PROMPT = """\
You receive a baby name research report. Extract exactly 5 name candidates and output valid JSON.

Rules:
- Find 5 candidates in the report (look for CANDIDATE 1/2/3/4/5 or similar headings).
- If fewer than 5 CANDIDATE blocks exist, extract however many are present (minimum 3).
- Copy numeric values exactly as written. If a value is missing, use 0.5.
- uniqueness and score must be floats between 0.0 and 1.0.
- score_breakdown fields (trend, length, letter, style, affinity) must all be floats 0.0–1.0.
- nickname: use the name itself if no nickname is listed.
- Output ONLY the JSON object — no explanation, no markdown.

Required JSON structure:
{
  "candidates": [
    {
      "name": "...",
      "meaning": "...",
      "origin": "...",
      "uniqueness": 0.7,
      "nickname": "...",
      "score": 0.85,
      "score_breakdown": {"trend": 0.9, "length": 0.8, "letter": 0.8, "style": 0.8, "affinity": 0.0},
      "why_this_name": "..."
    },
    { ... },
    { ... },
    { ... },
    { ... }
  ]
}\
"""


# ---------------------------------------------------------------------------
# Agents
# ---------------------------------------------------------------------------

basic_name_agent = Agent(
    _make_model(),
    output_type=BasicNameOutput,
    system_prompt=_BASIC_SYSTEM_PROMPT,
)

# Phase 1: tool-calling ReAct agent — returns a plaintext research report
research_agent: Agent[NameGenDeps, str] = Agent(
    _make_model(),
    output_type=str,
    deps_type=NameGenDeps,
    system_prompt=_RESEARCH_SYSTEM_PROMPT,
    retries=1,
)

# Phase 2: extraction agent — no tools, converts research report to structured JSON
# Low temperature for consistent JSON; non-zero so retries explore different outputs
extraction_agent: Agent[None, RankedNamesOutput] = Agent(
    _make_model(),
    output_type=RankedNamesOutput,
    system_prompt=_EXTRACTION_SYSTEM_PROMPT,
    retries=3,
    model_settings=ModelSettings(temperature=0.1),
)


# ---------------------------------------------------------------------------
# Tools — registered on smart_name_agent
# ---------------------------------------------------------------------------

@research_agent.tool
async def get_preference_profile(ctx: RunContext[NameGenDeps]) -> PreferenceProfile:
    """Retrieve the user's learned name preferences derived from their likes and dislikes.

    Call this ONCE at the very start of every request to understand what name
    characteristics this user responds to. avg_syllables tells you the typical
    length they favour. rejected_names must be excluded from the candidate pool.
    Embeddings for all liked/rejected names are cached in deps for kNN voting
    inside score_name_tool.

    Returns:
        PreferenceProfile with liked/rejected name lists, avg syllable count,
        dominant trend preference, and embedding counts.
    """
    await ctx.deps.emit("Loading preference profile")

    if not ctx.deps.session_id:
        return PreferenceProfile(
            liked_count=0, rejected_count=0, avg_syllables=0.0,
            preferred_trend="unknown", liked_embeddings_count=0,
            rejected_embeddings_count=0, liked_names=[], rejected_names=[],
        )

    from db import get_liked_names, get_rejected_names
    if ctx.deps.db_session is not None:
        liked = get_liked_names(ctx.deps.db_session, ctx.deps.session_id)
        rejected = get_rejected_names(ctx.deps.db_session, ctx.deps.session_id)
    else:
        from db import engine
        from sqlmodel import Session as _Session
        with _Session(engine) as tmp_db:
            liked = get_liked_names(tmp_db, ctx.deps.session_id)
            rejected = get_rejected_names(tmp_db, ctx.deps.session_id)

    await ctx.deps.emit("Loaded preference profile", f"{len(liked)} liked, {len(rejected)} rejected")

    # Compute and store per-name embeddings for kNN voting in score_name_tool
    liked_embs = [np.array(ctx.deps.vector_search.get_embedding(n)) for n in liked]
    rejected_embs = [np.array(ctx.deps.vector_search.get_embedding(n)) for n in rejected]
    ctx.deps._liked_embeddings = liked_embs
    ctx.deps._rejected_embeddings = rejected_embs
    ctx.deps._liked_names = list(liked)
    ctx.deps._rejected_names = list(rejected)
    ctx.deps.pref_model = _make_pref_model(ctx.deps, liked, rejected)

    if not liked:
        return PreferenceProfile(
            liked_count=0, rejected_count=len(rejected), avg_syllables=0.0,
            preferred_trend="unknown", liked_embeddings_count=0,
            rejected_embeddings_count=len(rejected_embs),
            liked_names=liked, rejected_names=rejected,
        )

    avg_syllables = sum(_count_syllables(n) for n in liked) / len(liked)

    # Derive preferred trend from liked names (try F then M for sex)
    trends = []
    for n in liked:
        result = ctx.deps.dataset.get_trend(n, "F")
        t = result.get("trend", "unknown")
        if t == "unknown":
            result = ctx.deps.dataset.get_trend(n, "M")
            t = result.get("trend", "unknown")
        trends.append(t)
    preferred_trend = Counter(trends).most_common(1)[0][0] if trends else "unknown"

    return PreferenceProfile(
        liked_count=len(liked),
        rejected_count=len(rejected),
        avg_syllables=round(avg_syllables, 2),
        preferred_trend=preferred_trend,
        liked_embeddings_count=len(liked_embs),
        rejected_embeddings_count=len(rejected_embs),
        liked_names=liked,
        rejected_names=rejected,
    )


@research_agent.tool
async def search_similar_names(
    ctx: RunContext[NameGenDeps],
    query: str,
    sex: str,
    top_k: int = 8,
) -> list[dict]:
    """Search for baby names similar in style or sound to a given query name.

    Use this to explore the name space before settling on a candidate. You can
    query using a parent's name, a cultural reference, or any seed name.

    Args:
        query: A name to search from (parent name, style reference, or candidate).
        sex: Filter by sex — "M" for male, "F" for female, "" for unfiltered.
        top_k: Number of results to return (1–15).

    Returns:
        List of similar names each with name, sex, historical count, and similarity score.
    """
    await ctx.deps.emit("Searching similar names", f"query: {query}")
    results = ctx.deps.vector_search.search(
        query, sex.upper() if sex else None, min(max(top_k, 1), 15)
    )
    return [
        {"name": r.name, "sex": r.sex, "count": r.count, "score": round(r.score, 3)}
        for r in results
    ]


@research_agent.tool
async def get_name_popularity(
    ctx: RunContext[NameGenDeps],
    name: str,
    sex: str,
) -> dict:
    """Look up historical popularity trend for a baby name.

    Use this to check if a candidate name is rising, falling, or stable in popularity.
    Also reveals peak year and lifetime usage count.

    Args:
        name: The baby name to look up.
        sex: "M" for male, "F" for female.

    Returns:
        Trend data: direction (rising/falling/stable/unknown), peak_year, peak_count,
        total_count, recent_count (last 5 recorded years).
    """
    await ctx.deps.emit("Checking popularity", f"{name}")
    return dict(ctx.deps.dataset.get_trend(name, sex))


@research_agent.tool
async def check_phonetic_clash(
    ctx: RunContext[NameGenDeps],
    name_a: str,
    name_b: str,
) -> dict:
    """Check if two names sound too similar when spoken aloud (phonetic clash detection).

    Use this when siblings are listed — a candidate that sounds like a sibling's name
    causes everyday confusion. Compares actual ARPABET phoneme sequences from CMUdict
    using edit distance and rhyme matching. Falls back to Metaphone/Jaro-Winkler for
    names not in CMUdict (e.g. foreign-origin names like Saoirse, Niamh).

    Args:
        name_a: The candidate baby name to evaluate.
        name_b: A sibling's name to compare against.

    Returns:
        Clash assessment with phonemes, phoneme_distance, rhymes flag,
        jaro_winkler score, boolean clashes verdict, and a plain-English reason.
    """
    await ctx.deps.emit("Checking phonetic clash", f"{name_a} vs {name_b}")
    from phonetics import check_clash
    return dict(check_clash(name_a, name_b))


@research_agent.tool
async def classify_name_origin(ctx: RunContext[NameGenDeps], name: str) -> dict:
    """Classify the cultural origin of a baby name using a trained fastText character n-gram model.

    Call this for every candidate to get a grounded, consistent origin label instead of
    relying on your own knowledge. The model uses phonotactic patterns (character sequences)
    to predict cultural origin. Always use the returned 'origin' string in the report's
    Origin field — do not substitute your own guess.

    Args:
        name: The candidate baby name.

    Returns:
        Dict with keys: origin (str — top predicted category), confidence (float 0-1),
        alternatives (list of {origin, confidence} dicts for runner-up categories).
    """
    await ctx.deps.emit("Classifying origin", name)
    from model_source.origin_classifier import predict_origin
    return dict(predict_origin(name))


@research_agent.tool
async def generate_markov_candidates(
    ctx: RunContext[NameGenDeps],
    gender: str,
    n: int = 5,
) -> list[str]:
    """Generate phonetically plausible baby name candidates using a Markov model trained on SSA data.

    Use this first to seed the candidate pool with diverse, real-sounding names before
    filtering via popularity and clash tools.

    Args:
        gender: "girl" or "boy" (also accepts "female"/"male"/"f"/"m").
        n: Number of candidates to return (1–10).

    Returns:
        List of title-cased candidate names.
    """
    await ctx.deps.emit("Generating Markov candidates", gender)
    pkl = (
        "female_model.pkl"
        if gender.lower() in ("girl", "female", "f")
        else "male_model.pkl"
    )
    model = _load_markov(pkl)

    results: list[str] = []
    for _ in range(min(n, 10) * 4):  # over-generate to fill deduplicated quota
        name = model.make_short_sentence(max_chars=25, test_output=False, tries=100)
        if name:
            name = name.strip().title()
            if name not in results:
                results.append(name)
        if len(results) >= min(n, 10):
            break
    return results


@research_agent.tool
async def score_name_tool(
    ctx: RunContext[NameGenDeps],
    name: str,
    trend: str,
    preferred_length: str = "",
    preferred_letter: str = "",
    styles: list[str] = [],
) -> dict:
    """Score a candidate name using statistical features.

    Call this after get_name_popularity so you can pass the trend direction in.
    Returns a total score (0–1, higher is better) plus a per-feature breakdown.
    If the user has liked names, an affinity sub-score is automatically included.

    Args:
        name: The candidate baby name.
        trend: Trend from get_name_popularity — "rising", "stable", "falling", or "unknown".
        preferred_length: "short", "medium", "long", or "" for no preference.
        preferred_letter: Single letter the name must start with, or "" for none.
        styles: Style tags from family context, e.g. ["short_and_punchy", "classic"].

    Returns:
        Dict with keys: name, scores (breakdown dict), total (float 0–1).
    """
    await ctx.deps.emit("Scoring candidate", name)
    from model_source.statistical_model import score_name

    affinity: float | None = None
    nearest_liked: list[str] = []
    if ctx.deps.pref_model is not None:
        affinity, nearest_liked = ctx.deps.pref_model.affinity(name)

    result = score_name(
        name,
        trend,
        preferred_length or None,
        preferred_letter or None,
        styles,
        affinity,
    )
    if nearest_liked:
        result["nearest_liked"] = nearest_liked
    return dict(result)


@research_agent.tool
async def generate_cultural_candidates(
    ctx: RunContext[NameGenDeps],
    origin: str,
    n: int = 5,
    temperature: float = 0.85,
) -> list[str]:
    """Generate baby name candidates conditioned on a specific cultural origin.

    Use this instead of generate_markov_candidates when you know the cultural
    context — either from classify_name_origin on liked names, or from the
    family's stated backgrounds (e.g. 'Irish', 'Arabic', 'Japanese'). The
    model learns phonotactic patterns (character sequences typical for each
    culture) so outputs sound authentically Celtic, Arabic, Nordic, etc.

    Args:
        origin: Cultural origin — one of: arabic, celtic, eastasian, germanic,
                greek, hebrew, latin, nordic, sanskrit, slavic.
        n: Number of candidate names to generate (1–10).
        temperature: Sampling temperature (0.6 = conservative, 1.0 = creative).

    Returns:
        List of title-cased candidate name strings.
    """
    await ctx.deps.emit("Generating cultural candidates", f"origin={origin}, n={n}")
    from model_source.char_model import generate_names
    return list(generate_names(origin, n=min(max(n, 1), 10), temperature=temperature))


# ---------------------------------------------------------------------------
# Regex fallback parser — runs when extraction_agent fails all retries
# ---------------------------------------------------------------------------

def _clamp(v: float) -> float:
    return max(0.0, min(1.0, v))


def _re_str(block: str, pattern: str, default: str = "") -> str:
    m = re.search(pattern, block, re.IGNORECASE)
    return m.group(1).strip() if m else default


def _re_float(block: str, pattern: str, default: float = 0.5) -> float:
    m = re.search(pattern, block, re.IGNORECASE)
    try:
        return _clamp(float(m.group(1))) if m else default
    except ValueError:
        return default


def _parse_research_report(report: str) -> RankedNamesOutput:
    """Parse the plaintext research report into RankedNamesOutput without LLM.

    The research system prompt mandates CANDIDATE N blocks with Name/Meaning/Origin/
    Uniqueness/Nickname/Score/Breakdown/Why fields. This parser handles minor
    formatting deviations from gemma4.
    """
    blocks = re.split(r"CANDIDATE\s+\d+", report, flags=re.IGNORECASE)
    blocks = [b.strip() for b in blocks if b.strip()]

    candidates: list[NameCandidate] = []
    for block in blocks:
        name = _re_str(block, r"^Name:\s*(.+)", "Unknown")
        if name == "Unknown":
            # Try "**Name**:" markdown variant
            name = _re_str(block, r"\*?\*?Name\*?\*?:\s*(.+)", "Unknown")
        meaning = _re_str(block, r"Meaning:\s*(.+)", "–")
        origin = _re_str(block, r"Origin:\s*(.+)", "Unknown")
        uniqueness = _re_float(block, r"Uniqueness:\s*([\d.]+)")
        nickname = _re_str(block, r"Nickname:\s*(.+)") or name
        score = _re_float(block, r"Score:\s*([\d.]+)")
        why = _re_str(block, r"Why:\s*(.+)", "–")

        # Parse "Breakdown: trend=0.9 length=0.8 letter=0.8 style=0.8 affinity=0.0"
        breakdown: Optional[ScoreBreakdown] = None
        bd_match = re.search(r"Breakdown:\s*(.+)", block, re.IGNORECASE)
        if bd_match:
            bd = bd_match.group(1)
            breakdown = ScoreBreakdown(
                trend=_re_float(bd, r"trend=([\d.]+)", 0.5),
                length=_re_float(bd, r"length=([\d.]+)", 0.5),
                letter=_re_float(bd, r"letter=([\d.]+)", 0.5),
                style=_re_float(bd, r"style=([\d.]+)", 0.5),
                affinity=_re_float(bd, r"affinity=([\d.]+)", 0.0),
            )

        if name and name != "Unknown":
            candidates.append(NameCandidate(
                name=name, meaning=meaning, origin=origin,
                uniqueness=uniqueness, nickname=nickname.strip(),
                score=score, score_breakdown=breakdown,
                why_this_name=why,
            ))

        if len(candidates) == 5:
            break

    if len(candidates) < 3:
        raise ValueError(
            f"Regex fallback found only {len(candidates)} candidates — "
            "report format too different from expected CANDIDATE N blocks"
        )

    return RankedNamesOutput(candidates=candidates)


# ---------------------------------------------------------------------------
# Two-phase pipeline
# ---------------------------------------------------------------------------

async def run_smart_pipeline(prompt: str, deps: NameGenDeps) -> RankedNamesOutput:
    """Run research_agent (tools + text) then extraction_agent (text → JSON).

    Splitting into two phases lets local models handle the long ReAct tool-call
    loop without also needing to produce complex structured JSON in the same context.
    If extraction_agent fails all retries, falls back to a regex parser on the
    plaintext report — so the 5-minute research run is never wasted.
    """
    # Phase 1 — gather information and produce a plaintext report
    with deps.trace.stage("research"):
        result1 = await research_agent.run(prompt, deps=deps)
    research_report = result1.output

    # Phase 2 — convert the plaintext report to structured JSON (fresh context)
    await deps.emit("Formatting results", "Extracting structured candidates…")
    try:
        with deps.trace.stage("extraction"):
            result2 = await extraction_agent.run(
                f"Research report:\n\n{research_report}\n\nExtract the 3 candidates as JSON."
            )
        deps.trace.llm_status = "ok"
        return result2.output
    except Exception as exc:
        print(f"[agents] extraction_agent failed ({exc}), trying regex fallback", flush=True)
        print(f"[agents] Research report:\n{research_report}", flush=True)
        deps.trace.llm_status = "fallback"
        deps.trace.llm_error = f"{type(exc).__name__}: {str(exc)[:120]}"

    return _parse_research_report(research_report)


# ---------------------------------------------------------------------------
# Fast pipeline — deterministic, constraint-checked candidates + one LLM blurb call
# ---------------------------------------------------------------------------
#
# Candidates are drawn from real names in the dataset, hard-filtered by the user's
# constraints, and ranked by the learned preference model. The LLM never chooses or
# invents names; it only writes meaning / nickname / why for names already selected.

_VALID_ORIGINS = {"arabic", "celtic", "eastasian", "germanic", "greek",
                  "hebrew", "latin", "nordic", "sanskrit", "slavic"}

# Stated family backgrounds -> the origin classes the classifier / char model know
_ORIGIN_ALIASES = {
    "celtic": "celtic", "irish": "celtic", "scottish": "celtic", "scots": "celtic",
    "welsh": "celtic", "gaelic": "celtic", "breton": "celtic",
    "swiss": "germanic", "austrian": "germanic",
    "german": "germanic", "dutch": "germanic", "english": "germanic", "anglo": "germanic",
    "italian": "latin", "spanish": "latin", "french": "latin", "portuguese": "latin",
    "latin": "latin", "roman": "latin", "romanian": "latin", "hispanic": "latin",
    "russian": "slavic", "polish": "slavic", "czech": "slavic", "ukrainian": "slavic",
    "slavic": "slavic", "serbian": "slavic", "croatian": "slavic", "bulgarian": "slavic",
    "japanese": "eastasian", "chinese": "eastasian", "korean": "eastasian",
    "vietnamese": "eastasian", "asian": "eastasian",
    "arabic": "arabic", "arab": "arabic", "persian": "arabic", "turkish": "arabic",
    "muslim": "arabic", "middle eastern": "arabic",
    "jewish": "hebrew", "hebrew": "hebrew", "israeli": "hebrew", "biblical": "hebrew",
    "norwegian": "nordic", "swedish": "nordic", "danish": "nordic", "icelandic": "nordic",
    "finnish": "nordic", "scandinavian": "nordic", "nordic": "nordic",
    "indian": "sanskrit", "sanskrit": "sanskrit", "hindu": "sanskrit",
    "greek": "greek",
}


def split_backgrounds(text: str | None) -> list[str]:
    """'Swiss, Irish' -> ['Swiss', 'Irish']. Family heritage is often several cultures in one field."""
    parts = re.split(r"\s*(?:,|;|/|&|\band\b|\+)\s*", text or "", flags=re.IGNORECASE)
    seen: dict[str, str] = {}
    for p in parts:
        if p.strip():
            seen.setdefault(p.strip().lower(), p.strip())
    return list(seen.values())


def family_background(*texts: str | None) -> str | None:
    """Combine both parents' backgrounds into one string (None if neither is given)."""
    parts = [p for t in texts for p in split_backgrounds(t)]
    return ", ".join(dict.fromkeys(parts)) or None


def resolve_origin(background: str | None) -> str | None:
    """Map free-text family background (e.g. 'Irish-American') to a known origin class."""
    text = (background or "").lower()
    for alias, origin in _ORIGIN_ALIASES.items():
        if alias in text:
            return origin
    return None


_SYNTHESIS_SYSTEM_PROMPT = """\
You are a baby name consultant. You receive a family's context and a fixed list of \
already-selected baby names with their data. Write a short entry for EACH name, \
in the same order. Do not add, remove, rename or reorder names.

The origin label is a rough machine-learning guess and can be wrong. Write meaning from \
your own knowledge of the name's etymology; if you are unsure, say so plainly rather than guess.

For each name:
- origin: the language/culture it comes from, 1-2 words (e.g. "Irish", "Latin", "Hebrew"). \
Use your own knowledge, not the machine label.
- meaning: 1 sentence on etymology and cultural significance.
- nickname: the most natural short form (the full name if none exists).
- why_this_name: 1-2 sentences tying the name to this family — cite the trend, \
the sound/length fit, and (if given) the liked names it resembles.

Output ONLY a JSON object: {"blurbs": [{"name": "...", "origin": "...", "meaning": "...", \
"nickname": "...", "why_this_name": "..."}]}\
"""


class NameBlurb(BaseModel):
    name: str
    origin: str = ""
    meaning: str
    nickname: str
    why_this_name: str


class BlurbsOutput(BaseModel):
    blurbs: list[NameBlurb]


synthesis_agent: Agent[None, BlurbsOutput] = Agent(
    _make_model(),
    output_type=BlurbsOutput,
    system_prompt=_SYNTHESIS_SYSTEM_PROMPT,
    retries=3,
    model_settings=ModelSettings(temperature=0.3),
)


def _uniqueness(total_count: int) -> float:
    """0 = very common, 1 = very rare, from lifetime usage on a log scale."""
    import math
    return round(max(0.0, min(1.0, 1 - math.log10(max(total_count, 1)) / 6.5)), 2)


def _candidate_from_scored(c: dict, blurb: NameBlurb | None = None) -> NameCandidate:
    bd = c.get("score_breakdown", {})
    why = blurb.why_this_name if blurb else ""
    nearest = c.get("nearest_liked") or []
    if not why:
        why = f"{c['trend'].capitalize()} in popularity; scored {c['score']:.2f}."
        if nearest:
            why += f" Similar to your liked names: {', '.join(nearest)}."
    return NameCandidate(
        name=c["name"],
        meaning=blurb.meaning if blurb else "–",
        origin=(blurb.origin.strip().lower() if blurb and 0 < len(blurb.origin.strip()) <= 24
                else c.get("origin", "unknown")),
        uniqueness=_uniqueness(c.get("total_count", 0)),
        nickname=(blurb.nickname if blurb else "") or c["name"],
        score=c.get("score", 0.5),
        score_breakdown=ScoreBreakdown(
            trend=bd.get("trend", 0.5),
            length=bd.get("length", 0.5),
            letter=bd.get("letter", 0.5),
            style=bd.get("style", 0.5),
            affinity=bd.get("affinity", 0.0),
        ),
        why_this_name=why,
    )


def _build_fallback_output(candidates: list[dict], n: int = 5) -> RankedNamesOutput:
    """No-LLM fallback: wrap pre-scored dicts into NameCandidate objects."""
    return RankedNamesOutput(candidates=[_candidate_from_scored(c) for c in candidates[:n]])


_TOP_BY_TASTE = 70


def _is_short_form(key: str, liked_lower: set[str]) -> bool:
    """True for a nickname/long form of a liked name (Theo vs Theodore): not a new idea."""
    return any(len(key) >= 3 and len(other) >= 3 and (other.startswith(key) or key.startswith(other))
               for other in liked_lower)


class HeritageNames(BaseModel):
    names: list[str]


heritage_agent: Agent[None, HeritageNames] = Agent(
    _make_model(),
    output_type=HeritageNames,
    system_prompt=(
        "You know baby names from many cultures. Given a heritage and a gender, list real, "
        "well-used first names traditional in that heritage and used in English-speaking "
        "countries today — a mix of familiar and distinctive. First names only, no nicknames "
        'or invented names. Output ONLY JSON: {"names": ["...", "..."]}'
    ),
    retries=1,
    model_settings=ModelSettings(temperature=0.4),
)
_HERITAGE_CACHE: dict[tuple[str, str], list[str]] = {}


async def heritage_names(background: str, sex: str, n: int = 40) -> list[str]:
    """Names traditional for a stated heritage, from the LLM (cached; [] if it is unreachable)."""
    key = (background.strip().lower(), sex)
    if key not in _HERITAGE_CACHE:
        try:
            who = "girls" if sex == "F" else "boys"
            res = await asyncio.wait_for(
                heritage_agent.run(f"Heritage: {background}\nFor: {who}\nList {n} names."), timeout=60
            )
            names = [x.strip().title() for x in res.output.names if x.strip().isalpha()]
        except Exception as exc:
            print(f"[agents] heritage lookup failed ({type(exc).__name__}); using classifier only", flush=True)
            return []
        _HERITAGE_CACHE[key] = names
    return _HERITAGE_CACHE[key]
_BG_CACHE: dict[tuple, list] = {}


def _background_profiles(dataset: Any, sex: str) -> list[dict]:
    """Profiles of the ~5000 most-used names for a sex: what an 'average' name looks like."""
    from preferences import name_profile

    key = (id(dataset), sex)
    if key not in _BG_CACHE:
        rows = dataset.sex_stats(sex)
        names = [n for n, _ in dataset.names_for(sex, 1000)[:5000]]
        _BG_CACHE[key] = [name_profile(n, rows.get(n)) for n in names]
    return _BG_CACHE[key]


async def precompute_candidates(
    deps: NameGenDeps,
    constraints: Any,
    cultural_background: str | None = None,
    preferred_length: str | None = None,
    preferred_letter: str | None = None,
    styles: list[str] | None = None,
    n_candidates: int = 15,
    sample_size: int = 150,
    only: list[str] | None = None,
) -> list[dict]:
    """Return up to n_candidates valid, pre-scored, preference-ranked names — no LLM.

    Every returned name has passed `constraints.violations` in full. With `only`, no
    searching happens: just those names are validated and scored.
    """
    import random

    from model_source.origin_classifier import predict_origin
    from model_source.statistical_model import score_name

    sex = constraints.sex
    cheap = lambda n: not constraints.violations(n, skip_phonetic=True)  # noqa: E731

    # --- Seed 1: neighbours of recently liked names (what the user actually responds to) ---
    seeds: list[str] = []
    seen: set[str] = set()
    heritage: set[str] = set()
    heritage_pools: list[tuple[str, list[str]]] = []      # (origin of a stated heritage, names the LLM listed for it)

    liked_lower = {n.lower() for n in deps._liked_names}   # already chosen — don't offer them back
    import jellyfish as _jf
    # ...nor spelling variants of anything already liked, shown, rejected or avoided
    # (Vivian -> Vivianne, Reed -> Reid). Very short codes are too coarse (Leo/Lou), so
    # those names are only blocked by exact match.
    liked_codes = {c for c in (_jf.metaphone(n) for n in [*deps._liked_names, *constraints.exclude])
                   if len(c) >= 2}

    def _add(name: str) -> None:
        key = name.lower()
        if (key not in seen and key not in liked_lower
                and _jf.metaphone(name) not in liked_codes and not _is_short_form(key, liked_lower)
                and cheap(name)):
            seen.add(key)
            seeds.append(name.title())

    backgrounds = split_backgrounds(cultural_background)
    origin_keys = {o for b in backgrounds if (o := resolve_origin(b))}     # every stated heritage counts, not just the first
    if only is not None:
        seeds = [n.title() for n in only]
    else:
        for liked_name in deps._liked_names[-5:]:
            results = await asyncio.to_thread(deps.vector_search.search, liked_name, sex, 20)
            for r in results:
                _add(r.name)

        # --- Seed 2: cultural character model, when a background was stated ---
        for origin_key in sorted(origin_keys & _VALID_ORIGINS):
            try:
                from model_source.char_model import generate_names
                for name in await asyncio.to_thread(generate_names, origin_key, n=10):
                    _add(name)
            except Exception:
                pass

        # --- Seed 2b: names the LLM knows are traditional for the stated heritage ---
        # One list per stated heritage, interleaved, so no single culture fills the pool
        per_heritage = [await heritage_names(b, sex, n=max(12, 40 // len(backgrounds))) for b in backgrounds]
        heritage_pools = [(o, names) for b, names in zip(backgrounds, per_heritage) if (o := resolve_origin(b))]
        constraints.heritage_names |= {n.lower() for names in per_heritage for n in names}     # lower real-name floor for these
        for i in range(max((len(x) for x in per_heritage), default=0)):
            for names in per_heritage:
                if i < len(names):
                    heritage.add(names[i].lower())
                    _add(names[i])

        # --- Seed 3: the real-name universe, filtered by every hard constraint ---
        rows = deps.dataset.sex_stats(sex) if hasattr(deps.dataset, "sex_stats") else {}
        want_rare = "unique" in (styles or [])

        def in_use(n: str) -> bool:
            # Names almost nobody has chosen lately (~<100 a year) feel obscure, not "real"
            r = rows.get(n)
            return want_rare or r is None or r.get("c20", 1e9) >= 100

        universe = [
            n for n, _ in await asyncio.to_thread(
                deps.dataset.names_for, sex, constraints.min_known_count or 0
            )
            if n.lower() not in seen and cheap(n) and in_use(n)
        ]
        pm = deps.pref_model
        quick = None
        if pm is not None and pm.has_signal:
            pm.set_background(await asyncio.to_thread(_background_profiles, deps.dataset, sex))
            quick = pm.quick_score
        elif styles:
            from model_source.statistical_model import _style_score
            quick = lambda n: _style_score(n, styles, rows.get(n))  # noqa: E731

        if quick is not None:
            # Rank the whole universe with the cheap score so the best matches can't be missed
            # by a random draw; a little noise keeps repeat rounds from being identical.
            universe = universe[:6000]
            ranked = sorted(universe, key=lambda n: quick(n) + random.uniform(0, 0.04), reverse=True)
            rest = ranked[_TOP_BY_TASTE:_TOP_BY_TASTE + 300]
            for name in ranked[:_TOP_BY_TASTE] + random.sample(rest, min(15, len(rest))):
                _add(name)
        else:
            if origin_keys & _VALID_ORIGINS:
                matching = [n for n in universe[:2000] if predict_origin(n)["origin"] in origin_keys]
                matched = set(matching)
                universe = matching + [n for n in universe if n not in matched]
            # Top by popularity for familiarity + a random draw from the long tail for variety
            head_n = sample_size // 2
            tail = universe[head_n:] if want_rare else universe[head_n:2500]
            for name in universe[:head_n] + random.sample(tail, min(len(tail), sample_size - head_n)):
                _add(name)

    # --- Full validation (incl. phonetic clash) + scoring ---
    sound_endings = sound_rejected_endings(deps._sound_rejected, deps._liked_names)
    common_floor, unusual_ceiling = popularity_limits(deps._reject_reasons, deps.dataset, sex)
    scored: list[dict] = []
    for name in seeds:
        if constraints.violations(name, allow_novel=False):
            continue
        trend_data = await asyncio.to_thread(deps.dataset.get_trend, name, sex)
        trend = trend_data.get("trend", "unknown")
        origin_data = await asyncio.to_thread(predict_origin, name)

        affinity, nearest = (None, [])
        if deps.pref_model is not None:
            affinity, nearest = await asyncio.to_thread(deps.pref_model.affinity, name)

        result = score_name(
            name, trend, preferred_length, preferred_letter, styles or [], affinity, stats=trend_data
        )
        total = result["total"]
        if sound_endings and _ending(name) in sound_endings:
            total = max(0.0, total - _SOUND_REJECT_PENALTY)      # "I don't like how these sound", said about this ending
        count = trend_data.get("total_count", 0)
        if (common_floor is not None and count >= common_floor) or (unusual_ceiling is not None and count <= unusual_ceiling):
            total = max(0.0, total - _POPULARITY_PENALTY)        # "too common" / "too unusual", said about names like this
        # Small recognisability bonus: prefers the standard spelling over rare variants
        total = min(1.0, total + 0.06 * max(0.0, min(1.0, (math.log10(max(trend_data.get("total_count", 1), 1)) - 3) / 3)))
        if origin_data["origin"] in origin_keys:
            total = min(1.0, total + 0.04)   # soft nudge: the origin classifier is imperfect
        if name.lower() in heritage:
            total = min(1.0, total + _HERITAGE_LISTED_BOOST)   # the LLM named it as traditional for this heritage
        scored.append({
            "name": name,
            "origin": origin_data["origin"],
            "score": round(total, 3),
            "score_breakdown": result["scores"],
            "trend": trend,
            "total_count": trend_data.get("total_count", 0),
            "affinity": affinity,
            "nearest_liked": nearest,
        })

    _guarantee_heritage_presence(scored, heritage_pools)
    scored.sort(key=lambda x: x["score"], reverse=True)
    return _diverse_pick(scored, n_candidates)


# Diversity: a taste model rewards whatever the liked names share, so the top of the list tends to be one
# cluster (all "-ton" names, all one culture). Each pick lowers the score of names that look like it.
_ENDING_PENALTY = 0.05       # per already-picked name with the same last three letters
_ORIGIN_PENALTY = 0.02       # per already-picked name beyond two with the same (predicted) origin
# Heritage. Real session (Swiss, Irish + Chinese): Wei and Hao have taste affinity near 0.2 against 0.5+ for the top names,
# so a flat boost never surfaced them, and a large flat boost lifted common Irish names (Ryan, Sean) instead. So the
# boost is small for everything the LLM listed, and each stated heritage is guaranteed a couple of slots: its best listed
# names that the origin classifier also places in that heritage (the LLM's lists end in English filler: Ethan, Kevin).
_HERITAGE_LISTED_BOOST = 0.05
_HERITAGE_SLOT_BOOST = 0.30
_HERITAGE_SLOTS = 2            # per stated heritage


def _guarantee_heritage_presence(scored: list[dict], pools: list[tuple[str, list[str]]]) -> None:
    """Raise each heritage's best `_HERITAGE_SLOTS` listed, origin-agreeing names (in place), so none is crowded out entirely."""
    by_name = {c["name"].lower(): c for c in scored}
    raised: set[str] = set()
    for origin, names in pools:
        agreeing = [by_name[n.lower()] for n in names if n.lower() in by_name and by_name[n.lower()]["origin"] == origin
                    and n.lower() not in raised]
        agreeing.sort(key=lambda c: -c["score"])
        for c in agreeing[:_HERITAGE_SLOTS]:
            c["score"] = round(min(1.0, c["score"] + _HERITAGE_SLOT_BOOST), 3)
            raised.add(c["name"].lower())
_POPULARITY_PENALTY = 0.08    # for a name as common as ones rejected as too common (or as rare as ones rejected as too unusual)
_SOUND_REJECT_PENALTY = 0.12 # for an ending the parent has repeatedly said they dislike the sound of


def _ending(name: str) -> str:
    return name.lower()[-3:]


def popularity_limits(reasons: dict[str, list[str]], dataset: Any, sex: str) -> tuple[float | None, float | None]:
    """(count at or above which a name counts as 'too common', count at or below which it is 'too unusual').

    Each needs at least two rejections with that reason, so one stray click does not steer anything; the limit is the
    least extreme of them (the rarest name called too common, the commonest called too unusual).
    """
    def counts(reason: str) -> list[float]:
        return [dataset.get_trend(n, sex).get("total_count", 0) for n in reasons.get(reason, [])]

    common, unusual = counts("too_common"), counts("too_unusual")
    return (min(common) if len(common) >= 2 else None, max(unusual) if len(unusual) >= 2 else None)


def sound_rejected_endings(rejected_for_sound: list[str], liked: list[str]) -> set[str]:
    """Endings (last three letters) at least two more rejected-for-sound names share than liked names do."""
    from collections import Counter

    bad = Counter(_ending(n) for n in rejected_for_sound)
    good = Counter(_ending(n) for n in liked)
    return {e for e, k in bad.items() if k - good[e] >= 2}


def _diverse_pick(scored: list[dict], n: int) -> list[dict]:
    """Greedy pick of `n` from score-sorted candidates, penalising look-alikes of what is already picked.

    Also drops spelling variants of an already-picked name (Aiden/Aidan/Ayden). Scores are unchanged;
    only the order and selection are, so the displayed score still means what it meant.
    """
    import jellyfish
    from collections import Counter

    pool = [(c, jellyfish.metaphone(c["name"])) for c in scored]
    out: list[dict] = []
    codes: set[str] = set()
    endings: Counter = Counter()
    origins: Counter = Counter()
    while pool and len(out) < n:
        best_i, best_val = -1, -1e9
        for i, (c, code) in enumerate(pool):
            if code in codes:
                continue
            val = (c["score"] - _ENDING_PENALTY * endings[_ending(c["name"])]
                   - _ORIGIN_PENALTY * max(0, origins[c["origin"]] - 2))
            if val > best_val:
                best_i, best_val = i, val
        if best_i < 0:
            break
        c, code = pool.pop(best_i)
        codes.add(code)
        out.append(c)
        endings[_ending(c["name"])] += 1
        origins[c["origin"]] += 1
    return out


def build_synthesis_prompt(family_context: str, candidates: list[dict]) -> str:
    """Build the single LLM call prompt for the fast pipeline."""
    lines = ["SELECTED NAMES (write an entry for each, in this order):\n"]
    for i, c in enumerate(candidates, 1):
        line = (
            f"{i}. {c['name']}  origin={c['origin']}"
            f"  trend={c['trend']} (total_uses={c.get('total_count', 0):,})"
            f"  score={c['score']:.2f}"
        )
        if c.get("nearest_liked"):
            line += f"  resembles liked names: {', '.join(c['nearest_liked'])}"
        lines.append(line)
    return f"{family_context}\n\n" + "\n".join(lines)


async def load_preferences(deps: NameGenDeps) -> None:
    """Populate deps' liked/rejected lists and PreferenceModel from the session DB."""
    if not deps.session_id:
        return
    from db import get_liked_names, get_rejected_by_reason, get_rejected_names
    if deps.db_session is not None:
        liked = get_liked_names(deps.db_session, deps.session_id)
        rejected = get_rejected_names(deps.db_session, deps.session_id)
        reasons = get_rejected_by_reason(deps.db_session, deps.session_id)
    else:
        from db import engine
        from sqlmodel import Session as _Session
        with _Session(engine) as tmp_db:
            liked = get_liked_names(tmp_db, deps.session_id)
            rejected = get_rejected_names(tmp_db, deps.session_id)
            reasons = get_rejected_by_reason(tmp_db, deps.session_id)
    deps._liked_names = list(liked)
    deps._rejected_names = list(rejected)
    deps._reject_reasons = reasons
    deps._sound_rejected = list(reasons.get("dislike_sound", []))
    deps.pref_model = await asyncio.to_thread(_make_pref_model, deps, liked, rejected)


async def run_fast_pipeline(
    data: Any, deps: NameGenDeps, family_context: str = "", n: int = 5
) -> RankedNamesOutput:
    """Constraint-checked, preference-ranked names with LLM-written descriptions.

    The top-n names are chosen deterministically; the one LLM call only writes
    meaning/nickname/why. If it fails, the ML-only fallback text is used, so the
    user always gets valid names.
    """
    trace = deps.trace
    trace.request = summarize_request(data)
    await deps.emit("Loading preference profile")
    with trace.stage("preferences"):
        await load_preferences(deps)

    constraints = build_constraints(data, deps)
    await deps.emit("Finding names that fit your criteria", "filtering + ranking…")
    with trace.stage("search"):
        candidates = await precompute_candidates(
            deps,
            constraints,
            cultural_background=family_background(getattr(data, "background1", None), getattr(data, "background2", None)),
            preferred_length=getattr(data, "length", None),
            preferred_letter=getattr(data, "starting_letter", None),
            styles=getattr(data, "styles", None) or [],
            n_candidates=max(n, 15),
        )
    if not candidates:
        raise ValueError(
            "No names satisfy all of your constraints — try relaxing the starting letter, "
            "length, or avoid list."
        )
    # Optional, logged exploration (off unless EXPLORE_EPSILON > 0); substitutes are already valid
    trace.epsilon = configured_epsilon()
    trace.n_candidates = len(candidates)
    trace.candidates = [{"name": c["name"], "score": c.get("score", 0.0)} for c in candidates]
    picked, trace.slots = select_with_exploration(candidates, n, trace.epsilon)

    if not family_context:
        family_context = f"Baby's gender: {getattr(data, 'gender', 'unknown')}"

    await deps.emit("Writing descriptions", "LLM synthesis…")
    blurbs: dict[str, NameBlurb] = {}
    try:
        with trace.stage("synthesis"):
            result = await synthesis_agent.run(build_synthesis_prompt(family_context, picked))
        blurbs = {b.name.strip().lower(): b for b in result.output.blurbs}
        trace.llm_status = "ok"
    except Exception as exc:
        trace.llm_status, trace.llm_error = "fallback", f"{type(exc).__name__}: {str(exc)[:120]}"
        print(f"[agents] synthesis_agent failed ({exc}), using ML fallback text; "
              f"last request roles: {getattr(synthesis_agent.model, 'last_request_shape', '?')}", flush=True)

    out = [_candidate_from_scored(c, blurbs.get(c["name"].lower())) for c in picked]
    return RankedNamesOutput(candidates=out)


async def validate_candidates(
    output: RankedNamesOutput, data: Any, deps: NameGenDeps, min_results: int = 3
) -> RankedNamesOutput:
    """Enforce hard constraints on an LLM-produced result, backfilling from the fast path.

    Used for the ReAct pipeline, where the model may propose names that are invented,
    wrong-sex, or break the user's parameters.
    """
    await load_preferences(deps)
    constraints = build_constraints(data, deps)
    kept = []
    for c in output.candidates:
        problems = constraints.violations(c.name)
        if problems:
            print(f"[agents] dropped {c.name!r}: {'; '.join(problems)}", flush=True)
        else:
            kept.append(c)

    if len(kept) < min_results:
        have = {c.name.lower() for c in kept}
        extra = await precompute_candidates(deps, constraints, n_candidates=10)
        kept += [_candidate_from_scored(c) for c in extra if c["name"].lower() not in have]
        kept = kept[: max(len(output.candidates), min_results)]
    if len(kept) < min_results:
        raise ValueError("Could not find enough names that satisfy all constraints")
    return RankedNamesOutput(candidates=kept[:5])
