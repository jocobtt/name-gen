# Replay of logged sessions

**These are synthetic sessions generated to check the harness; they say nothing about real users.**

Split: `all`. 43 sessions with at least one eligible batch of 60; 89 of 360 batches eligible (0 skipped for no taste signal yet, 271 for no liked-and-rejected pair); 303 labelled impressions.

Mean within-batch AUC of liked over rejected names (0.5 = chance); 95% t-interval over sessions (close to nominal coverage but slightly liberal below about 25 sessions, see REPLAY_CALIBRATION.md).

| Method | AUC | 95% interval | vs deployed (paired) |
|---|---|---|---|
| profile only | 0.662 | 0.568 to 0.756 | +0.003 (-0.084 to +0.090) |
| taste model only (rebuilt: no style, length or letter terms) | 0.659 | 0.566 to 0.753 | +0.000 (+0.000 to +0.000) |
| deployed ranker (logged scores) | 0.659 | 0.566 to 0.753 |  |
| random | 0.505 | 0.409 to 0.601 | -0.155 (-0.292 to -0.017) |
| embeddings only | 0.488 | 0.382 to 0.594 | -0.172 (-0.299 to -0.044) |
| popularity | 0.485 | 0.392 to 0.577 | -0.175 (-0.338 to -0.012) |

### Does the ranker's order matter? (randomized exploration slots)

Like rate of the ranker's own pick in a slot: 59.1% (n=1502); of a randomly drawn lower-ranked candidate in a slot: 52.3% (n=298). Lift +6.7%, 95% interval +1.3% to +12.6% (percentile bootstrap over 60 sessions; this interval is too narrow below about 25 sessions).
