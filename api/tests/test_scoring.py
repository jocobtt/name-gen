from agents import resolve_origin
from model_source.statistical_model import score_name

OLD = {"n_years": 140, "peak_year": 1925, "total_count": 3_000_000}
NEW = {"n_years": 12, "peak_year": 2014, "total_count": 20_000}


def _style(name, styles, stats):
    return score_name(name, "stable", styles=styles, stats=stats)["scores"]["style"]


def test_classic_prefers_long_lived_names():
    assert _style("Dorothy", ["classic"], OLD) > _style("Jurnee", ["classic"], NEW)


def test_modern_prefers_recent_peaks():
    assert _style("Jurnee", ["modern"], NEW) > _style("Dorothy", ["modern"], OLD)


def test_unique_prefers_rarer_names():
    assert _style("Jurnee", ["unique"], NEW) > _style("Dorothy", ["unique"], OLD)


def test_no_styles_is_neutral():
    assert _style("Emma", [], OLD) == 0.5


def test_affinity_dominates_when_present():
    hi = score_name("A", "stable", preference_affinity=0.9)["total"]
    lo = score_name("A", "stable", preference_affinity=0.1)["total"]
    assert hi - lo > 0.4


def test_resolve_origin_aliases():
    assert resolve_origin("Irish-American") == "celtic"
    assert resolve_origin("Japanese") == "eastasian"
    assert resolve_origin("Texan") is None and resolve_origin(None) is None
