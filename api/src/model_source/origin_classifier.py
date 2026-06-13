"""Lazy-loading character n-gram origin classifier for baby names."""

import pathlib

_MODEL_PATH = pathlib.Path(__file__).parent.parent / "train" / "origin_classifier.pkl"
_pipeline = None
_cache: dict[str, dict] = {}


def _load():
    global _pipeline
    if _pipeline is None:
        import joblib
        _pipeline = joblib.load(str(_MODEL_PATH))
    return _pipeline


def predict_origin(name: str, top_k: int = 3) -> dict:
    """Classify a name's cultural origin using character n-gram patterns.

    Args:
        name: The baby name to classify.
        top_k: Number of origin alternatives to return.

    Returns:
        Dict with 'origin' (top label), 'confidence' (0-1), and 'alternatives' list.
    """
    cache_key = name.strip().lower()
    if cache_key in _cache:
        return _cache[cache_key]

    pipeline = _load()
    probs = pipeline.predict_proba([cache_key])[0]
    classes = pipeline.classes_
    ranked = sorted(zip(classes, probs), key=lambda x: x[1], reverse=True)
    top_label, top_prob = ranked[0]
    result = {
        "origin": str(top_label),
        "confidence": round(float(top_prob), 3),
        "alternatives": [
            {"origin": str(lbl), "confidence": round(float(p), 3)}
            for lbl, p in ranked[1:top_k]
        ],
    }
    _cache[cache_key] = result
    return result
