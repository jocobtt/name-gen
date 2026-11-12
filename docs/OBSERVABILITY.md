# Traceability, feedback tracking and self-improvement

What gets recorded about every batch of names, and how those records are used to judge and improve
the ranker. Nothing here changes what users see unless `EXPLORE_EPSILON` is set above 0.

## What is recorded

| Table | One row per | Holds |
|---|---|---|
| `name_impressions` | name shown | rank, score and breakdown, source, ranker version, how many likes/rejects the model had, `config_id` |
| `run_configs` | distinct build | ranker version, hash of every prompt, LLM, embedding model, history-data hash, git SHA |
| `feedback_events` | user action (append-only) | like, unlike, reject, unreject, reject reason, 1-5 round rating. Undo adds a row, so history survives |
| `request_traces` | batch | request *shape* (which constraints were active, counts, never names), seconds per stage, LLM outcome (`ok` or `fallback`) and error, how many valid candidates it chose from |
| `impression_meta` | name shown | whether exploration put it there, the probability of that choice, the rank the ranker gave it |

`request_traces` and `impression_meta` join to impressions on `batch_id` (and name). They are separate
tables so existing databases keep working with no migration.

## Reading it

```bash
cd api
uv run python eval/impressions_report.py   # like/reject rates by rank, source, ranker version, build
uv run python eval/trace_report.py         # LLM fallback rate (by model), stage latency p50/p95, recurring errors
uv run python eval/replay.py --split dev   # how would each ranker have ordered what users actually reacted to
uv run python eval/replay.py --split test  # confirm on the held-out half before trusting a change
```

## The improvement loop

1. **Notice.** `trace_report.py` shows if the LLM step is failing or slow in real traffic (offline, `gemma4`
   fell back in 2 of 11 runs, see `LATENCY.md`). `impressions_report.py` shows which sources and ranks get liked.
2. **Hypothesize** a ranker change (a weight, a feature, a different model).
3. **Replay it.** `replay.py` rebuilds each session's taste signal as of each batch (from `feedback_events`, undo-aware),
   scores the batch's names with each candidate ranker, and compares within-batch AUC of liked over rejected names.
   Intervals are a bootstrap over *sessions*, and sessions are split deterministically into dev and test halves,
   so tune on dev and confirm on test.
4. **Check the offline suite** (`run_eval.py`, `smoke.py`) so the change doesn't regress the guarantees.
5. **Ship it** with the ranker version bumped. The new `config_id` makes the effect visible in every later report.

## Exploration

With `EXPLORE_EPSILON=0.1`, each slot of the five has a 10% chance of being filled by a uniformly random candidate
ranked just below the top five instead. Substitutes are drawn only from the already constraint-checked candidate list,
so hard constraints still hold; the choice and its probability are logged. Because the draw is random, comparing
explored slots with exploit slots is a randomized experiment on whether the ranker's order matters at all, which
`replay.py` reports. It costs users an occasional slightly worse suggestion, so it is off by default and capped at 0.3.

## What this can and cannot tell you

- Replay scores rankers on the names the *shipped* ranker chose to show. It measures how well a ranker orders a
  shortlist, not whether it would have found better names outside it. Counterfactual claims beyond the exploration
  comparison need far more data than a small pilot.
- Within-batch AUC needs a batch with at least one like and one reject. Most batches won't have both, so the report
  states how many were eligible; with few sessions the intervals are wide and it says so.
- `eval/REPLAY_DEMO.md` was generated from **synthetic** sessions (rule-defined simulated parents) to check the harness, not
  to say anything about real users. One check it passes: replaying the shipped ranker reproduces the scores that were
  logged at the time, which shows the state reconstruction matches what the app saw.
- Traces store counts and flags, not names. Impressions and events do store the names users saw and reacted to,
  so treat the database as user data.
