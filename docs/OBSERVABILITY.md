# Observability and the improvement loop

What the app records about every batch of names, and how those records are used to judge and change the ranker.
Nothing here changes what users see unless `EXPLORE_EPSILON` is above 0.

## What is recorded

| Table | One row per | Holds |
|---|---|---|
| `name_impressions` | name shown | rank, score and breakdown, source, ranker version, number of likes/rejects the model had, `config_id` |
| `run_configs` | distinct build | ranker version, hash of every prompt, LLM, embedding model, history-data hash, git SHA |
| `feedback_events` | user action (append-only) | like, unlike, reject, unreject, reject reason, 1-5 round rating. Undo adds a row, so history is kept |
| `request_traces` | batch or failed request | request *shape* (active constraints and counts, never names), seconds per stage, LLM outcome (`ok`, `fallback`, or `error` when no names could be returned) with capped error text, and how many valid candidates it chose from |
| `impression_meta` | name shown | whether exploration put it there, the probability of that choice, and the rank the ranker gave it |
| `batch_candidates` | candidate considered (fast pipeline) | the full validated candidate set a batch was chosen from, with scores. Dataset names only. Needed to judge other rankers off-policy |

- The last three tables join to impressions on `batch_id`. They are separate tables so existing databases need no
  migration (`create_all` adds them; a test builds an old-schema database and checks nothing is lost).
- Both pipelines fill `request_traces`: stages are `preferences` / `search` / `synthesis` (fast) or `research` /
  `extraction` / `validation` (ReAct).
- Logging never breaks serving: if recording a trace fails, the user still gets names.

## Reading it

Run from `api/`:

```bash
uv run python eval/impressions_report.py   # like/reject rates by rank, source, ranker version, build
uv run python eval/trace_report.py         # LLM fallback rate by model, stage latency p50/p95, recurring errors
uv run python eval/breakdowns.py           # like rate by shown position (and explored slots only), reject reasons by week
uv run python eval/replay.py --split dev   # how each candidate ranker would have ordered what users reacted to
uv run python eval/replay.py --split test  # confirm on the held-out half before trusting a change
uv run python eval/offpolicy.py            # inverse-propensity estimate of other rankers (needs EXPLORE_EPSILON > 0)
uv run python eval/ranker_fidelity.py      # gap between the replay's rebuilt model and what the app really ranked
uv run python eval/promote.py --candidate "<ranker>"   # PROMOTE / KEEP / REJECT / INSUFFICIENT (exit 0 / 1 / 1 / 2)
uv run python eval/replay_calibration.py   # re-run the calibration of the comparison (writes REPLAY_CALIBRATION.md)
```

## Debugging and privacy

- Every generate, refine and next-names response carries an `X-Trace-Id` header (exposed to browsers via CORS). Error
  events in the streams carry `trace_id`, and the server logs `[trace] id=... source=... llm=... total_s=...` per request.
  A report of "it was slow" or "it gave me nothing" maps to one row in `request_traces`.
- `trace_report.py --max-failure-rate 0.05 --max-fallback-rate 0.15` exits 1 only when the *lower* end of the 95%
  interval is above the limit and there are at least `--min-requests` (default 20) requests, so a few unlucky requests
  don't trigger an alert.
- `DELETE /sessions/{id}` erases everything stored about a session: impressions, traces, candidate sets and events.
  Shared build fingerprints in `run_configs` are not user data and stay.
- `src/scripts/purge_old_sessions.py --days N [--dry-run]` enforces a retention window by latest activity.
- There is no authentication. A session id (a random UUID) is the only credential, so anyone holding it can read or
  erase that session.
- Traces store counts and flags, not names. Impressions and events do store the names users saw and reacted to, so
  treat the database as user data.

## The improvement loop

1. **Notice.** `trace_report.py` shows whether the LLM step is failing or slow in real traffic (offline, `gemma4` fell
   back in 2 of 11 runs; see `LATENCY.md`). `impressions_report.py` shows which sources and ranks get liked.
2. **Hypothesize** a ranker change: a weight, a feature, a different model.
3. **Replay it.** `replay.py` rebuilds each session's taste signal as of each batch (from `feedback_events`,
   undo-aware), scores the batch's names with each candidate ranker, and compares the within-batch AUC of liked over
   rejected names. The reference is the score the app actually logged ("deployed ranker (logged scores)"), not a
   rebuilt model. Intervals are t-intervals over *sessions*, and sessions are split deterministically into dev and
   test halves: tune on dev, confirm on test.
4. **Estimate off-policy** when exploration is on. `offpolicy.py` reweights logged reactions by how likely each name
   was to be shown, to estimate the like rate a different ranker's top picks would have got, including names the
   deployed ranker would not have shown.
5. **Decide.** `promote.py` applies a fixed rule: no decision below 25 sessions, and promote only if the interval of
   the paired difference is above the minimum gain and the off-policy estimate does not point the other way.
6. **Check the offline suite** (`run_eval.py`, `smoke.py`) so the change doesn't break the guarantees, then ship with
   the ranker version bumped. The new `config_id` makes the effect visible in every later report.

## Exploration

With `EXPLORE_EPSILON=0.1`, each of the five slots has a 10% chance of being filled by a uniformly random candidate
from just below the top five. Substitutes come only from the already constraint-checked candidate list, so hard
constraints still hold, and the choice and its probability are logged.

Because the draw is random, comparing explored slots with exploit slots is a randomized experiment on whether the
ranker's order matters at all, and `replay.py` reports it. The cost is an occasional slightly worse suggestion, so
exploration is off by default and capped at 0.3.

## How far to trust the comparison

[`REPLAY_CALIBRATION.md`](../api/eval/REPLAY_CALIBRATION.md) tests the decision procedure on synthetic logs where the
truth is known.

- **False alarms.** Two equally good rankers should be flagged about 5% of the time. A percentile bootstrap flagged
  them 15% of the time at 10 sessions, so the report uses a t-interval (7.7% at 10 sessions, 5 to 7% at 25 to 60).
- **Power.** A clear improvement takes about 25 sessions to detect; a modest one (signal 1.0 vs 1.2) about 150.
- **Exploration lift** still uses a bootstrap and is too narrow below about 25 sessions.
- **Replay logic** is covered by property tests on random logs: AUC bounds, row-order invariance, no leakage between
  before and after a batch, and anti-oracle = 1 minus oracle.
- **Off-policy estimate** is within 0.03 of the true value on synthetic logs for better, worse and equal rankers, but
  it is noisy: a lower-ranked candidate carries a weight of about 13 at epsilon 0.15, so 60 simulated sessions could not
  separate rankers that the replay separated clearly. Treat it as a cross-check, not the primary signal.

## Findings from live runs

These came from a real stack (Postgres, OpenSearch, Ollama `gemma4`), not from real-user traffic at scale.

### Eight scripted sessions

- **LLM failure, user unaffected.** 1 of 20 synthesis calls failed with an Ollama HTTP 400, and the user still got
  names with ML-written text. It was recorded as a `fallback` with the error. The cause was narrowed to Ollama
  rejecting an assistant turn with null content, but the agent never produced one in 24 direct runs. So
  `OllamaChatModel` only guards that case and logs when it fires; if the 400 recurs, the logged request shape will say
  where it comes from.
- **Replay reference was wrong.** The replay's rebuilt "shipped" model agreed with the app's real order on only 3 of
  the top 5 names once a parent had reacted (rank correlation 0.59), because the app's score also includes style,
  length and letter terms. The replay now uses the logged deployed score as its reference, and `ranker_fidelity.py`
  reports the gap.

### One real session: candidate diversity

A parent with heritage "Swiss, Irish" and "Chinese" got first batches that were almost all Irish. The second background
was never used, and "Swiss, Irish" resolved to Irish only. After a few likes the list collapsed into one cluster of
"-ton/-son" names, which they rejected for sound one by one.

Fixes:

- Every stated heritage is split out and seeded separately, interleaved.
- Candidates are picked greedily with a penalty for look-alikes (same ending, or same predicted origin beyond two).
- An ending the parent rejected for sound at least twice more often than they liked it is scored down.
- Names an LLM lists as traditional for a stated heritage are held to 100 recorded uses instead of 1,000. They must
  still be in the dataset, so nothing is invented, and every other hard constraint applies. The offline guarantee
  audit sets no heritage, so the README's 1,000-use guarantee is audited for requests without one only.

The displayed score is unchanged, but the candidate order is no longer score-sorted. The replay's reference therefore
ranks by logged score while the app showed the diversified order.

Real Chinese names (Wei, Ming, Hao, with 225 to 355 uses) still score 0.05 to 0.2 below mainstream names because tiny
counts get a weak trend score, so they rarely reach the top. The LLM's "Chinese" list is also mostly English names
common among Chinese families (Ethan, Kevin), and it differs from run to run.

### Heritage slots and reject reasons (no outcome data yet)

Two things stopped the Chinese names surfacing:

1. The session's "medium" length setting removed Wei, Hao, Min, Bo and Jun as hard-constraint violations, so no boost
   could help. The setting is the parent's, so it stands.
2. Without that setting, their taste affinity is about 0.2 against 0.5 or more for the top names, so a flat boost
   doesn't reach them. A boost large enough lifted common Irish names instead (Ryan, Sean, Gabriel), taking common
   names in the top 15 from 1 to 3 or 4.

So the current rule is a small boost (+0.05) for every listed name, and each stated heritage gets its best two listed
names that the origin classifier also places in that heritage at +0.30. On the real session that put a Chinese name in
the first batch (Jia, or Jun with no length limit) with common names unchanged at 1 of 15. Which names appear still
depends on the LLM's list, which varies.

Reject reasons: once two names carry `too_common` or `too_unusual`, names at least as common (or as rare) as the least
extreme rejected one are lowered by 0.08. In that session `dislike_sound` was 14 of 23 stated reasons, `too_common` 3,
`family_or_ex` 3 and `other` 3. `family_or_ex`, `meaning` and `other` change nothing beyond the rejection itself,
because nothing in a name's data says what they mean.

None of this is tested against likes yet. The replay and promotion gate cannot judge it until real sessions accumulate.

## What this can and cannot tell you

- **Position effects.** The raw like rate by shown position mixes position with ranker quality. `breakdowns.py` also
  shows explored slots alone (random quality), which needs exploration on and is noisy at small n.
- **Shortlist only.** Replay scores rankers on the names the *shipped* ranker chose to show. It measures how well a
  ranker orders a shortlist, not whether it would have found better names outside it. Counterfactual claims beyond the
  exploration comparison need far more data than a small pilot.
- **Eligible batches.** Within-batch AUC needs a batch with at least one like and one reject. Most batches won't have
  both, so the report states how many were eligible, and with few sessions the intervals are wide.
- **Synthetic demo.** [`REPLAY_DEMO.md`](../api/eval/REPLAY_DEMO.md) comes from synthetic sessions (rule-defined
  simulated parents) and checks the harness, not real users. The simulator logs with the same taste model the replay
  rebuilds, so a match there only shows the state reconstruction is correct. On real traffic the two differ.
