# Design notes

A short tour for a reviewer: what the system is, the decisions I would defend, what I got wrong, how a change is
judged, and where the evidence for each claim lives. The [README](../README.md) has the full evaluation narrative;
[OBSERVABILITY.md](OBSERVABILITY.md) has the logging and replay design.

## What it is

A baby-name recommender. A parent states constraints (siblings, last name, letter, length, heritage, names to avoid)
and reacts to suggestions; the app returns names that satisfy every constraint and learns their taste from likes and
rejects. Code filters and ranks the names; a local LLM only writes the meaning, nickname and "why this name" text.

FastAPI + Postgres + OpenSearch (name embeddings) + Ollama, with a Next.js front end. About 250 backend tests, a CI
regression gate on recommendation quality, and offline benchmarks that need no LLM or database.

## Three decisions I would defend

**1. Code picks the names; the LLM only describes them.** A prompt is a request; a filter is a guarantee. Measured
against the LLM choosing names itself with every constraint stated in plain language (`gemma4`, 40 parents × 3
rounds): the pipeline broke 0 of 542 hard constraints, the LLM broke 82 of 571 (14%), and 13.5% of its names were not
established names at all; 90% of pipeline rounds were clean against 32%. The chat agent is tested as if fully
compromised: a name can only reach the screen through a validated tool result. *Cost:* styles with no objective signal
(elegant, nature-inspired) are described, not scored. Evidence: [`BASELINE_LLM.md`](../api/eval/BASELINE_LLM.md),
[`test_refine_adversarial.py`](../api/tests/test_refine_adversarial.py).

**2. A small, explainable taste model instead of a trained ranker.** Naive Bayes over name features against an
"average name" background, blended with embedding nearest neighbours. It works from likes alone, from two or three
examples, and every score can be explained by its features. A logistic regression on the same features and likes does
worse at every number of likes (AUC −0.032, −0.023, −0.013 at 2, 3, 5 likes), with the gap closing as likes accumulate,
which is where a trained ranker should eventually take over. *Cost:* rejections add almost nothing beyond hard
exclusion (+0.002 AUC with true near-miss rejects), because three examples cannot say what separates a near miss from a
like. Evidence: [`BASELINE_RANKER.md`](../api/eval/BASELINE_RANKER.md), [`RULE_RESULTS.md`](../api/eval/RULE_RESULTS.md).

**3. Measure the measurement before trusting it.** Every tuning choice was made on a dev split and reported on a
held-out split. The list personas label only about 20 names per taste, so I added rule personas (a taste is a rule
over the whole universe) where every name is definitively in or out. For the real-user loop, the replay comparison was
calibrated on synthetic logs with known truth before it was used: a percentile bootstrap flagged equal rankers as
different 15% of the time at 10 sessions, so the report uses a t-interval (7.7% at 10, 5 to 7% at 25 to 60), and the
promotion rule makes no decision below 25 sessions because a clear improvement is only detected 83% of the time there.
Evidence: [`REPLAY_CALIBRATION.md`](../api/eval/REPLAY_CALIBRATION.md), [`HOLDOUT.md`](../api/eval/HOLDOUT.md).

## What I got wrong

**I benchmarked the component, not what shipped.** Every benchmark ranked by the taste model alone, but the app's
score also mixed in a fixed 10% "trend" term (rising names up, falling names down) and a small bonus for common
names. Nothing exercised those constants. When I finally scored the deployed formula, the fixed trend term cost about
0.05 AUC on tastes that say nothing about trend (0.764 vs 0.814), and it made a constructed parent who wants falling
(classic-feeling) names almost unservable (AUC 0.26). The fix was to make trend a feature the taste model learns from
likes, which recovers most of the loss (+0.043 AUC) and serves that parent (0.76), at a cost to a constructed parent who
wants exactly rising names (0.88 to 0.74). Lesson: evaluate the scoring function that ships. Evidence: [`DEPLOYED_SCORE.md`](../api/eval/DEPLOYED_SCORE.md).

**The replay's reference was not what users saw.** The replay rebuilt the shipped ranker from logs to compare
candidates against it. Run through the real stack, the rebuilt order agreed with the app's on only 3 of the top 5 names
(Spearman 0.59), because the app's score includes terms the replay cannot rebuild. Every comparison had been against
the wrong baseline. The fix was to log the deployed score with each shown name and use that as the reference. Lesson:
log what the model decided at serve time; reconstruction drifts. Evidence:
[`ranker_fidelity.py`](../api/eval/ranker_fidelity.py), [OBSERVABILITY.md](OBSERVABILITY.md).

**Thirteen personas missed what one real session found.** My own first session (two parents, heritage "Swiss, Irish"
and "Chinese") got batches that were almost all Irish: only the first heritage was used, and once a few names were
liked, the list collapsed into look-alikes ("-ton/-son") that were then rejected one by one. The synthetic personas each
had a single coherent taste, so none could show this. Fixes: every stated heritage is used, candidates are diversified
by ending and origin, and endings rejected for their sound are scored down. Lesson: synthetic benchmarks test what you
thought to model; one real user tests what you did not.

## How a ranker change is judged

1. **Offline, on every commit.** CI runs the tests and [`smoke.py`](../api/eval/smoke.py): zero constraint violations
   and repeats across 60 random scenarios, a floor on rule-persona AUC, a lead over popularity, and learning beating a
   frozen model. The gate was checked to fail when the ranker is replaced with random scores.
2. **Offline, before shipping.** The benchmarks above, tuned on dev, reported on test. A change that helps one kind of
   taste and costs another is reported as a trade-off, not a win (the spelling features, for example).
3. **Online.** Every shown name is logged with its rank and deployed score, and each request with a trace. With
   `EXPLORE_EPSILON` above 0, a few slots go to lower-ranked names with logged probabilities.
4. **Decision.** [`replay.py`](../api/eval/replay.py) and [`offpolicy.py`](../api/eval/offpolicy.py) compare a
   candidate ranker against the deployed one on logged sessions, and [`promote.py`](../api/eval/promote.py) returns
   PROMOTE, KEEP, REJECT or INSUFFICIENT on the held-out split.

Step 4 has only run on synthetic and scripted sessions. There is no real-user traffic yet, so no ranker change has been
promoted by it.

## What is not known

- **Real outcomes.** All quality numbers are on invented tastes. The improvement loop is built and calibrated but has
  no real data to judge.
- **Heritage slots and reject reasons.** Each stated heritage is guaranteed its best two LLM-listed names that the
  origin classifier agrees with, and `too_common` / `too_unusual` reasons steer popularity. Both were set by looking at
  one real session, and neither is tested against likes.
- **The common-name bonus.** Removing it raised precision@10 by about 0.02 on the rule personas without hurting AUC.
  It is kept because the personas do not model a parent's preference for standard spellings, which is what it is for;
  the online loop should decide it.
- **The LLM's text.** Origin labels from the LLM are measured (98% on 50 easy names); meanings and etymologies are not.
- **One intermittent Ollama error** (HTTP 400 on a description call) is guarded and logged but not explained.
- **Security.** There is no authentication; a session id is the only credential, so anyone holding one can read or
  delete that session. Fine for a local demo, not for a public deployment.

## Where the evidence is

| Claim | File | Reproduce (from `api/`) |
|---|---|---|
| Taste model beats popularity, embeddings alone and a 100-name pool | [`RESULTS.md`](../api/eval/RESULTS.md) | `uv run python eval/run_eval.py` |
| Rule personas, rejection handling | [`RULE_RESULTS.md`](../api/eval/RULE_RESULTS.md) | `uv run python eval/rule_benchmark.py` |
| Reject discounting holds on held-out personas | [`TUNING.md`](../api/eval/TUNING.md), [`HOLDOUT.md`](../api/eval/HOLDOUT.md) | `uv run python eval/tune_rejects.py --holdout` |
| Spelling features: gain and regression | [`SPELLING.md`](../api/eval/SPELLING.md), [`SPELLING_PRIOR.md`](../api/eval/SPELLING_PRIOR.md) | `uv run python eval/spelling_eval.py` |
| Pre-1970 history features | [`HISTORY.md`](../api/eval/HISTORY.md) | `uv run python eval/history_eval.py` |
| It learns within a session | [`SESSIONS.md`](../api/eval/SESSIONS.md) | `uv run python eval/session_sim.py` |
| Deployed score: trend term and bonus | [`DEPLOYED_SCORE.md`](../api/eval/DEPLOYED_SCORE.md) | `uv run python eval/deployed_score_eval.py` |
| Code beats LLM at following constraints | [`BASELINE_LLM.md`](../api/eval/BASELINE_LLM.md) | `uv run python eval/baselines.py llm` (needs Ollama) |
| Shipped model vs logistic regression | [`BASELINE_RANKER.md`](../api/eval/BASELINE_RANKER.md) | `uv run python eval/baselines.py ranker` |
| Origin labels: classifier vs LLM | [`ORIGIN.md`](../api/eval/ORIGIN.md) | `uv run python eval/origin_eval.py` (needs Ollama) |
| Latency | [`LATENCY.md`](../api/eval/LATENCY.md) | `uv run python eval/latency.py` (needs Ollama) |
| Replay comparison is calibrated | [`REPLAY_CALIBRATION.md`](../api/eval/REPLAY_CALIBRATION.md) | `uv run python eval/replay_calibration.py` |
| Replay harness on synthetic sessions | [`REPLAY_DEMO.md`](../api/eval/REPLAY_DEMO.md) | `uv run python eval/replay.py --simulate 60 --db sqlite:///scratch.db` |
| CI regression gate | [`smoke.py`](../api/eval/smoke.py) | `uv run python eval/smoke.py` |
