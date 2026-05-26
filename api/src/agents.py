"""
Pydantic AI agents for baby name generation.

Two agents:
- basic_name_agent: fast single-shot generation, no tools, no deps → BasicNameOutput
- smart_name_agent: ReAct-style agent with 5 tools → RankedNamesOutput (top 3 candidates)

ReAct loop (smart agent):
  generate_markov_candidates → search_similar_names → get_name_popularity
  → score_name_tool → check_phonetic_clash (if siblings) → RankedNamesOutput

Adding more tools: use @smart_name_agent.tool (see existing tools as examples).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional

from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIChatModel

if TYPE_CHECKING:
    from name_dataset import NameDataset
    from vector_search import VectorSearchService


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


class NameCandidate(BaseModel):
    name: str
    meaning: str
    origin: str
    uniqueness: float = Field(ge=0.0, le=1.0, description="0 = very common, 1 = very rare")
    nickname: str
    score: float = Field(ge=0.0, le=1.0, description="Objective score from score_name_tool")
    score_breakdown: Optional[ScoreBreakdown] = Field(
        default=None,
        description="Per-feature scores from score_name_tool — copy trend/length/letter/style values directly from the tool result"
    )
    why_this_name: str = Field(
        description="1-2 sentences grounded in tool findings (trend, clash check, score)"
    )


class RankedNamesOutput(BaseModel):
    candidates: list[NameCandidate] = Field(
        min_length=3, max_length=3, description="Top 3 candidates ordered best first"
    )


# ---------------------------------------------------------------------------
# Agent deps (injected at call time by app.py)
# ---------------------------------------------------------------------------

@dataclass
class NameGenDeps:
    vector_search: VectorSearchService
    dataset: NameDataset


# ---------------------------------------------------------------------------
# System prompts
# ---------------------------------------------------------------------------

_BASIC_SYSTEM_PROMPT = (
    "You are an expert baby name consultant with deep knowledge of etymology, "
    "cultural traditions, and global naming trends. When given context about a baby, "
    "suggest one perfect name. Be creative — avoid overly common choices unless specifically requested."
)

_SMART_SYSTEM_PROMPT = """\
You are an expert baby name consultant with 5 data tools. \
When given family context you MUST reason step-by-step using your tools BEFORE returning results.

Required reasoning process:
0. If "Previously liked names" appear in the family context, call search_similar_names \
   once for each liked name (up to 3 liked names) to find names in a similar style. \
   Merge these results into your initial candidate pool.
1. Call generate_markov_candidates to get 5 phonetically diverse seed names.
2. Call search_similar_names using a parent name or cultural style as the query \
   to supplement with culturally-matched names. You now have ~8–10 candidates.
3. For each of your top candidates:
   a. Call get_name_popularity to get the trend direction.
   b. Call score_name_tool passing the trend plus any stated preferences \
      (preferred_length, preferred_letter, styles). Copy the tool's returned 'scores' dict \
      values (trend, length, letter, style sub-scores) directly into the candidate's \
      score_breakdown field. Use the 'total' as the candidate's score value.
   c. If siblings are listed, call check_phonetic_clash against each sibling; \
      discard any candidate that clashes.
4. Rank surviving candidates by their score total. Return the top 3 as the \
   `candidates` list, best first.

Each candidate's why_this_name MUST cite tool findings — e.g. \
"scored 0.87 — rising trend, matches 'short' preference, no phonetic clash with Finn". \
Generic praise is not acceptable. Use all 5 tools on every request with rich context. \
Only skip a tool when there is genuinely no applicable input \
(e.g. no siblings → skip check_phonetic_clash).\
"""


# ---------------------------------------------------------------------------
# Agents
# ---------------------------------------------------------------------------

basic_name_agent = Agent(
    OpenAIChatModel("gpt-4o-mini"),
    output_type=BasicNameOutput,
    system_prompt=_BASIC_SYSTEM_PROMPT,
)

smart_name_agent: Agent[NameGenDeps, RankedNamesOutput] = Agent(
    OpenAIChatModel("gpt-4o-mini"),
    output_type=RankedNamesOutput,
    deps_type=NameGenDeps,
    system_prompt=_SMART_SYSTEM_PROMPT,
)


# ---------------------------------------------------------------------------
# Tools — registered on smart_name_agent
# ---------------------------------------------------------------------------

@smart_name_agent.tool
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
    results = ctx.deps.vector_search.search(
        query, sex.upper() if sex else None, min(max(top_k, 1), 15)
    )
    return [
        {"name": r.name, "sex": r.sex, "count": r.count, "score": round(r.score, 3)}
        for r in results
    ]


@smart_name_agent.tool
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
    return ctx.deps.dataset.get_trend(name, sex)


@smart_name_agent.tool
def check_phonetic_clash(
    ctx: RunContext[NameGenDeps],
    name_a: str,
    name_b: str,
) -> dict:
    """Check if two names sound too similar when spoken aloud (phonetic clash detection).

    Use this when siblings are listed — a candidate that sounds like a sibling's name
    causes everyday confusion. Compares Metaphone codes, Soundex codes, and
    Jaro-Winkler string similarity.

    Args:
        name_a: The candidate baby name to evaluate.
        name_b: A sibling's name to compare against.

    Returns:
        Clash assessment with metaphone_match, soundex_match, jaro_winkler score,
        boolean clashes verdict, and a plain-English reason.
    """
    import jellyfish

    meta_a = jellyfish.metaphone(name_a)
    meta_b = jellyfish.metaphone(name_b)
    soundex_a = jellyfish.soundex(name_a)
    soundex_b = jellyfish.soundex(name_b)
    similarity = jellyfish.jaro_winkler_similarity(name_a.lower(), name_b.lower())

    clashes = (meta_a == meta_b) or (soundex_a == soundex_b) or (similarity > 0.82)

    if meta_a == meta_b:
        reason = f"Same Metaphone code ({meta_a}) — names sound identical"
    elif soundex_a == soundex_b:
        reason = f"Same Soundex code ({soundex_a}) — names are phonetically equivalent"
    elif similarity > 0.82:
        reason = f"High string similarity ({similarity:.2f}) — easily confused when called"
    else:
        reason = f"No significant clash (Jaro-Winkler: {similarity:.2f})"

    return {
        "name_a": name_a,
        "name_b": name_b,
        "metaphone_a": meta_a,
        "metaphone_b": meta_b,
        "soundex_match": soundex_a == soundex_b,
        "jaro_winkler": round(similarity, 3),
        "clashes": clashes,
        "reason": reason,
    }


@smart_name_agent.tool
def generate_markov_candidates(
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
    import pickle
    import pathlib

    pkl = (
        "female_model.pkl"
        if gender.lower() in ("girl", "female", "f")
        else "male_model.pkl"
    )
    path = pathlib.Path(__file__).parent / "train" / pkl
    with open(path, "rb") as f:
        model = pickle.load(f)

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


@smart_name_agent.tool
def score_name_tool(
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

    Args:
        name: The candidate baby name.
        trend: Trend from get_name_popularity — "rising", "stable", "falling", or "unknown".
        preferred_length: "short", "medium", "long", or "" for no preference.
        preferred_letter: Single letter the name must start with, or "" for none.
        styles: Style tags from family context, e.g. ["short_and_punchy", "classic"].

    Returns:
        Dict with keys: name, scores (breakdown dict), total (float 0–1).
    """
    from model_source.statistical_model import score_name

    return score_name(
        name,
        trend,
        preferred_length or None,
        preferred_letter or None,
        styles,
    )
