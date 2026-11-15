# Baby Name Finder

A web app that recommends baby names that **actually fit a family's constraints** and **learns their taste** as they react to suggestions.

Most "AI name generators" ask an LLM for names and hope. This one inverts that: **code decides which names are valid and how they rank; the LLM only explains them.** That makes the output predictable and testable, and the rules are enforced in code, so a hijacked model can't put a name that breaks them on screen (see the chat-agent tests below).

![A results round: five ranked names with origin, fit score, meaning and nickname, plus the refine chat](docs/screenshot.jpg)

*One round for a made-up family: names are chosen by code and ranked against the family's constraints; the LLM only wrote the descriptions.*

**Short on time?** [`docs/DESIGN.md`](docs/DESIGN.md) is a short version of this page: the decisions I would defend, what I got wrong, how a ranker change is judged, and where the evidence for each claim lives.

## What it does

1. You describe the family: gender, last name, siblings, heritage, style, length, starting letter, names to avoid.
2. It returns five ranked names with meaning, nickname, and a "why this name" note.
3. You like or reject names. Rejected names never come back; likes teach the ranking what you respond to.
4. You can keep asking for more (no repeats), or chat: *"more like Eleanor but shorter"*, *"what about Clara?"*, *"nothing starting with M"*.

## How it works

```mermaid
flowchart LR
    UI[Next.js UI] -->|SSE stream| API[FastAPI]
    API --> C[Hard constraints<br/>siblings, last name, letter,<br/>length, avoid list, real-name check]
    API --> P[Taste model<br/>embedding kNN + feature profile]
    C --> S[Candidate search<br/>whole name universe]
    P --> S
    S --> R[Ranked top 5]
    R -->|names + data| L[LLM: meaning, nickname, why]
    L --> UI
    API <--> PG[(Postgres<br/>sessions, likes, shown names)]
    API <--> OS[(OpenSearch<br/>name embeddings)]
```

**The pipeline, per request**

- **Constraints (`constraints.py`)** are hard filters, not prompt text: starting letter, syllable count (CMUdict), siblings (same name, same first letter, rhymes/phonetic clashes), last-name clash, the avoid/rejected lists, and a "is this a real name" floor from 50 years of usage data.
- **Taste model (`preferences.py`)** scores every candidate from the session's likes and rejections. It blends nearest-neighbour similarity on name embeddings with a naive-Bayes profile over syllables, endings, spelling structure (double letters, vowel/consonant shape, uncommon letters), usage history, and current popularity. Likes are compared against the *average name*, so the model works from likes alone.
- **Candidate search (`agents.py`)** ranks the whole filtered name universe cheaply (about 1,500 names per gender after the real-name and recent-use filters), then runs the full scoring on the best candidates. Neighbours of liked names and, if a heritage was given, LLM-suggested traditional names are added as extra seeds.
- **LLM (local Ollama)** receives the final five names and writes the human-readable parts. If it's unreachable, the app still returns valid, ranked names with plain-text reasons.
- **Refine chat (`refine.py`)** is a tool-using agent over the same search. It can tighten length, letter, and style, but cannot loosen the family's base constraints, and a name can only reach the screen through a validated tool result.

## Design decisions and trade-offs

| Decision | Why | Trade-off |
|---|---|---|
| LLM writes text only; code picks names | LLMs invent names, ignore constraints, and are slow as selectors. Code is fast, testable, and deterministic. | Styles with no objective signal (elegant, nature-inspired) can't be scored, only described. |
| Constraints enforced in code at every exit | A prompt is a request; a filter is a guarantee. The chat agent's output is re-validated before display. | More code than "just prompt it". |
| Naive Bayes against a background, with per-feature clipping and discounted rejections | Works with only likes, handles tiny sample sizes, and is explainable. Clipping stops one coincidence (a shared 2-letter ending) from dominating; discounting rejections fixed a measured regression. | Less expressive than a trained ranker; needs more likes to get sharp. |
| Usage *shape* features, not "peak year" | The dataset only covers 1970 to 2021, so "peaked early" is meaningless. Instead: was the name in use in the 1970s, and where is it now? This separates revivals (Eleanor) from faded fads (Sally) and new coinages. | Heuristic thresholds; tuned by inspection, not yet by a benchmark. |
| Rank the full universe, not a random sample | An early version scored ~100 random names, so the best matches were usually never considered. Measured: AUC 0.83 vs 0.54 (see Evaluation). | Slightly more compute per request (still under a second). |
| Phonetic de-duplication across rounds | Excluding exact names isn't enough: Vivian then Vivianne is a repeat to a human. | Very short phonetic codes are matched exactly to avoid lumping unrelated names. |

## Evaluation

The benchmarks need no LLM, database or OpenSearch (only the public name dataset, downloaded once): `cd api && uv run python eval/run_eval.py`. Every claim below links to its full table; [`docs/DESIGN.md`](docs/DESIGN.md) indexes them with the command that reproduces each.

**Taste benchmark.** Sixteen simulated parents each have a coherent taste (vintage girls, Latino boys, nickname-style boys, ...). The parent "likes" three names from their taste, each method ranks about 1,500 candidates, and the metrics measure where the parent's *other* names land. 20 trials per cell; full tables, standard errors and other numbers of likes in [`RESULTS.md`](api/eval/RESULTS.md).

| Method (3 liked names) | Hit@10 | Recall@50 | AUC |
|---|---|---|---|
| Random | 0.10 | 0.04 | 0.51 |
| Popularity | 0.19 | 0.11 | 0.78 |
| Embedding similarity only | 0.58 | 0.23 | 0.76 |
| Profile + usage history | 0.68 | 0.27 | 0.81 |
| **Full model (profile + usage history + embeddings)** | **0.72** | **0.29** | **0.83** |
| Full model, scoring only a 100-name random pool | 0.47 | 0.13 | 0.54 |

*Hit@10*: chance a held-out name is in the top 10. *Recall@50*: share of the held-out taste in the top 50. *AUC*: chance a held-out name outranks a random one. Strongest on sharply defined tastes (nickname-style boys 0.96), weakest on Irish girls (0.69).

**Code vs the LLM choosing names.** The central design claim, tested: 40 random parents × 3 rounds, with `gemma4:latest` told every constraint in plain language and asked for names, versus the pipeline. Both are scored by an independent checker ([`BASELINE_LLM.md`](api/eval/BASELINE_LLM.md)).

| | Pipeline | LLM only |
|---|---|---|
| Hard-constraint violations | 0 / 542 | 82 / 571 (14.4%) |
| Not an established name | 0 / 542 | 77 / 571 (13.5%) |
| Repeats (exact or sound-alike) across rounds | 0 | 54 |
| **Clean rounds** (5 names, no problem of any kind) | 108 / 120 (90%) | 39 / 120 (32%) |

The pipeline's 12 unclean rounds are over-constrained requests that return fewer than 5 names; the LLM fills those rounds by breaking rules instead. One model, one prompt, one run.

**Other results**

- **Guarantee audit:** 300 random scenarios × 3 rounds, 4,190 names, 0 constraint violations, 0 repeats, 0 sound-alike duplicates ([`RESULTS.md`](api/eval/RESULTS.md)). Exception: names the LLM lists for a stated heritage may have 100 recorded uses instead of 1,000, and the audit sets no heritage.
- **Rejections:** at full strength they made ranking worse (held-out AUC 0.731 against 0.831 ignoring them); discounted, tuned on dev personas only, 0.826 ([`TUNING.md`](api/eval/TUNING.md), [`HOLDOUT.md`](api/eval/HOLDOUT.md)). A stricter benchmark with complete ground truth ([`RULE_RESULTS.md`](api/eval/RULE_RESULTS.md)) shows rejections now add almost nothing beyond hard exclusion (+0.002 AUC with true near-misses): a limit of the model with three examples.
- **Spelling features** (double letters, rare letters, vowel shape), added after the rule benchmark exposed them as a blind spot: +0.061 AUC on dev, +0.098 on held-out test, at a cost of −0.003 AUC on the original personas ([`SPELLING_PRIOR.md`](api/eval/SPELLING_PRIOR.md)).
- **Pre-1970 history** (SSA counts from 1880): vintage boys 0.70 → 0.79, dev +0.027, held-out test +0.004, one persona worse ([`HISTORY.md`](api/eval/HISTORY.md)).
- **Learning within a session:** over six rounds a simulated parent finds 25.6 fitting names of 30 with the learning model against 20.9 for a model frozen on the first two likes ([`SESSIONS.md`](api/eval/SESSIONS.md)).
- **Against a trained ranker:** logistic regression on the same features is behind by 0.032 to 0.013 AUC (2 to 5 likes), closing as likes accumulate ([`BASELINE_RANKER.md`](api/eval/BASELINE_RANKER.md)).
- **The score that ships, not just the taste model:** a fixed 10% trend term cost about 0.05 AUC and was replaced by a learned feature ([`DEPLOYED_SCORE.md`](api/eval/DEPLOYED_SCORE.md)).
- **Chat agent under attack:** tests assume the model is compromised (names no tool returned, avoid-list bypasses, hostile arguments, a 60-seed fuzz); no card broke a base constraint ([`test_refine_adversarial.py`](api/tests/test_refine_adversarial.py)). An invented name in reply prose is not caught.
- **Origin labels:** the classifier is right 52% of the time on 50 easy held-out names, the LLM 98%, so the LLM supplies the displayed origin ([`ORIGIN.md`](api/eval/ORIGIN.md)).
- **CI gate:** [`smoke.py`](api/eval/smoke.py) runs in about 35 s on every push: zero violations and repeats across 60 scenarios, a floor on rule-persona AUC (0.78; measured 0.81), and learning must beat the frozen model. It fails when the ranker is replaced with random scores.

**Improving from real use.** Every shown name is logged with its rank and deployed score, and each request with a trace (stages, latency, whether the LLM step fell back), never the family's names. Optional exploration (`EXPLORE_EPSILON`) turns the ranking into a randomized experiment. [`replay.py`](api/eval/replay.py), [`offpolicy.py`](api/eval/offpolicy.py) and [`promote.py`](api/eval/promote.py) compare a candidate ranker with the deployed one and return a decision, using intervals calibrated on synthetic logs with known truth ([`REPLAY_CALIBRATION.md`](api/eval/REPLAY_CALIBRATION.md)): no verdict below 25 sessions. A run through the real stack found the replay's rebuilt ranker matched the app on only 3 of its top 5 names, so it now uses the logged score. There is no real-user traffic yet, so no ranker change has been decided this way. Design and limits: [`docs/OBSERVABILITY.md`](docs/OBSERVABILITY.md).

**Caveats.** All benchmarks use invented tastes, so they measure recovering a coherent taste, not real parents' behavior. Names that fit a persona but are not on its list count as misses, so compare methods with each other, not with 1.0. The usage data is US-centric.

## Things that went wrong (and what I learned)

- **"Mid" suggestions:** liked names like Eleanor, Josephine, and Beatrice produced Sally, Bonnie, and Yvonne. Root cause: a tiny random candidate pool plus a taste model that ignored era. Fixing the pool and adding usage-shape features turned the same input into Evelyn, Genevieve, Adeline, and Clementine.
- **A wrong data assumption:** the "classic = peaked early" style score was measuring nothing because the data starts in 1970. Found by inspecting why every name had a peak year of 2000 or later.
- **Repeats:** liked names topped every round, and nothing tracked what had been shown. Added shown-name tracking, then phonetic variant blocking.
- **Docker image bloat and slow rebuilds:** the default Linux PyTorch wheel pulled about 4 GB of CUDA libraries into a CPU-only service, dependencies were installed without the lockfile, and the embedding model re-downloaded on every code change. Now: CPU-only torch, `uv sync --frozen`, and source copied last.
- **Startup that looked like failure:** first boot embedded all ~95k name-sex pairs into OpenSearch (about 4.5 minutes) and the health check gave up first. Fixed the grace period, then fixed the cause: names under 1,000 recorded uses can never be shown (the real-name floor), so only the 8,091 that can are indexed, which is 12x less to embed. Measured from a fresh clone on a laptop (images already built): seeding took 28 s and the API was ready 37 s after the container started. The cost: the similar-names panel can't surface rare names (`--min-count 0` restores the full index).

## Known limitations

- Ranking is weak with only one or two likes, rejections barely influence ranking beyond hard exclusion, and the spelling-pattern features trade a small regression on usage-driven tastes for large gains on spelling-driven ones (see Evaluation).
- Elegant, nature-inspired, and international styles are described by the LLM but not scored.
- The origin classifier is right about half the time on held-out names (52%), so the LLM supplies the displayed origin (98% on the same names); the classifier still feeds the taste model and the taste summary. LLM etymologies and meanings are unmeasured and can be wrong.
- The chat agent's reply text is guarded only against recommending real names it wasn't given; an invented name in prose is not detected.
- The usage data is US-centric; the main dataset starts in 1970, with pre-1970 counts added only as two coarse features.
- A local LLM dominates latency. Measured on a laptop (11 runs per model, [`LATENCY.md`](api/eval/LATENCY.md)): candidate search takes about 0.1 s, the single description-writing call takes a median of 29 s with `gemma4:latest` (42 s at p95) or 42 s with `qwen3:8b`. `gemma4` failed to produce usable descriptions in 2 of 11 runs, which fell back to plain ML-written reasons; `qwen3:8b` had none.
- The evaluation uses synthetic parents, not real user data.
- There is no authentication: a session id is the only credential, so anyone who has one can read or erase that session. Fine for local use, not for a public deployment.
- Two recent scoring rules were set by looking at one real session and are not yet tested against likes: each stated heritage is guaranteed its best two LLM-listed names that the origin classifier agrees with, and "too common" / "too unusual" reject reasons lower names of similar popularity. The trend term in the score is now learned from likes rather than fixed ([`DEPLOYED_SCORE.md`](api/eval/DEPLOYED_SCORE.md)).

## Run it

Requires Docker and [Ollama](https://ollama.com) running on the host (the containers reach it at `host.docker.internal:11434`).

```bash
ollama pull gemma4:latest   # or any model; set LLM_MODEL in .env to match
cp .env.example .env        # then set a real POSTGRES_PASSWORD (and the same password inside DATABASE_URL)
docker compose up -d --build
```

- Frontend: http://localhost:3000, API: http://localhost:8000 (set `API_PORT` / `FRONTEND_PORT` in `.env` to change)
- The first start embeds about 8k names into OpenSearch (the API reports unhealthy until it finishes, measured at 37 s on a laptop from a fresh clone, down from about 4.5 minutes); later starts are fast.
- If the LLM is unreachable, recommendations still work with plain ML-generated explanations (heritage seeding is skipped); the refine chat needs it.

### Tests and evaluation

```bash
cd api && uv run --extra dev pytest tests -q          # backend
cd frontend && npx tsc --noEmit && npx eslint .       # frontend
cd api && uv run python eval/run_eval.py              # benchmark + guarantee audit, rewrites eval/RESULTS.md
cd api && uv run python eval/rule_benchmark.py        # rule-based benchmark with complete ground truth (~5 min)
cd api && uv run python eval/spelling_eval.py         # spelling-feature ablation and regression check
cd api && uv run python eval/history_eval.py         # pre-1970 history features: dev/test split + regression check
cd api && uv run python eval/session_sim.py           # closed-loop sessions: does it improve as the parent reacts (~5 min)
cd api && uv run python eval/smoke.py                 # the fast regression gate CI runs
cd api && uv run python eval/replay.py --simulate 60 --db sqlite:///scratch.db   # replay on synthetic sessions
cd api && uv run python eval/replay_calibration.py    # how often the replay comparison is wrong (~40 s)
```

## Stack

FastAPI, pydantic-ai, Ollama, sentence-transformers, OpenSearch, Postgres (SQLModel), scikit-learn, PyTorch (character model for heritage names), Next.js 16, React, Tailwind, Docker Compose.

## Layout

```
api/src/
  app.py            HTTP + streaming endpoints
  constraints.py    hard filters
  preferences.py    taste model
  agents.py         candidate search, fast pipeline, LLM blurbs
  refine.py         chat refinement agent
  phonetics.py      sibling / sound-alike checks
  name_dataset.py   usage statistics per name
api/tests/          backend tests
api/eval/           offline benchmark and guarantee audit
DATA.md             data sources, licenses, and how each model file is built
docs/DESIGN.md      decisions, mistakes, how changes are judged, evidence index
docs/OBSERVABILITY.md  what is logged per request and how it feeds the improvement loop
frontend/src/       Next.js app
```
