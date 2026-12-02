"""Train a character n-gram origin classifier for baby names.

Uses scikit-learn TF-IDF (char n-grams) + LogisticRegression — no external
binary dependencies, no NumPy version constraints.

Usage:
    python src/scripts/train_origin_classifier.py

Reads:  api/src/train/name_origins.csv  (name,origin rows, no header)
Writes: api/src/train/origin_classifier.pkl
"""

import csv
import pathlib

import joblib
from sklearn.linear_model import LogisticRegression
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import Pipeline

DATA = pathlib.Path(__file__).parent.parent / "train" / "name_origins.csv"
OUT = pathlib.Path(__file__).parent.parent / "train" / "origin_classifier.pkl"


def main() -> None:
    rows = list(csv.reader(DATA.open(encoding="utf-8")))
    if not rows:
        raise RuntimeError(f"Training data empty: {DATA}")

    names = [row[0].strip().lower() for row in rows]
    labels = [row[1].strip() for row in rows]

    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(
            analyzer="char",
            ngram_range=(2, 5),
            lowercase=True,
            min_df=1,
            sublinear_tf=True,
        )),
        ("clf", LogisticRegression(
            max_iter=1000,
            C=10,
            solver="lbfgs",
        )),
    ])

    pipeline.fit(names, labels)

    joblib.dump(pipeline, OUT)
    size_kb = OUT.stat().st_size // 1024
    print(f"Saved → {OUT}  ({size_kb} KB)")

    train_acc = pipeline.score(names, labels)
    categories = sorted(set(labels))
    print(f"Train samples: {len(rows)}  Categories: {len(categories)}  Train acc: {train_acc:.3f}")
    print(f"Labels: {', '.join(categories)}")


if __name__ == "__main__":
    main()
