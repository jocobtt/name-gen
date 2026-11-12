# Replay of logged sessions

**These are synthetic sessions generated to check the harness; they say nothing about real users.**

Split: `all`. 37 sessions with at least one eligible batch of 52; 74 of 312 batches eligible (0 skipped for no taste signal yet, 238 for no liked-and-rejected pair); 253 labelled impressions.

Mean within-batch AUC of liked over rejected names (0.5 = chance); 95% bootstrap interval over sessions.

| Method | AUC | 95% interval | vs shipped (paired) |
|---|---|---|---|
| profile only | 0.657 | 0.555 to 0.752 | +0.001 (-0.086 to +0.096) |
| shipped (embeddings + profile) | 0.656 | 0.558 to 0.743 |  |
| as shown (logged score) | 0.656 | 0.558 to 0.743 | +0.000 (+0.000 to +0.000) |
| popularity | 0.507 | 0.414 to 0.604 | -0.149 (-0.313 to +0.014) |
| random | 0.481 | 0.380 to 0.582 | -0.175 (-0.316 to -0.028) |
| embeddings only | 0.470 | 0.367 to 0.579 | -0.185 (-0.318 to -0.046) |

### Does the ranker's order matter? (randomized exploration slots)

Like rate of the ranker's own pick in a slot: 59.8% (n=1315); of a randomly drawn lower-ranked candidate in a slot: 52.2% (n=245). Lift +7.5% ± 6.8% (95%, normal approximation, treats slots as independent).
