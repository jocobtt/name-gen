# Baby Name Finder

A web app that recommends baby names that **actually fit a family's constraints** and **learns their taste** as they react to suggestions.

Most "AI name generators" ask an LLM for names and hope. This one inverts that: **code decides which names are valid and how they rank; the LLM only explains them.** That makes the output predictable and testable, and the rules are enforced in code, so a hijacked model can't put a name that breaks them on screen (see the chat-agent tests below).

![A results round: five ranked names with origin, fit score, meaning and nickname, plus the refine chat](docs/screenshot.jpg)

*One round for a made-up family: names are chosen by code and ranked against the family's constraints; the LLM only wrote the descriptions.*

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
| Rank the full universe, not a random sample | An early version scored ~100 random names, so the best matches were usually never considered. Measured: AUC 0.82 vs 0.54 (see Evaluation). | Slightly more compute per request (still under a second). |
| Phonetic de-duplication across rounds | Excluding exact names isn't enough: Vivian then Vivianne is a repeat to a human. | Very short phonetic codes are matched exactly to avoid lumping unrelated names. |

## Evaluation

Everything below is reproducible without an LLM, database, or OpenSearch (the only download is the public name dataset from Hugging Face, cached after the first run): `cd api && uv run python eval/run_eval.py`. Full tables are in [`api/eval/RESULTS.md`](api/eval/RESULTS.md).

**Taste benchmark.** Sixteen simulated parents each have a coherent taste (vintage girls, Latino boys, nickname-style boys, and so on). A trial has the parent "like" a few names from their taste, then each method ranks about 1,500 candidate names; the metrics measure where the parent's *other* names land. 20 trials per cell.

Likes only, 3 liked names (± is standard error across trials in the full tables):

| Method | Hit@10 | Recall@50 | AUC |
|---|---|---|---|
| Random | 0.10 | 0.04 | 0.51 |
| Popularity | 0.19 | 0.11 | 0.78 |
| Embedding similarity only | 0.58 | 0.23 | 0.76 |
| Profile without usage history | 0.34 | 0.16 | 0.70 |
| Profile + usage history | 0.68 | 0.27 | 0.81 |
| **Full model (profile + usage history + embeddings)** | **0.70** | **0.29** | **0.83** |
| Full model, but scoring only a 100-name random pool | 0.47 | 0.13 | 0.54 |

- *Hit@10*: chance at least one held-out name is in the top 10. *Recall@50*: share of the held-out taste in the top 50. *AUC*: chance a held-out name outranks a random one (0.5 = random).
- Usage-history features (is a name a revival, a faded fad, or a new coinage?) lift the profile model from 0.70 to 0.81 AUC, and combining it with embeddings gives the best result on every metric.
- Scoring only a small random pool throws most of that away (AUC 0.54), which is why the search ranks the whole universe.
- Popularity is a surprisingly strong baseline on AUC (0.78) because the personas lean toward well-known names; it is much worse at putting the right names at the top (Hit@10 0.19).
- Best recovered: sharply defined tastes such as nickname-style boys (AUC 0.96), short strong boys (0.90), vintage girls (0.90). Weakest: Irish girls (0.70), outdoorsy boys (0.71), vintage boys (0.76).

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
| Before (rejects at full strength) | 0.732 | 0.615 | 0.229 |
| After (rejects discounted) | 0.830 | 0.708 | 0.329 |
| Rejects ignored entirely | 0.834 | 0.715 | 0.337 |

**A second, stricter benchmark.** The list-based personas have a flaw: only about 20 names per taste are labelled, so a name that genuinely fits but isn't on the list counts as a miss, and "near-miss" rejections can accidentally be real fits. [`rule_benchmark.py`](api/eval/rule_benchmark.py) defines each taste as a rule (for example "3+ syllables and ends in a vowel") over the whole candidate universe, so every name is definitively a member or not, and a true near-miss breaks exactly one clause. Thirteen rule personas, 20 trials per cell, all methods scored on the same trials; full tables in [`RULE_RESULTS.md`](api/eval/RULE_RESULTS.md).

| Rejection handling (3 likes + 3 rejects) | ΔAUC vs ignoring rejects | ΔPrecision@10 |
|---|---|---|
| Discounted (current), random rejects | +0.008 ± 0.001 | +0.009 ± 0.002 |
| Discounted (current), true near-miss rejects | +0.002 ± 0.001 | −0.000 ± 0.003 |
| Full strength, random rejects | −0.018 ± 0.002 | −0.040 ± 0.007 |
| Full strength, true near-miss rejects | −0.074 ± 0.003 | −0.138 ± 0.009 |

(± is the standard error of the paired difference.)

Reading: the fix is real, since full-strength rejections consistently hurt, but even with perfect labels and exact near-misses this model gets essentially nothing from rejections beyond hard exclusion. That is a limit of the model, not of the benchmark: a feature-profile model can't tell *what distinguishes* a near-miss from the names you like with only three examples. Rejected names are always hard-excluded from results regardless. Better use of rejections would need the user's reasons ("too old-fashioned") or a discriminative model trained on far more feedback.

**A weakness the rule benchmark exposed, and the fix.** Before this change the model was good at tastes it had features for (usage arc: AUC 0.94 for revival names; syllables and length: 0.81 to 0.87) and poor at tastes defined by spelling patterns: double letters (AUC 0.52 to 0.60) and names containing k, z or x (0.61 to 0.64). Its features were first and last letters, two-letter endings, and semantic embeddings. I added a generic group of spelling-structure features (double letter, vowel ratio, consonant/vowel shape at both ends, count of the five rarest English letters, per-letter flags). Because I designed them after seeing the failures, the rule personas were split into dev (used to choose the feature strength) and test (never used for any choice); details in [`SPELLING.md`](api/eval/SPELLING.md) and [`SPELLING_PRIOR.md`](api/eval/SPELLING_PRIOR.md).

| Likes only | Dev AUC | Test AUC |
|---|---|---|
| Without spelling features | 0.733 | 0.738 |
| With spelling features (shipped) | 0.795 (+0.062 ± 0.003) | 0.837 (+0.099 ± 0.005) |

Per persona, double-letter boys went from 0.52 to 0.76, double-letter girls from 0.60 to 0.76, and k/z/x girls from 0.63 to 0.75. The held-out gain matching the dev gain is the evidence it isn't just fitted to the rules I looked at.

It has a cost. On the 16 original list personas, which are mostly culture and usage based, the change lowers AUC by 0.003 ± 0.001 and Hit@10 by 0.021 ± 0.010, because extra features add some noise where spelling doesn't matter (revival and new-coinage tastes each lost about 0.01 AUC). Raising the strength buys more gain and costs more regression; the shipped setting (a larger prior, so a spelling feature only counts when the likes are consistent on it) kept the same held-out gain as the first attempt (+0.099) at roughly half its regression (−0.0033 vs −0.0058 AUC). Dropping the per-letter flags did not reduce the regression, so they stayed.

**Does it learn as the parent reacts?** The benchmarks above score one ranking from fixed likes. [`session_sim.py`](api/eval/session_sim.py) closes the loop: a simulated parent starts with two liked names, sees five suggestions per round, likes or rejects them, and the model is rebuilt from the reactions. Over six rounds (30 suggestions), on the 13 rule personas with 15 sessions each, the learning model finds 25.4 ± 0.3 fitting names for a consistent parent, against 21.1 ± 0.4 for a model frozen on the first two likes (+4.4 ± 0.3), 5.7 for popularity and 6.1 for random. With a noisier parent (likes a fitting name 70% of the time, also likes a non-fitting one 10% of the time) it finds 24.1 against 21.1 frozen. The frozen model's precision decays from 0.82 to 0.63 as its best matches run out; the learning model holds about 0.8. Tables in [`SESSIONS.md`](api/eval/SESSIONS.md).

**Guarding against regressions.** [`smoke.py`](api/eval/smoke.py) runs in about 35 seconds and runs in CI: a 60-scenario guarantee audit that must show zero constraint violations, repeats and spelling-variant duplicates, plus floors on rule-persona AUC (0.78; measured 0.82), on the lead over popularity, and on learning beating the frozen model. I checked the gate fails when the ranker is replaced with random scores.

**Against letting the LLM choose the names.** The design's central claim is that code, not the LLM, should pick names. [`baselines.py llm`](api/eval/baselines.py) tests it: 40 random parents × 3 rounds × 5 names, with `gemma4:latest` told every constraint in plain language (letter, syllable range, siblings, last name, avoid and rejected lists, names already shown, likes, style) and asked for JSON, with no validation or retries. Both arms are scored by the guarantee audit's independent checker. Full table in [`BASELINE_LLM.md`](api/eval/BASELINE_LLM.md).

| | Pipeline | LLM only |
|---|---|---|
| Hard-constraint violations (letter, length, siblings, avoid list, last name) | 0 / 542 | 82 / 571 (14.4%) |
| Not an established name (under 1,000 recorded uses) | 0 / 542 | 77 / 571 (13.5%) |
| Exact repeats across rounds | 0 | 23 (4.0%) |
| Sound-alike repeats across rounds | 0 | 31 (5.4%) |
| **Clean rounds** (5 names, no problem of any kind) | 108 / 120 (90%) | 39 / 120 (32%) |

Exception: names the LLM lists as traditional for a heritage the parent states are held to 100 recorded uses, not 1,000 (the audit sets no heritage, so it does not cover this path). The pipeline's 12 unclean rounds are all rounds with fewer than 5 names (parents whose constraints leave too few valid names); the LLM fills the round and breaks rules instead (mostly sibling and length rules). This measures constraint-following, not which names parents would like better, and it is one model, one prompt and one run. The LLM is not slow at this (p50 1.5 s to name five); the cost in production is the descriptive text, see [`LATENCY.md`](api/eval/LATENCY.md).

**Against an off-the-shelf ranker.** [`baselines.py ranker`](api/eval/baselines.py) trains a logistic regression per trial on the same features and the same liked names (positives) against 400 random names (negatives), paired with the "likes only" cells above. The shipped model is ahead on AUC by +0.033, +0.024 and +0.014 for 2, 3 and 5 likes (paired standard error about 0.003), and the gap narrows as likes accumulate. Hit@10 differences (+0.03 to +0.05) are within noise. The comparison favors the shipped model somewhat: its priors were tuned on these personas' dev split while the logistic regression used one untuned setting (C = 0.3). Tables in [`BASELINE_RANKER.md`](api/eval/BASELINE_RANKER.md).

**Attacking the chat agent.** [`test_refine_adversarial.py`](api/tests/test_refine_adversarial.py) assumes the model is fully compromised: a scripted attacker tries to present names no tool returned, bypass the avoid list with case and whitespace, "like" an avoided name to unlock it, present the last name, override the sibling rule on a user's say-so, and send hostile arguments; a 60-seed fuzz then runs random tool sequences and checks every card with an independent checker. No card ever broke a base constraint. The tests also found a gap: the guarantee covered cards but not the reply text, so the model could still *recommend* a name in prose. Replies that mention a real name (at least 1,000 recorded uses) that no tool returned and the parent never mentioned are now replaced with a templated reply. The limits: an invented name that is not in the dataset looks like any other proper noun and is not caught, and the attacker is scripted, not a live prompt-injected model.

**How accurate are the origin labels?** [`origin_eval.py`](api/eval/origin_eval.py) tests 50 held-out names with uncontroversial origins (hand-labelled, small, deliberately easy; names in the training CSV are excluded): the shipped classifier gets 52% (95% interval 38 to 66%), `gemma4:latest` choosing from the same ten labels gets 98% (94 to 100%). That supports having the LLM supply the displayed origin. The classifier still feeds the taste model's `origin` feature and the "you tend to like X origins" summary, so those are weaker than the rest of the system; treat that as the next thing to fix. This checks the origin *label* only: the correctness of meanings and etymologies the LLM writes is still unmeasured. Details in [`ORIGIN.md`](api/eval/ORIGIN.md).

**Real-user evaluation.** Every batch of names shown is logged with its rank, score, ranker version and how many likes and rejections the model had, and outcomes are joined from the like and reject tables. [`impressions_report.py`](api/eval/impressions_report.py) summarises like rates by rank, source and version. Each batch is also stamped with a fingerprint of everything that shaped it (ranker version, a hash of every prompt, the LLM, the embedding model, the history data, the git commit), and user actions go to an append-only event table so an undo doesn't erase what happened; rejections can carry an optional reason, and each round can be rated 1 to 5. This is the foundation for comparing ranker versions on real users; there is no real-user data yet, so no claim here rests on it.

**Traceability and the improvement loop.** Beyond per-name logging, each batch writes a request trace (which constraints were active, seconds per stage, whether the LLM step succeeded, fell back to plain text, or failed outright, never the family's names), and every shown name records how it was selected. Failures are traced too. [`trace_report.py`](api/eval/trace_report.py) summarises LLM fallback and failure rates and stage latency. [`replay.py`](api/eval/replay.py) rebuilds each session's taste signal as of each batch and scores candidate rankers against what the user liked and rejected, with t-intervals over sessions and a dev/test split. An optional, off-by-default `EXPLORE_EPSILON` fills a few slots with random lower-ranked (still constraint-valid) names and logs the probabilities, which turns the ranker's order into a randomized experiment; with it on, [`offpolicy.py`](api/eval/offpolicy.py) estimates what a different ranker would have achieved, and [`promote.py`](api/eval/promote.py) turns the comparison into a decision (no verdict below 25 sessions).

How far to trust it, measured rather than assumed. [`REPLAY_CALIBRATION.md`](api/eval/REPLAY_CALIBRATION.md) runs the comparison on synthetic logs with known truth: a percentile bootstrap flagged two equal rankers as different 15% of the time at 10 sessions, so the report uses a t-interval (7.7% at 10 sessions, 5 to 7% at 25 to 60); a clear improvement needs about 25 sessions to detect, a modest one about 150. The off-policy estimate is unbiased on synthetic logs but noisy (60 simulated sessions could not separate rankers the replay separated clearly), so it is a cross-check. Property tests on random logs cover the replay's logic, and an old-schema database test checks that adding the tables loses nothing.

A run through the real stack (Postgres, OpenSearch, Ollama) with scripted test sessions, not real users, found two things the synthetic checks could not. One of 20 description calls failed with an Ollama HTTP 400 and the user still got names, recorded as a fallback; the cause is not pinned down, so there is a guard that logs when it fires. And the replay's rebuilt taste model agreed with the app's real order on only 3 of the top 5 names once a parent had reacted, because the app's score includes style, length and letter terms the replay cannot rebuild, so the replay now treats the logged deployed score as its reference ([`ranker_fidelity.py`](api/eval/ranker_fidelity.py) reports the gap). On synthetic sessions with complete ground truth ([`REPLAY_DEMO.md`](api/eval/REPLAY_DEMO.md)) the harness behaves as it should; that says the harness works, not that the ranker does. Design, tables and limits are in [`docs/OBSERVABILITY.md`](docs/OBSERVABILITY.md).

**Seeing further back: pre-1970 history.** The usage data starts in 1970, so a name like Harold, Otis or Silas (common a century ago, rare in 1970) looked the same as one that never existed, and "vintage" tastes were the weakest (vintage boys 0.68 AUC). I added per-name counts for 1880 to 1969 from the SSA national files (ssa.gov blocks scripted downloads, so from the `babynames` R package's copy; on the 1970 to 2017 overlap its counts match the main dataset exactly in 96% of name-year cells and differ by 1 in the rest) and two features: how common a name was in 1900 to 1939 and in 1940 to 1969. The weights were fixed in advance, not tuned. On the dev personas AUC rose 0.798 to 0.826 (+0.029 ± 0.002): vintage boys 0.68 to 0.77, vintage girls 0.84 to 0.89, classic boys 0.79 to 0.87. On the held-out test personas, which contain few vintage tastes, the change was +0.003 ± 0.001, and Irish girls got worse (−0.023). On the 13 rule personas, none of which involve history, AUC fell 0.0036 ± 0.0005. Tables in [`HISTORY.md`](api/eval/HISTORY.md).

**Caveats.** All benchmarks use invented tastes, so they measure recovering a coherent taste, not real parents' behavior; the rule personas are partly self-referential where the rule uses attributes the model already encodes. Names that fit a persona but aren't on its list count as misses, so absolute recall is low by construction; compare methods against each other, not against 1.0. The usage data covers 1970 to 2021 and is US-centric.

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
docs/OBSERVABILITY.md  what is logged per request and how it feeds the improvement loop
frontend/src/       Next.js app
```
