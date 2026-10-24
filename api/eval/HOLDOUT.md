# Held-out check (test personas, never used for tuning)

288 paired trials (3 liked + 3 rejected names unless noted); personas: irish girls, short strong boys, elegant girls, trendy girls, biblical boys, latino boys, diminutive boys, outdoorsy boys.

| Config | AUC | Hit@10 | Recall@50 | MRR |
|---|---|---|---|---|
| likes only, no rejects given | 0.834 | 0.708 | 0.336 | 0.416 |
| before (full-strength rejects) | 0.732 | 0.615 | 0.229 | 0.301 |
| after (chosen defaults) | 0.830 | 0.708 | 0.329 | 0.390 |
| rejects ignored entirely | 0.834 | 0.715 | 0.337 | 0.418 |
