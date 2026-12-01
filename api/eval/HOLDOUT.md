# Held-out check (test personas, never used for tuning)

288 paired trials (3 liked + 3 rejected names unless noted); personas: irish girls, short strong boys, elegant girls, trendy girls, biblical boys, latino boys, diminutive boys, outdoorsy boys.

| Config | AUC | Hit@10 | Recall@50 | MRR |
|---|---|---|---|---|
| likes only, no rejects given | 0.831 | 0.698 | 0.330 | 0.389 |
| before (full-strength rejects) | 0.731 | 0.611 | 0.230 | 0.306 |
| after (chosen defaults) | 0.826 | 0.708 | 0.326 | 0.386 |
| rejects ignored entirely | 0.831 | 0.701 | 0.333 | 0.390 |
