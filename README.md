# Baby Name Finder

A web app that recommends baby names that **actually fit a family's constraints** and **learns their taste** as they react to suggestions.

Most "AI name generators" ask an LLM for names and hope. This one inverts that: **code decides which names are valid and how they rank; the LLM only explains them.** That makes the output predictable, testable, and impossible to talk into breaking your rules.

<!-- TODO: add a screenshot or a short screen recording of a full session here -->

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
- **Taste model (`preferences.py`)** scores every candidate from the session's likes and rejections. It blends nearest-neighbour similarity on name embeddings with a naive-Bayes profile over syllables, endings, usage history, and current popularity. Likes are compared against the *average name*, so the model works from likes alone.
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
| Rank the full universe, not a random sample | An early version scored ~100 random names, so the best matches were usually never considered. Measured: AUC 0.82 vs 0.54 (see Evaluation). | Slightly more compute per request (still under a second). |
| Phonetic de-duplication across rounds | Excluding exact names isn't enough: Vivian then Vivianne is a repeat to a human. | Very short phonetic codes are matched exactly to avoid lumping unrelated names. |

## Evaluation

Everything below is reproducible offline (no LLM, database, or OpenSearch): `cd api && uv run python eval/run_eval.py`. Full tables are in [`api/eval/RESULTS.md`](api/eval/RESULTS.md).

**Taste benchmark.** Sixteen simulated parents each have a coherent taste (vintage girls, Latino boys, nickname-style boys, and so on). A trial has the parent "like" a few names from their taste, then each method ranks about 1,500 candidate names; the metrics measure where the parent's *other* names land. 20 trials per cell.

Likes only, 3 liked names (± is standard error across trials in the full tables):

| Method | Hit@10 | Recall@50 | AUC |
|---|---|---|---|
| Random | 0.10 | 0.04 | 0.51 |
| Popularity | 0.19 | 0.11 | 0.78 |
| Embedding similarity only | 0.58 | 0.23 | 0.76 |
| Profile on spelling only | 0.33 | 0.16 | 0.69 |
| Profile + usage history | 0.60 | 0.24 | 0.79 |
| **Full model (profile + usage history + embeddings)** | **0.68** | **0.27** | **0.82** |
| Full model, but scoring only a 100-name random pool | 0.47 | 0.12 | 0.54 |

- *Hit@10*: chance at least one held-out name is in the top 10. *Recall@50*: share of the held-out taste in the top 50. *AUC*: chance a held-out name outranks a random one (0.5 = random).
- Usage-history features (is a name a revival, a faded fad, or a new coinage?) lift the profile model from 0.69 to 0.79 AUC, and combining it with embeddings gives the best result on every metric.
- Scoring only a small random pool throws most of that away (AUC 0.54), which is why the search ranks the whole universe.
- Popularity is a surprisingly strong baseline on AUC (0.78) because the personas lean toward well-known names; it is much worse at putting the right names at the top (Hit@10 0.19).
- Best recovered: sharply defined tastes such as nickname-style boys (AUC 0.95), elegant girls (0.90), short strong boys (0.90). Weakest: vintage boys (0.67), outdoorsy boys (0.71), Irish girls (0.74).

**Guarantee audit.** 300 random scenarios (letter, length, siblings, avoid list, last name, style, likes and rejects), three rounds each, 4,190 names returned, checked by code written independently of the production constraints:

| Check | Result |
|---|---|
| Constraint violations | 0 |
| Exact repeats across rounds | 0 |
| Sound-alike duplicates across rounds | 0 |
| Rounds with fewer than 5 names (over-constrained requests) | 70 of 900 |

**A bug the benchmark found, and how it was fixed.** The first version of the benchmark showed that giving the model *rejections* made ranking worse: with 2 likes and 3 rejects, AUC fell to 0.68 from 0.81 with likes alone. A few rejected names share features (an ending, a length) with names the parent would like, and the model over-penalized them. To fix it without overfitting to personas I wrote myself, I split them into 8 dev and 8 held-out test personas, swept three reject-weighting knobs on the dev set only ([`TUNING.md`](api/eval/TUNING.md)), and then checked on the test set ([`HOLDOUT.md`](api/eval/HOLDOUT.md)):

| Held-out test personas, 3 likes + 3 rejects | AUC | Hit@10 | Recall@50 |
|---|---|---|---|
| Before (rejects at full strength) | 0.756 | 0.617 | 0.260 |
| After (rejects discounted) | 0.832 | 0.698 | 0.338 |
| Rejects ignored entirely | 0.837 | 0.723 | 0.340 |

**A second, stricter benchmark.** The list-based personas have a flaw: only about 20 names per taste are labelled, so a name that genuinely fits but isn't on the list counts as a miss, and "near-miss" rejections can accidentally be real fits. [`rule_benchmark.py`](api/eval/rule_benchmark.py) defines each taste as a rule (for example "3+ syllables and ends in a vowel") over the whole candidate universe, so every name is definitively a member or not, and a true near-miss breaks exactly one clause. Thirteen rule personas, 20 trials per cell, all methods scored on the same trials; full tables in [`RULE_RESULTS.md`](api/eval/RULE_RESULTS.md).

| Rejection handling (3 likes + 3 rejects) | ΔAUC vs ignoring rejects | ΔPrecision@10 |
|---|---|---|
| Discounted (current), random rejects | +0.005 ± 0.0004 | +0.008 ± 0.003 |
| Discounted (current), true near-miss rejects | +0.001 ± 0.001 | +0.002 ± 0.003 |
| Full strength, random rejects | −0.016 ± 0.002 | −0.035 ± 0.007 |
| Full strength, true near-miss rejects | −0.051 ± 0.003 | −0.075 ± 0.008 |

(± is the standard error of the paired difference.)

Reading: the fix is real, since full-strength rejections consistently hurt, but even with perfect labels and exact near-misses this model gets essentially nothing from rejections beyond hard exclusion. That is a limit of the model, not of the benchmark: a feature-profile model can't tell *what distinguishes* a near-miss from the names you like with only three examples. Rejected names are always hard-excluded from results regardless. Better use of rejections would need the user's reasons ("too old-fashioned") or a discriminative model trained on far more feedback.

**A weakness the rule benchmark exposed.** The model is good at tastes it has features for (usage arc: AUC 0.94 for revival names; syllables and length: 0.81 to 0.87) and weak at tastes defined by spelling patterns: double letters (AUC 0.53 to 0.59) and names containing k, z or x (0.61 to 0.62). Its features are first and last letters, two-letter endings, and semantic embeddings; it has no general character-pattern features. That is the clearest next improvement.

**Caveats.** Both benchmarks use invented tastes, so they measure recovering a coherent taste, not real parents' behavior; the rule personas are partly self-referential where the rule uses attributes the model already encodes. Names that fit a persona but aren't on its list count as misses, so absolute recall is low by construction; compare methods against each other, not against 1.0. The usage data covers 1970 to 2021 and is US-centric.

## Things that went wrong (and what I learned)

- **"Mid" suggestions:** liked names like Eleanor, Josephine, and Beatrice produced Sally, Bonnie, and Yvonne. Root cause: a tiny random candidate pool plus a taste model that ignored era. Fixing the pool and adding usage-shape features turned the same input into Evelyn, Genevieve, Adeline, and Clementine.
- **A wrong data assumption:** the "classic = peaked early" style score was measuring nothing because the data starts in 1970. Found by inspecting why every name had a peak year of 2000 or later.
- **Repeats:** liked names topped every round, and nothing tracked what had been shown. Added shown-name tracking, then phonetic variant blocking.
- **Docker image bloat and slow rebuilds:** the default Linux PyTorch wheel pulled about 4 GB of CUDA libraries into a CPU-only service, dependencies were installed without the lockfile, and the embedding model re-downloaded on every code change. Now: CPU-only torch, `uv sync --frozen`, and source copied last.
- **Startup that looked like failure:** first boot embeds about 95k names into OpenSearch, which takes minutes, and the health check gave up first. Fixed the grace period; precomputing the embeddings is the real fix.

## Known limitations

- Ranking is weak with only one or two likes, rejections barely influence ranking beyond hard exclusion, and tastes defined by spelling patterns (double letters, k/z/x) are poorly captured (see Evaluation).
- Elegant, nature-inspired, and international styles are described by the LLM but not scored.
- Origin labels from the classifier are unreliable, so the LLM supplies the displayed origin; LLM etymologies can still be wrong and are worth verifying.
- The usage data is US-centric and starts in 1970.
- A local LLM adds latency (tens of seconds for a full round).
- The evaluation uses synthetic parents, not real user data.

## Run it

Requires Docker, and [Ollama](https://ollama.com) running locally with a model pulled (default `gemma4:latest`).

```bash
cp .env.example .env        # or edit .env: DATABASE_URL, OPENSEARCH_URL, LLM_MODEL, OLLAMA_BASE_URL
docker compose up -d --build
```

- Frontend: http://localhost:3000, API: http://localhost:8000 (set `API_PORT` to change)
- The first start seeds OpenSearch and takes a few minutes; later starts are fast.

### Tests and evaluation

```bash
cd api && uv run --extra dev pytest tests -q          # backend
cd frontend && npx tsc --noEmit && npx eslint .       # frontend
cd api && uv run python eval/run_eval.py              # benchmark + guarantee audit, rewrites eval/RESULTS.md
cd api && uv run python eval/rule_benchmark.py        # rule-based benchmark with complete ground truth (~5 min)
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
frontend/src/       Next.js app
docs/dev-notes.md   original planning notes
```
