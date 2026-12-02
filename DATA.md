# Data and model provenance

Where each data file and trained model comes from, and how to rebuild it.

| Asset | What it is | Source / license |
|---|---|---|
| Name usage 1970-2021 | Per-name, per-year, per-sex counts, loaded at runtime via `datasets.load_dataset("jbrazzy/baby_names")` | Republished US Social Security Administration (SSA) national counts. The Hugging Face card declares no license; the underlying SSA data is a US government work, public domain. |
| `api/src/data/pre1970.csv` | Per-name usage for 1880-1969 (343 KB), built by `api/scripts/build_pre1970.py` | SSA national counts via the [`babynames`](https://github.com/hadley/babynames) R package (declared CC0). On the 1970-2017 overlap its counts match the HF dataset exactly in 96% of name-year cells and differ by 1 in the rest. |
| `api/src/train/name_origins.csv` | 1,543 `name,origin` rows (about 20 coarse origin labels) used to train the origin classifier and the heritage character model | Project-curated, coarse labels. They are not authoritative etymology; see "Known limitations" in the [README](README.md). |
| `female_model.pkl`, `male_model.pkl` | Markov chain name generators | Trained by `api/src/train/random_train.py` on the usage data above. |
| `char_model.pt` | Conditional character-level GRU for heritage-flavored names | Trained by `api/src/scripts/train_char_model.py` from `name_origins.csv`. |
| `origin_classifier.pkl` | TF-IDF char n-grams + logistic regression | Trained by `api/src/scripts/train_origin_classifier.py` from `name_origins.csv`. |
| Name embeddings | `sentence-transformers` MiniLM, computed at first boot | Model downloaded from Hugging Face at build time. |
| Syllable counts | CMU Pronouncing Dictionary | Via the `pronouncing` package. |

The names are historical public statistics. The app stores only session data (liked, rejected and shown names, optional reasons and ratings), in your own Postgres.
