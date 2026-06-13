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

import os

import numpy as np
from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings

if TYPE_CHECKING:
    from name_dataset import NameDataset
    from vector_search import VectorSearchService


_TRAIN_DIR = pathlib.Path(__file__).parent / "train"
_markov_cache: dict[str, object] = {}


def _load_markov(pkl: str) -> object:
    if pkl not in _markov_cache:
        with open(_TRAIN_DIR / pkl, "rb") as f:
            _markov_cache[pkl] = pickle.load(f)
    return _markov_cache[pkl]


def _count_syllables(name: str) -> int:
    return max(1, len(re.findall(r"[aeiouAEIOU]+", name)))


def _make_model() -> OpenAIChatModel:
    model_name = os.getenv("LLM_MODEL", "gemma4")
    base_url = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434/v1")
    return OpenAIChatModel(model_name, provider=OpenAIProvider(base_url=base_url, api_key="ollama"))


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
    return ctx.deps.dataset.get_trend(name, sex)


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
    import jellyfish
    import pronouncing

    _VOWELS = {"AA","AE","AH","AO","AW","AY","EH","ER","EY","IH","IY","OW","OY","UH","UW"}

    def _phones(name: str) -> list[str] | None:
        entries = pronouncing.phones_for_word(name.lower())
        if entries:
            return [p.rstrip("012") for p in entries[0].split()]
        return None

    def _phoneme_dist(a: list[str], b: list[str]) -> float:
        m, n = len(a), len(b)
        row = list(range(n + 1))
        for i in range(1, m + 1):
            prev, row[0] = row[0], i
            for j in range(1, n + 1):
                prev, row[j] = row[j], prev if a[i-1] == b[j-1] else 1 + min(prev, row[j], row[j-1])
        return row[n] / max(m, n, 1)

    def _rhyme_tail(phones: list[str]) -> tuple:
        for i in range(len(phones) - 1, -1, -1):
            if phones[i] in _VOWELS:
                return tuple(phones[i:])
        return ()

    def _suffix_overlap(a: list[str], b: list[str]) -> bool:
        """True if the shorter sequence is a phonemic suffix of the longer (≥3 phonemes)."""
        short, long = (a, b) if len(a) <= len(b) else (b, a)
        return len(short) >= 3 and list(long[-len(short):]) == list(short)

    phones_a = _phones(name_a)
    phones_b = _phones(name_b)
    jw = round(jellyfish.jaro_winkler_similarity(name_a.lower(), name_b.lower()), 3)

    if phones_a and phones_b:
        dist = round(_phoneme_dist(phones_a, phones_b), 3)
        tail_a, tail_b = _rhyme_tail(phones_a), _rhyme_tail(phones_b)
        rhymes = len(tail_a) >= 2 and tail_a == tail_b
        suffix = _suffix_overlap(phones_a, phones_b)
        clashes = dist < 0.45 or rhymes or suffix

        if dist < 0.45:
            reason = (
                f"Phonemically very similar (distance={dist:.2f}) — "
                f"/{' '.join(phones_a)}/ vs /{' '.join(phones_b)}/"
            )
        elif suffix:
            reason = f"One name is phonemically contained in the other — easily confused when called together"
        elif rhymes:
            reason = f"Names rhyme (…{' '.join(tail_a)}) — easily confused when called together"
        else:
            reason = f"No significant clash (phoneme distance={dist:.2f}, Jaro-Winkler={jw:.2f})"

        return {
            "name_a": name_a,
            "name_b": name_b,
            "phonemes_a": phones_a,
            "phonemes_b": phones_b,
            "phoneme_distance": dist,
            "rhymes": rhymes,
            "suffix_overlap": suffix,
            "jaro_winkler": jw,
            "clashes": clashes,
            "reason": reason,
        }

    # Fallback for names not in CMUdict (foreign-origin names)
    meta_a = jellyfish.metaphone(name_a)
    meta_b = jellyfish.metaphone(name_b)
    soundex_a = jellyfish.soundex(name_a)
    soundex_b = jellyfish.soundex(name_b)
    clashes = (meta_a == meta_b) or (soundex_a == soundex_b) or (jw > 0.85)

    if meta_a == meta_b:
        reason = f"Same Metaphone code ({meta_a}) — names sound identical (string fallback)"
    elif soundex_a == soundex_b:
        reason = f"Same Soundex code ({soundex_a}) — phonetically equivalent (string fallback)"
    elif jw > 0.85:
        reason = f"High string similarity ({jw:.2f}) — easily confused (string fallback)"
    else:
        reason = f"No significant clash (Jaro-Winkler={jw:.2f}, string fallback — not in CMUdict)"

    return {
        "name_a": name_a,
        "name_b": name_b,
        "phonemes_a": None,
        "phonemes_b": None,
        "phoneme_distance": None,
        "rhymes": None,
        "jaro_winkler": jw,
        "clashes": clashes,
        "reason": reason,
    }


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
    return predict_origin(name)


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

    if ctx.deps._liked_embeddings:
        cand_emb = np.array(ctx.deps.vector_search.get_embedding(name))

        def _cosine(a: np.ndarray, b: np.ndarray) -> float:
            return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))

        # Build pool of (similarity, label, name) for all labeled examples
        pool = [
            (_cosine(cand_emb, emb), 1, n)
            for emb, n in zip(ctx.deps._liked_embeddings, ctx.deps._liked_names)
        ]
        pool += [
            (_cosine(cand_emb, emb), 0, n)
            for emb, n in zip(ctx.deps._rejected_embeddings, ctx.deps._rejected_names)
        ]

        pool.sort(key=lambda x: x[0], reverse=True)
        k = min(5, len(pool))
        top_k = pool[:k]

        affinity = sum(label for _, label, _ in top_k) / k
        nearest_liked = [n for _, label, n in top_k if label == 1]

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
    return result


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
    return generate_names(origin, n=min(max(n, 1), 10), temperature=temperature)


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
    result1 = await research_agent.run(prompt, deps=deps)
    research_report = result1.output

    # Phase 2 — convert the plaintext report to structured JSON (fresh context)
    await deps.emit("Formatting results", "Extracting structured candidates…")
    try:
        result2 = await extraction_agent.run(
            f"Research report:\n\n{research_report}\n\nExtract the 3 candidates as JSON."
        )
        return result2.output
    except Exception as exc:
        print(f"[agents] extraction_agent failed ({exc}), trying regex fallback", flush=True)
        print(f"[agents] Research report:\n{research_report}", flush=True)

    return _parse_research_report(research_report)


# ---------------------------------------------------------------------------
# Fast pipeline — pre-compute deterministic data, then single LLM synthesis call
# ---------------------------------------------------------------------------

_SYNTHESIS_SYSTEM_PROMPT = """\
You are a baby name consultant. You will receive a list of pre-scored baby name candidates \
with all objective data already computed (origin, trend, scores).

Your ONLY job:
1. Pick the best 5 candidates for this specific family.
2. For each picked name write three fields: meaning, nickname, why_this_name.
3. Output ONLY a JSON object — no explanation, no markdown.

Rules:
- meaning: 1 sentence on etymology and cultural significance.
- nickname: the most natural short form (use the full name if none exists).
- why_this_name: 1-2 sentences citing the trend direction and score provided.
- uniqueness: a float 0.0–1.0 (0 = very common, 1 = very rare); infer from trend + total_count.
- Copy all other fields (name, origin, score, score_breakdown) EXACTLY from the input.
- Output ONLY valid JSON matching this structure:

{
  "candidates": [
    {
      "name": "...",
      "meaning": "...",
      "origin": "...",
      "uniqueness": 0.6,
      "nickname": "...",
      "score": 0.85,
      "score_breakdown": {"trend": 0.9, "length": 0.8, "letter": 0.8, "style": 0.8, "affinity": 0.0},
      "why_this_name": "..."
    }
  ]
}\
"""

synthesis_agent: Agent[None, RankedNamesOutput] = Agent(
    _make_model(),
    output_type=RankedNamesOutput,
    system_prompt=_SYNTHESIS_SYSTEM_PROMPT,
    retries=3,
    model_settings=ModelSettings(temperature=0.3),
)


def _build_fallback_output(candidates: list[dict]) -> RankedNamesOutput:
    """No-LLM fallback: wrap pre-scored dicts into NameCandidate objects."""
    result = []
    for c in candidates[:5]:
        bd = c.get("score_breakdown", {})
        result.append(NameCandidate(
            name=c["name"],
            meaning="–",
            origin=c.get("origin", "unknown"),
            uniqueness=0.5,
            nickname=c["name"],
            score=c.get("score", 0.5),
            score_breakdown=ScoreBreakdown(
                trend=bd.get("trend", 0.5),
                length=bd.get("length", 0.5),
                letter=bd.get("letter", 0.5),
                style=bd.get("style", 0.5),
                affinity=bd.get("affinity", 0.0),
            ),
            why_this_name="Selected by ML scoring.",
        ))
    return RankedNamesOutput(candidates=result)


async def precompute_candidates(
    gender: str,
    deps: NameGenDeps,
    cultural_background: str | None = None,
    siblings: list[str] | None = None,
    preferred_length: str | None = None,
    preferred_letter: str | None = None,
    styles: list[str] | None = None,
    names_to_avoid: set[str] | None = None,
    n_candidates: int = 15,
) -> list[dict]:
    """Run all deterministic tools and return pre-scored candidate dicts — no LLM."""
    from model_source.origin_classifier import predict_origin
    from model_source.statistical_model import score_name

    sex = "F" if gender.lower() in ("girl", "female", "f") else "M"
    exclude: set[str] = set(names_to_avoid or []) | set(deps._rejected_names)

    # --- Seed candidate pool ---
    pool: list[str] = []

    if deps._liked_names:
        seen: set[str] = set()
        for liked_name in deps._liked_names[:3]:
            results = deps.vector_search.search(liked_name, sex, top_k=8)
            for r in results:
                if r.name not in seen and r.name not in exclude:
                    pool.append(r.name)
                    seen.add(r.name)

    if cultural_background:
        origin_key = cultural_background.lower().strip()
        valid_origins = {"arabic", "celtic", "eastasian", "germanic", "greek",
                         "hebrew", "latin", "nordic", "sanskrit", "slavic"}
        if origin_key in valid_origins:
            try:
                from model_source.char_model import generate_names
                cultural = await asyncio.to_thread(generate_names, origin_key, n=8)
                for name in cultural:
                    if name not in exclude and name not in pool:
                        pool.append(name)
            except Exception:
                pass

    if len(pool) < n_candidates:
        pkl = "female_model.pkl" if sex == "F" else "male_model.pkl"
        model = _load_markov(pkl)
        for _ in range(n_candidates * 5):
            name = model.make_short_sentence(max_chars=25, test_output=False, tries=100)
            if name:
                name = name.strip().title()
                if name not in pool and name not in exclude:
                    pool.append(name)
            if len(pool) >= n_candidates * 2:
                break

    # --- Score each candidate ---
    def _cosine(a: np.ndarray, b: np.ndarray) -> float:
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))

    scored: list[dict] = []
    for name in pool[:n_candidates * 2]:
        trend_data = await asyncio.to_thread(deps.dataset.get_trend, name, sex)
        trend = trend_data.get("trend", "unknown")
        origin_data = await asyncio.to_thread(predict_origin, name)

        affinity: float | None = None
        if deps._liked_embeddings:
            cand_emb = np.array(await asyncio.to_thread(deps.vector_search.get_embedding, name))
            pool_k = [
                (_cosine(cand_emb, emb), 1) for emb in deps._liked_embeddings
            ] + [
                (_cosine(cand_emb, emb), 0) for emb in deps._rejected_embeddings
            ]
            pool_k.sort(key=lambda x: x[0], reverse=True)
            top_k = pool_k[:5]
            affinity = sum(lbl for _, lbl in top_k) / len(top_k)

        result = score_name(
            name, trend, preferred_length, preferred_letter, styles or [], affinity
        )
        scored.append({
            "name": name,
            "origin": origin_data["origin"],
            "score": result["total"],
            "score_breakdown": result["scores"],
            "trend": trend,
            "total_count": trend_data.get("total_count", 0),
            "affinity": affinity,
        })

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:n_candidates]


def build_synthesis_prompt(family_context: str, candidates: list[dict]) -> str:
    """Build the single LLM call prompt for the fast pipeline."""
    lines = ["PRE-SCORED CANDIDATES (pick the best 5, write meaning/nickname/why for each):\n"]
    for i, c in enumerate(candidates, 1):
        bd = c.get("score_breakdown", {})
        lines.append(
            f"{i}. {c['name']}"
            f"  origin={c['origin']}"
            f"  trend={c['trend']} (total_uses={c.get('total_count', 0):,})"
            f"  score={c['score']:.2f}"
            f"  (trend={bd.get('trend', 0):.2f} len={bd.get('length', 0):.2f}"
            f" letter={bd.get('letter', 0):.2f} style={bd.get('style', 0):.2f}"
            f" affinity={bd.get('affinity', 0):.2f})"
        )

    return f"{family_context}\n\n" + "\n".join(lines)


async def run_fast_pipeline(data: Any, deps: NameGenDeps, family_context: str = "") -> RankedNamesOutput:
    """Fast alternative to run_smart_pipeline.

    Pre-computes all deterministic data (vector search, scoring, origin) in Python,
    then makes ONE focused LLM call to write meaning/nickname/why and pick the top 5.
    Typically 4-10× faster than the ReAct pipeline.

    Args:
        data: SmartNameRequest-like object with gender, background1, siblings, etc.
        deps: NameGenDeps with vector_search, dataset, session_id, etc.
        family_context: Pre-built family context string (from build_smart_prompt).
                        If empty, a minimal context is built from data fields.
    """
    await deps.emit("Loading preference profile")
    # Load liked/rejected and compute embeddings (no LLM tool round-trip)
    if deps.session_id:
        if deps.db_session is not None:
            from db import get_liked_names as _gln, get_rejected_names as _grn
            liked = _gln(deps.db_session, deps.session_id)
            rejected = _grn(deps.db_session, deps.session_id)
        else:
            from db import engine, get_liked_names as _gln, get_rejected_names as _grn
            from sqlmodel import Session as _Session
            with _Session(engine) as tmp_db:
                liked = _gln(tmp_db, deps.session_id)
                rejected = _grn(tmp_db, deps.session_id)
        deps._liked_embeddings = [
            np.array(deps.vector_search.get_embedding(n)) for n in liked
        ]
        deps._rejected_embeddings = [
            np.array(deps.vector_search.get_embedding(n)) for n in rejected
        ]
        deps._liked_names = list(liked)
        deps._rejected_names = list(rejected)

    await deps.emit("Pre-computing candidates", "scoring with ML models…")
    candidates = await precompute_candidates(
        gender=getattr(data, "gender", "girl"),
        deps=deps,
        cultural_background=getattr(data, "background1", None) or getattr(data, "background2", None),
        siblings=getattr(data, "siblings", None) or [],
        preferred_length=getattr(data, "length", None),
        preferred_letter=getattr(data, "starting_letter", None),
        styles=getattr(data, "styles", None) or [],
        names_to_avoid=set(getattr(data, "names_to_avoid", None) or []),
    )

    if not family_context:
        gender = getattr(data, "gender", "unknown")
        family_context = f"Baby's gender: {gender}"

    synthesis_prompt = build_synthesis_prompt(family_context, candidates)

    await deps.emit("Selecting and enriching top candidates", "LLM synthesis…")
    try:
        result = await synthesis_agent.run(synthesis_prompt)
        return result.output
    except Exception as exc:
        print(f"[agents] synthesis_agent failed ({exc}), using ML fallback", flush=True)
        return _build_fallback_output(candidates)
