import numpy as np

from preferences import PreferenceModel, name_profile, spelling_profile, usage_arc

# Toy embedding: names starting with a vowel cluster together, consonants elsewhere
def _embed(name):
    return [1.0, 0.1] if name[0].lower() in "aeiou" else [0.1, 1.0]


def _model(liked, rejected):
    return PreferenceModel(liked, rejected, embed=_embed, origin=lambda n: "latin")


def test_no_labels_means_no_signal():
    score, nearest = _model([], []).affinity("Emma")
    assert score is None and nearest == []


def test_likes_pull_up_rejections_push_down():
    m = _model(["Emma", "Olivia"], ["Brad", "Kyle"])
    liked_like, nearest = m.affinity("Ava")
    rejected_like, _ = m.affinity("Brock")
    assert liked_like > 0.5 > rejected_like
    assert set(nearest) <= {"Emma", "Olivia"}


def test_few_examples_stay_near_neutral():
    score, _ = _model(["Emma"], []).affinity("Zed")
    assert 0.3 < score < 0.8


def test_feature_profile_learns_endings():
    # Embeddings are uninformative here; the naive-Bayes profile must carry the signal
    flat = lambda n: [1.0, 1.0]
    m = PreferenceModel(
        ["Mia", "Lia", "Ria", "Nia"], ["Jack", "Mark", "Dirk", "Rick"],
        embed=flat, origin=lambda n: "latin",
    )
    assert m.affinity("Tia")[0] > m.affinity("Zack")[0]


def test_scores_are_bounded():
    m = _model(["Emma"] * 3, ["Brad"] * 3)
    for n in ["Emma", "Brad", "Xavier"]:
        assert 0.0 <= m.affinity(n)[0] <= 1.0


# ---- taste summary -------------------------------------------------------------------
from preferences import summarize_taste


def _taste(liked, origin="celtic", year=1925):
    return summarize_taste(liked, count_syllables_stub, lambda n: origin, lambda n: year)


def count_syllables_stub(name):
    return 2


def test_taste_needs_at_least_two_likes():
    assert summarize_taste(["Emma"], count_syllables_stub, lambda n: "x", lambda n: 1990) is None
    assert summarize_taste([], count_syllables_stub, lambda n: "x", lambda n: 1990) is None


def test_taste_states_shared_traits():
    s = _taste(["Eleanor", "Josephine", "Beatrice"])
    assert "2-syllable names" in s and "Celtic origins" in s and "1920s" in s
    assert s.startswith("You tend to like ") and s.endswith(".")


def test_taste_stays_quiet_when_nothing_is_shared():
    origins = iter(["latin", "celtic", "greek"])
    years = iter([1900, 1990, 2015])
    s = summarize_taste(["A", "B", "C"], lambda n: {"A": 1, "B": 2, "C": 3}[n],
                        lambda n: next(origins), lambda n: next(years))
    assert s is None


def _row(first_year=1970, c70=200.0, c90=200.0, c20=200.0, peak=2015, trend="stable", total=50000):
    return {"first_year": first_year, "c70": c70, "c90": c90, "c20": c20,
            "peak_year": peak, "trend": trend, "total_count": total}


def test_usage_arc_separates_revivals_fads_and_coinages():
    assert usage_arc(_row(c70=245, c90=288, c20=4772)) == "revival"      # Eleanor
    assert usage_arc(_row(c70=755, c90=312, c20=169)) == "faded"         # Sally
    assert usage_arc(_row(first_year=1992, c70=0, c90=15, c20=705)) == "novel"   # Saylor
    assert usage_arc(_row(c70=204, c90=66, c20=201)) == "steady"         # Florence
    assert usage_arc(None) == "none"


def test_likes_alone_prefer_revivals_over_faded_names():
    # No rejections at all: the model must still learn "vintage names that came back"
    stats = {
        "Eleanor": _row(c70=245, c90=288, c20=4772), "Josephine": _row(c70=353, c90=648, c20=2519),
        "Beatrice": _row(c70=298, c90=172, c20=464), "Clementine": _row(c70=5, c90=4, c20=379),
        "Sally": _row(c70=755, c90=312, c20=169),
    }
    m = PreferenceModel(["Eleanor", "Josephine", "Beatrice"], [], embed=lambda n: [1.0, 1.0],
                        origin=lambda n: "latin", stats=stats.get)
    m.set_background([name_profile(n, r) for n, r in stats.items()])
    assert m.quick_score("Clementine") > m.quick_score("Sally")


def test_single_rare_ending_cannot_dominate():
    # A lone shared 2-letter ending must not outweigh a mismatch on everything else
    stats = {"Eleanor": _row(c70=245, c90=288, c20=4772), "Amor": _row(first_year=1980, c70=1, c90=5, c20=100)}
    m = PreferenceModel(["Eleanor"], [], embed=lambda n: [1.0, 1.0], origin=lambda n: "latin", stats=stats.get)
    m.set_background([name_profile(n, r) for n, r in stats.items()])
    assert m.quick_score("Amor") < 0.8


def test_spelling_profile_describes_structure():
    p = spelling_profile("Ellie")
    assert p["double"] == "yes" and p["first_class"] == "V" and p["last_class"] == "V"
    assert p["has_l"] == "1" and p["has_z"] == "0" and p["rare_letters"] == "0"
    q = spelling_profile("Zack")
    assert q["double"] == "no" and q["rare_letters"] == "2" and q["cv_start"] == "CV"   # z, k are uncommon letters
    assert q["first_class"] == "C" and q["has_z"] == "1"


def _spelling_model(liked):
    names = ["Ellie", "Emma", "Bella", "Hannah", "Jenny", "Jacob", "Luke", "Noah", "Ava", "Zoe", "Max", "Kai",
             "Olivia", "Mason", "Grace", "Tess", "Leo", "Nina"]
    m = PreferenceModel(liked, [], embed=lambda n: [1.0, 1.0], origin=lambda n: "latin")
    m.set_background([name_profile(n, None) for n in names])
    return m


def test_double_letter_taste_is_learned_from_likes_alone():
    # Embeddings are flat and no usage stats exist: only spelling features can carry this signal
    m = _spelling_model(["Ellie", "Emma", "Bella", "Hannah"])
    assert m.quick_score("Jenny") > m.quick_score("Jacob") + 0.05


def test_uncommon_letter_taste_generalises_across_letters():
    # Likes contain a Z, a K and an X; an unseen name with a Z should still beat one with none
    m = _spelling_model(["Zoe", "Kai", "Max"])
    assert m.quick_score("Zack") > m.quick_score("Olivia")


def test_history_bands_separate_vintage_from_modern_names():
    harold = {"c_early": 8000.0, "c_mid": 6000.0, "c20": 190.0, "c70": 1100.0, "c90": 500.0, "first_year": 1970, "peak_year": 1971}
    saylor = {"c_early": 0.0, "c_mid": 0.0, "c20": 45.0, "c70": 0.0, "c90": 0.0, "first_year": 2005, "peak_year": 2019}
    assert name_profile("Harold", harold)["early"] == "n4"
    assert name_profile("Saylor", saylor)["early"] == "n0"
    assert name_profile("Unknown", None)["early"] == "none"   # no stats: no claim about history


def test_vintage_taste_is_learned_from_history():
    vintage = {n: {"c_early": 3000.0, "c_mid": 2500.0, "c20": 200.0, "c70": 1000.0, "c90": 400.0, "first_year": 1970, "peak_year": 1975}
               for n in ("Harold", "Walter", "Clarence", "Elmer")}
    modern = {n: {"c_early": 0.0, "c_mid": 0.0, "c20": 3000.0, "c70": 0.0, "c90": 0.0, "first_year": 2005, "peak_year": 2015}
              for n in ("Jaxon", "Kaiden", "Zayne", "Brantley")}
    stats = {**vintage, **modern}
    m = PreferenceModel(["Harold", "Walter"], [], embed=lambda n: [0.5, 0.5], origin=lambda n: "latin",
                        stats=lambda n: stats.get(n))
    m.set_background([name_profile(n, s) for n, s in stats.items()])
    assert m._naive_bayes("Clarence", with_origin=False) > m._naive_bayes("Zayne", with_origin=False)
