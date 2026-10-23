# Held-out check (test personas, never used for tuning)

480 paired trials (3 liked + 3 rejected names unless noted); personas: irish girls, short strong boys, elegant girls, trendy girls, biblical boys, latino boys, diminutive boys, outdoorsy boys.

| Config | AUC | Hit@10 | Recall@50 | MRR |
|---|---|---|---|---|
| likes only, no rejects given | 0.836 | 0.723 | 0.339 | 0.417 |
| before (full-strength rejects) | 0.756 | 0.617 | 0.260 | 0.312 |
| after (chosen defaults) | 0.832 | 0.698 | 0.338 | 0.394 |
| rejects ignored entirely | 0.837 | 0.723 | 0.340 | 0.415 |
