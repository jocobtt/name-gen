# Traceability, feedback tracking and self-improvement

What gets recorded about every batch of names, and how those records are used to judge and improve
the ranker. Nothing here changes what users see unless `EXPLORE_EPSILON` is set above 0.

## What is recorded

| Table | One row per | Holds |
|---|---|---|
| `name_impressions` | name shown | rank, score and breakdown, source, ranker version, how many likes/rejects the model had, `config_id` |
| `run_configs` | distinct build | ranker version, hash of every prompt, LLM, embedding model, history-data hash, git SHA |
| `feedback_events` | user action (append-only) | like, unlike, reject, unreject, reject reason, 1-5 round rating. Undo adds a row, so history survives |
| `request_traces` | batch, and failed request | request *shape* (which constraints were active, counts, never names), seconds per stage, LLM outcome (`ok`, `fallback`, or `error` when no names could be returned) and the capped error text, how many valid candidates it chose from. Both the fast and the ReAct pipeline fill it (stages `preferences`/`search`/`synthesis`, or `research`/`extraction`/`validation`) |
| `impression_meta` | name shown | whether exploration put it there, the probability of that choice, the rank the ranker gave it |
| `batch_candidates` | candidate considered (fast pipeline) | the full validated candidate set a batch was chosen from, with the ranker's score. Dataset names only. Needed to judge other rankers off-policy |

The three new tables join to impressions on `batch_id` (and name). They are separate tables so existing databases
keep working with no migration (`create_all` adds them; a test builds an old-schema database and checks nothing is lost).
Logging never breaks serving: if recording a trace fails, the user still gets their names.

## Reading it

```bash
cd api
uv run python eval/impressions_report.py   # like/reject rates by rank, source, ranker version, build
uv run python eval/trace_report.py         # LLM fallback rate (by model), stage latency p50/p95, recurring errors
uv run python eval/replay.py --split dev   # how would each ranker have ordered what users actually reacted to
uv run python eval/replay.py --split test  # confirm on the held-out half before trusting a change
uv run python eval/offpolicy.py            # inverse-propensity estimate of other rankers (needs EXPLORE_EPSILON > 0)
uv run python eval/ranker_fidelity.py      # how far the replay's rebuilt model is from what the app really ranked
uv run python eval/promote.py --candidate "<ranker>"   # PROMOTE / KEEP / REJECT / INSUFFICIENT, exit code 0/1/1/2
uv run python eval/breakdowns.py           # like rate by shown position (and explored slots only), reject reasons by week
uv run python eval/trace_report.py --max-failure-rate 0.05 --max-fallback-rate 0.15   # exit 1 only if confidently above
uv run python eval/replay_calibration.py   # re-run the calibration of the comparison (writes REPLAY_CALIBRATION.md)
```

## Debugging and privacy

- Every generate, refine and next-names response carries an `X-Trace-Id` header (exposed to browsers via CORS), error events
  in the streams carry `trace_id`, and the server logs `[trace] id=... source=... llm=... total_s=...` per request. A report
  of "it was slow" or "it gave me nothing" maps to one row in `request_traces`.
- `trace_report.py` can gate on rates: with `--max-failure-rate` / `--max-fallback-rate` it exits 1 only when the *lower*
  end of the 95% interval is above the limit and there are at least `--min-requests` (20) requests, so a few unlucky
  requests do not page anyone.
- `DELETE /sessions/{id}` erases everything stored about a session, including its impressions, traces, candidate sets and
  events (shared build fingerprints in `run_configs` are not user data and stay). `src/scripts/purge_old_sessions.py --days N
  [--dry-run]` enforces a retention window by latest activity. There is no authentication in the app: a session id is the only
  credential, so anyone holding it can read or erase that session, and the ids are random UUIDs.

## The improvement loop

1. **Notice.** `trace_report.py` shows if the LLM step is failing or slow in real traffic (offline, `gemma4`
   fell back in 2 of 11 runs, see `LATENCY.md`). `impressions_report.py` shows which sources and ranks get liked.
2. **Hypothesize** a ranker change (a weight, a feature, a different model).
3. **Replay it.** `replay.py` rebuilds each session's taste signal as of each batch (from `feedback_events`, undo-aware),
   scores the batch's names with each candidate ranker, and compares within-batch AUC of liked over rejected names.
   The reference is the score the app actually logged (`deployed ranker (logged scores)`), not a rebuilt model.
   Intervals are t-intervals over *sessions* (see calibration below), and sessions are split deterministically into
   dev and test halves, so tune on dev and confirm on test.
3b. **Estimate off-policy** when exploration is on: `offpolicy.py` reweights the logged reactions by how likely each
   name was to be shown, to estimate the like rate a different ranker's top picks would have got, including names the
   deployed ranker would not have shown.
3c. **Decide.** `promote.py` applies a fixed rule: no decision below 25 sessions, promote only if the interval of the
   paired difference is above the minimum gain and the off-policy estimate does not point the other way.
4. **Check the offline suite** (`run_eval.py`, `smoke.py`) so the change doesn't regress the guarantees.
5. **Ship it** with the ranker version bumped. The new `config_id` makes the effect visible in every later report.

## Exploration

With `EXPLORE_EPSILON=0.1`, each slot of the five has a 10% chance of being filled by a uniformly random candidate
ranked just below the top five instead. Substitutes are drawn only from the already constraint-checked candidate list,
so hard constraints still hold; the choice and its probability are logged. Because the draw is random, comparing
explored slots with exploit slots is a randomized experiment on whether the ranker's order matters at all, which
`replay.py` reports. It costs users an occasional slightly worse suggestion, so it is off by default and capped at 0.3.

## How far to trust the comparison

`eval/REPLAY_CALIBRATION.md` tests the decision itself on synthetic logs where the truth is known. Two rankers of equal
quality should be flagged about 5% of the time. A percentile bootstrap over sessions flags them 15% of the time at 10
sessions, so the report uses a t-interval (7.7% at 10 sessions, 5 to 7% at 25 to 60). Detecting a clear improvement
takes about 25 sessions; a modest one (signal 1.0 vs 1.2) takes about 150. The exploration lift still uses a bootstrap
and is too narrow below about 25 sessions. Property tests (random logs: AUC bounds, row-order invariance, no leakage
between before and after a batch, anti-oracle = 1 minus oracle) cover the replay's logic.

The off-policy estimate is validated on synthetic logs (within 0.03 of the true value for better, worse and equal
rankers), but it is noisy: a lower-ranked candidate carries a weight of about 13 at epsilon 0.15, so 60 simulated
sessions could not separate rankers that the replay separated clearly. Treat it as a cross-check, not the primary signal.

## Seen in a live run

A run through the real stack (Postgres, OpenSearch, Ollama `gemma4`) with 8 scripted sessions of test traffic, not real
users. It showed what the traces are for: 1 of 20 synthesis calls failed with an Ollama HTTP 400 and the user still got
names (ML-written text), recorded as a `fallback` with the error. The cause was narrowed to Ollama rejecting an assistant turn with null content, but the agent never produced one in 24 direct runs, so `OllamaChatModel` only guards that case and logs when it fires; if the 400 recurs, the logged request shape says where it really comes from. It also exposed that the replay's rebuilt "shipped"
model agrees with the app's real order on only 3 of the top 5 names once a parent has reacted (rank correlation 0.59),
because the app's score also includes style, length and letter terms. The replay now takes the logged deployed score as
its reference, and `ranker_fidelity.py` reports the gap.

## Candidate diversity (found from a real session)

A parent with heritage "Swiss, Irish" and "Chinese" got first batches that were almost all Irish (the second background was
never used, and "Swiss, Irish" resolved to Irish only), and after a few likes the list collapsed into one cluster of
"-ton/-son" names that they then rejected for sound, one by one. Fixes: every stated heritage is split out and seeded
separately (interleaved), the candidate list is picked greedily with a penalty for look-alikes (same ending, same predicted
origin beyond two), and an ending the parent has rejected for sound at least twice more than they liked it is scored
down. The displayed score is unchanged, but the candidate order is no longer score-sorted, so the replay's "deployed
ranker (logged scores)" reference ranks by score while the app showed the diversified order. Names an LLM lists as traditional for a stated heritage are now held to 100 recorded uses instead of 1,000 (they must still be
in the dataset, so nothing is invented, and every other hard constraint applies). That surfaced "Jian" for Chinese; other
real Chinese names (Wei, Ming, Hao, 225 to 355 uses) score 0.05 to 0.2 below mainstream names because tiny counts get a
weak trend score, so they rarely reach the top. The LLM's "Chinese" list is also mostly English names common among Chinese
families (Ethan, Kevin), and it differs from run to run. The offline guarantee audit does not set a heritage, so the 1,000-use
guarantee in the README is audited for requests without one only.

**Heritage slots and reject reasons (one real session, no outcome data yet).** Two things stopped the Chinese names
surfacing. First, the session's "medium" length setting removed Wei, Hao, Min, Bo and Jun as hard-constraint violations,
so no boost could help (the setting is the parent's, so it stands). Second, without it their taste affinity is about 0.2
against 0.5 or more for the top names, so a flat boost does not reach them, and a boost large enough lifted common Irish
names (Ryan, Sean, Gabriel) instead, taking common names in the top 15 from 1 to 3 or 4. So the boost is now small (+0.05)
for every listed name, and each stated heritage gets its best two listed names that the origin classifier also places in
that heritage at +0.30. On the real session that put a Chinese name in the first batch (Jia, or Jun with no length
limit) with common names unchanged at 1 of 15; which names appear still depends on the LLM's list, which varies. Reject
reasons: `too_common` / `too_unusual` now lower names at least as common (or as rare) as the least extreme name rejected
that way, once two names carry that reason (−0.08). In the real session `dislike_sound` was 14 of 23 stated reasons, `too_common` 3,
`family_or_ex` 3, `other` 3; `family_or_ex`, `meaning` and `other` change nothing beyond the rejection itself, because
nothing about a name's data says what they mean. None of this is tested against likes yet; the replay and
promotion gate cannot judge it until real sessions accumulate.

## What this can and cannot tell you

- Position effects: the raw like rate by shown position mixes position with ranker quality. `breakdowns.py` also shows
  explored slots alone (random quality), which needs exploration on and is noisy at small n.
- Replay scores rankers on the names the *shipped* ranker chose to show. It measures how well a ranker orders a
  shortlist, not whether it would have found better names outside it. Counterfactual claims beyond the exploration
  comparison need far more data than a small pilot.
- Within-batch AUC needs a batch with at least one like and one reject. Most batches won't have both, so the report
  states how many were eligible; with few sessions the intervals are wide and it says so.
- `eval/REPLAY_DEMO.md` was generated from **synthetic** sessions (rule-defined simulated parents) to check the harness, not
  to say anything about real users. The simulator logs with the same taste model the replay rebuilds, so the replay
  matching it there only shows the state reconstruction is right. On real traffic the two differ (see above).
- Traces store counts and flags, not names. Impressions and events do store the names users saw and reacted to,
  so treat the database as user data.
