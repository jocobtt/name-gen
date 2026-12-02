# Baby Name Finder

A web app that recommends baby names that **fit a family's constraints** and **learns their taste** as they react to suggestions.

Most "AI name generators" ask an LLM for names and hope. This one inverts that: **code decides which names are valid and how they rank; the LLM only explains them.** The rules are enforced in code, so even a hijacked model can't put a name that breaks them on screen.

![A results round: five ranked names with origin, fit score, meaning and nickname, plus the refine chat](docs/screenshot.jpg)

*One round for a made-up family: names are chosen by code and ranked against the family's constraints; the LLM only wrote the descriptions.*

**Reviewing this repo?** Start with [`docs/DESIGN.md`](docs/DESIGN.md): the decisions I would defend, what I got wrong, how a ranker change is judged, and an index of every claim below with the command that reproduces it.

## Results

**How the evaluation works.** There are no real users yet, so I test against *simulated parents*. Each one has a clear taste, defined as a rule over names (for example "vintage girls' names" or "short, strong boys' names"). A test works like this:

1. The simulated parent "likes" two to five names that fit their taste.
2. The app ranks about 1,500 candidate names.
3. The score is where the parent's *other* matching names land. If they're near the top, the ranking worked.

The same test runs on simple alternatives (random, most popular, embeddings only) so the full model has something to beat. It is "offline" because it needs no LLM, database or OpenSearch, just the public name dataset (`cd api && uv run python eval/run_eval.py`). The one exception is the code-vs-LLM comparison, which needs Ollama. The metrics are defined under the taste benchmark below.

**Code vs the LLM choosing names.** The central design claim, tested: 40 random parents × 3 rounds, with `gemma4:latest` told every constraint in plain language, versus the pipeline. Both are scored by an independent checker ([`BASELINE_LLM.md`](api/eval/BASELINE_LLM.md)).

| | Pipeline | LLM only |
|---|---|---|
| Hard-constraint violations | 0 / 542 | 82 / 571 (14.4%) |
| Not an established name | 0 / 542 | 77 / 571 (13.5%) |
| Repeats (exact or sound-alike) across rounds | 0 | 54 |
| **Clean rounds** (5 names, no problem of any kind) | 108 / 120 (90%) | 39 / 120 (32%) |

The pipeline's 12 unclean rounds are over-constrained requests that return fewer than 5 names; the LLM fills those rounds by breaking rules instead. One model, one prompt, one run; it measures constraint-following, not which names taste better.

**Taste benchmark.** Sixteen simulated parents each have a coherent taste (vintage girls, Latino boys, nickname-style boys, ...). A parent "likes" three names, each method ranks about 1,500 candidates, and the metrics measure where the parent's *other* names land. 20 trials per cell; standard errors and other numbers of likes in [`RESULTS.md`](api/eval/RESULTS.md).

| Method (3 liked names) | Hit@10 | Recall@50 | AUC |
|---|---|---|---|
| Random | 0.10 | 0.04 | 0.51 |
| Popularity | 0.19 | 0.11 | 0.78 |
| Embedding similarity only | 0.58 | 0.23 | 0.76 |
| Profile + usage history | 0.68 | 0.27 | 0.81 |
| **Full model (profile + usage history + embeddings)** | **0.72** | **0.29** | **0.83** |
| Full model, scoring only a 100-name random pool | 0.47 | 0.13 | 0.54 |

*Hit@10*: chance that at least one of the parent's other names is in the top 10. *Recall@50*: share of the parent's other names found in the top 50. *AUC*: chance a matching name outranks a random one (0.5 is random, 1.0 is perfect). Names that fit a taste but aren't on the persona's list count as misses, so compare rows with each other, not with 1.0.

**More results** (each links to its full table):

- **Guarantee audit:** 300 random scenarios × 3 rounds, 4,190 names, 0 constraint violations, 0 repeats, 0 sound-alike duplicates ([`RESULTS.md`](api/eval/RESULTS.md)). The audit sets no heritage; heritage-listed names may have 100 recorded uses instead of 1,000.
- **Rejections:** at full strength they made ranking worse (held-out AUC 0.731 vs 0.831 ignoring them); discounted, tuned on dev personas only, 0.826 ([`TUNING.md`](api/eval/TUNING.md), [`HOLDOUT.md`](api/eval/HOLDOUT.md)). With true near-misses they add almost nothing beyond hard exclusion (+0.002 AUC, [`RULE_RESULTS.md`](api/eval/RULE_RESULTS.md)).
- **Spelling features:** +0.061 AUC on dev, +0.098 on held-out personas, −0.003 on the original ones ([`SPELLING_PRIOR.md`](api/eval/SPELLING_PRIOR.md)). **Pre-1970 history:** vintage boys 0.70 → 0.79, one persona worse ([`HISTORY.md`](api/eval/HISTORY.md)).
- **Learning within a session:** over six rounds a simulated parent finds 25.6 fitting names of 30, against 20.9 for a model frozen on the first two likes ([`SESSIONS.md`](api/eval/SESSIONS.md)).
- **Against a trained ranker:** logistic regression on the same features is behind by 0.032 to 0.013 AUC (2 to 5 likes), closing as likes accumulate ([`BASELINE_RANKER.md`](api/eval/BASELINE_RANKER.md)).
- **The score that ships:** a fixed 10% trend term cost about 0.05 AUC and was replaced by a learned feature ([`DEPLOYED_SCORE.md`](api/eval/DEPLOYED_SCORE.md)).
- **Chat agent under attack:** tests assume the model is compromised (invented names, avoid-list bypasses, hostile arguments, a 60-seed fuzz); no card broke a base constraint ([`test_refine_adversarial.py`](api/tests/test_refine_adversarial.py)). An invented name in reply prose is not caught.
- **Origin labels:** the classifier is right 52% of the time on 50 easy held-out names, the LLM 98%, so the LLM supplies the displayed origin ([`ORIGIN.md`](api/eval/ORIGIN.md)).
- **CI gate:** [`smoke.py`](api/eval/smoke.py) runs in about 35 s on every push (zero violations and repeats over 60 scenarios, a floor on rule-persona AUC, learning must beat a frozen model) and fails when the ranker is replaced with random scores.

**Improving from real use.** Every shown name is logged with its rank and score, and each request with a trace (never the family's names). Optional exploration (`EXPLORE_EPSILON`) makes the ranking a randomized experiment. [`replay.py`](api/eval/replay.py), [`offpolicy.py`](api/eval/offpolicy.py) and [`promote.py`](api/eval/promote.py) then compare a candidate ranker with the deployed one, using intervals calibrated on synthetic logs ([`REPLAY_CALIBRATION.md`](api/eval/REPLAY_CALIBRATION.md)), and give no verdict below 25 sessions. There is no real-user traffic yet, so no ranker change has been decided this way. Details: [`docs/OBSERVABILITY.md`](docs/OBSERVABILITY.md).

**Caveats.** Benchmarks use invented tastes, so they measure recovering a coherent taste, not real parents' behavior.

## Design decisions

| Decision | Why | Trade-off |
|---|---|---|
| LLM writes text only; code picks names | LLMs invent names, ignore constraints, and are slow as selectors. Code is fast, testable, deterministic. | Styles with no objective signal (elegant, nature-inspired) are described, not scored. |
| Constraints enforced in code at every exit | A prompt is a request; a filter is a guarantee. The chat agent's output is re-validated before display. | More code than "just prompt it". |
| Naive Bayes against a background, with clipping and discounted rejections | Works from likes alone with tiny samples, and is explainable. Clipping stops one coincidence (a shared 2-letter ending) dominating; discounting fixed a measured regression. | Less expressive than a trained ranker; needs more likes to get sharp. |
| Usage *shape* features, not "peak year" | The data covers 1970 to 2021, so "peaked early" is meaningless. Instead: in use in the 1970s, and where it is now. Separates revivals (Eleanor) from faded fads (Sally). | Heuristic thresholds, tuned by inspection. |
| Rank the full universe, not a random sample | Scoring ~100 random names rarely considered the best matches. Measured: AUC 0.83 vs 0.54. | Slightly more compute (still under a second). |
| Phonetic de-duplication across rounds | Vivian then Vivianne is a repeat to a human. | Very short phonetic codes match exactly to avoid lumping unrelated names. |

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

- **Constraints (`constraints.py`):** hard filters, not prompt text: starting letter, syllable count (CMUdict), siblings (same name, same first letter, rhymes/phonetic clashes), last-name clash, avoid/rejected lists, and a "real name" floor from 50 years of usage data.
- **Taste model (`preferences.py`):** blends nearest-neighbour similarity on name embeddings with a naive-Bayes profile over syllables, endings, spelling structure, usage history and current popularity. Likes are compared against the *average name*, so it works from likes alone.
- **Candidate search (`agents.py`):** cheaply ranks the whole filtered universe (about 1,500 names per gender), then fully scores the best. Neighbours of liked names and LLM-suggested names for a stated heritage are added as extra seeds.
- **LLM (local Ollama):** writes the meaning, nickname and "why" for the final five. If it's unreachable the app still returns valid, ranked names with plain-text reasons.
- **Refine chat (`refine.py`):** a tool-using agent over the same search. It can tighten length, letter and style but not loosen base constraints, and a name only reaches the screen through a validated tool result.

## Things that went wrong

- **Benchmarking the component, not what shipped:** the fixed trend term in the deployed score was never exercised by a benchmark, and cost about 0.05 AUC once measured. See [`DESIGN.md`](docs/DESIGN.md).
- **"Mid" suggestions:** liked names like Eleanor and Josephine produced Sally and Bonnie, from a tiny random candidate pool and a taste model that ignored era. Fixing the pool and adding usage-shape features gave Evelyn, Genevieve, Adeline.
- **A wrong data assumption:** the "classic = peaked early" score measured nothing because the data starts in 1970. Found by asking why every name peaked after 2000.
- **Repeats:** nothing tracked what had been shown, so likes topped every round. Added shown-name tracking, then phonetic variant blocking.
- **Docker bloat and slow startup:** default PyTorch pulled about 4 GB of CUDA into a CPU-only service, and first boot embedded ~95k names (4.5 minutes) past the health check. Now CPU-only torch, `uv sync --frozen`, and only the 8,091 showable names are indexed: ready 37 s after container start from a fresh clone. The similar-names panel can't surface rare names (`--min-count 0` restores the full index).

## Known limitations

- Ranking is weak with one or two likes; rejections barely influence ranking beyond hard exclusion.
- Elegant, nature-inspired and international styles are described by the LLM but not scored.
- LLM meanings and etymologies are unmeasured and can be wrong. The chat agent's reply prose is only guarded against real names it wasn't given.
- The usage data is US-centric and starts in 1970 (pre-1970 counts add two coarse features).
- A local LLM dominates latency: candidate search takes about 0.1 s, the description call a median of 29 s with `gemma4:latest` (42 s p95, 2 of 11 runs unusable and replaced by ML-written reasons) or 42 s with `qwen3:8b` ([`LATENCY.md`](api/eval/LATENCY.md)).
- Evaluation uses synthetic parents, not real user data.
- Two recent scoring rules (heritage slots, "too common / too unusual" reject reasons) were set from one real session and are untested against likes.
- No authentication: a session id is the only credential. Fine for local use, not for a public deployment.

## Run it

Requires Docker and [Ollama](https://ollama.com) on the host (containers reach it at `host.docker.internal:11434`).

```bash
ollama pull gemma4:latest   # or any model; set LLM_MODEL in .env to match
cp .env.example .env        # set a real POSTGRES_PASSWORD (and the same password inside DATABASE_URL)
docker compose up -d --build
```

Frontend: http://localhost:3000, API: http://localhost:8000 (`FRONTEND_PORT` / `API_PORT` in `.env`). The first start embeds about 8k names into OpenSearch, so the API reports unhealthy for roughly 40 s. If the LLM is unreachable, recommendations still work with plain explanations; the refine chat needs it.

**Tests and evaluation**

```bash
cd api && uv run --extra dev pytest tests -q          # backend
cd frontend && npx tsc --noEmit && npx eslint .       # frontend
cd api && uv run python eval/run_eval.py              # taste benchmark + guarantee audit
cd api && uv run python eval/smoke.py                 # the fast regression gate CI runs
```

The other benchmarks (rule personas, spelling, history, session simulation, replay, calibration) and the command for each are listed in [`docs/DESIGN.md`](docs/DESIGN.md#where-the-evidence-is).

## Stack and layout

FastAPI, pydantic-ai, Ollama, sentence-transformers, OpenSearch, Postgres (SQLModel), scikit-learn, PyTorch (character model for heritage names), Next.js 16, React, Tailwind, Docker Compose.

```
api/src/            app.py (endpoints), constraints.py, preferences.py, agents.py, refine.py,
                    phonetics.py, name_dataset.py
api/tests/          backend tests
api/eval/           benchmarks, guarantee audit, replay tooling, and their result tables
frontend/src/       Next.js app
DATA.md             data sources, licenses, how each model file is built
docs/DESIGN.md      decisions, mistakes, how changes are judged, evidence index
docs/OBSERVABILITY.md  what is logged per request and how it feeds the improvement loop
```
