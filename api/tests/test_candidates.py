"""precompute_candidates: every returned name must satisfy the constraints."""
import pytest

from agents import NameGenDeps, precompute_candidates, validate_candidates, RankedNamesOutput, NameCandidate
from constraints import Constraints
from preferences import PreferenceModel
from vector_search import SimilarName

NAMES = {
    "F": [("Emma", 90000), ("Luna", 40000), ("Lila", 30000), ("Lucy", 50000), ("Mia", 60000),
          ("Isabella", 70000), ("Hannah", 80000), ("Anna", 85000), ("Lola", 20000), ("Leah", 45000)],
}


class FakeDataset:
    def names_for(self, sex, min_count=0):
        return [(n, c) for n, c in NAMES.get(sex, []) if c >= min_count]

    def known_count(self, name, sex):
        return dict(NAMES.get(sex, [])).get(name.title(), 0)

    def sex_stats(self, sex):
        return {n: {"total_count": c} for n, c in NAMES.get(sex, [])}

    def best_stats(self, name):
        return None

    def get_trend(self, name, sex):
        return {"trend": "rising", "total_count": self.known_count(name, sex)}


class FakeVectors:
    def search(self, query, sex, top_k):
        return [SimilarName(name="Zzzzz", sex="F", score=0.9, count=1),   # not a real name
                SimilarName(name="Luna", sex="F", score=0.8, count=10)]

    def get_embedding(self, text):
        return [1.0, 0.0] if text[0] in "LE" else [0.0, 1.0]


def _deps(liked=(), rejected=()):
    d = NameGenDeps(vector_search=FakeVectors(), dataset=FakeDataset())
    d._liked_names, d._rejected_names = list(liked), list(rejected)
    d.pref_model = PreferenceModel(list(liked), list(rejected), embed=d.vector_search.get_embedding,
                                   origin=lambda n: "latin")
    return d


def _constraints(**kw):
    d = FakeDataset()
    return Constraints(sex="F", known_count=d.known_count, min_known_count=50, **kw)


async def test_all_results_satisfy_constraints():
    c = _constraints(starting_letter="L", exclude={"luna"})
    out = await precompute_candidates(_deps(liked=["Lucy"]), c, n_candidates=10)
    names = [r["name"] for r in out]
    assert names and all(n[0] == "L" for n in names)
    assert "Luna" not in names and "Zzzzz" not in names


async def test_preferences_rank_results():
    c = _constraints()
    out = await precompute_candidates(_deps(liked=["Lucy"], rejected=["Hannah"]), c, n_candidates=10)
    names = [r["name"] for r in out]
    assert names.index("Lila") < names.index("Mia")   # L/E-names embed near the liked name


async def test_no_valid_names_returns_empty():
    out = await precompute_candidates(_deps(), _constraints(starting_letter="Q"))
    assert out == []


async def test_spelling_variants_deduped():
    NAMES["F"] += [("Lyla", 1000), ("Lila", 30000)]
    try:
        out = await precompute_candidates(_deps(), _constraints(starting_letter="L"), n_candidates=10)
        assert sum(r["name"] in ("Lila", "Lyla") for r in out) == 1
    finally:
        NAMES["F"] = NAMES["F"][:10]


def _cand(name):
    return NameCandidate(name=name, meaning="m", origin="latin", uniqueness=0.5, nickname=name,
                         score=0.9, why_this_name="w")


async def test_validate_drops_llm_violations_and_backfills():
    class Req:
        gender = "girl"; starting_letter = "L"; length = None; styles = []
        last_name = None; siblings = []; names_to_avoid = []
    llm = RankedNamesOutput(candidates=[_cand("Luna"), _cand("Xanthippe"), _cand("Emma")])
    deps = _deps()
    out = await validate_candidates(llm, Req(), deps)
    names = [c.name for c in out.candidates]
    assert names[0] == "Luna"
    assert "Xanthippe" not in names and "Emma" not in names
    assert len(names) >= 3 and all(n[0] == "L" for n in names)


async def test_liked_names_are_never_offered_back():
    c = _constraints(starting_letter="L")
    out = await precompute_candidates(_deps(liked=["Lucy", "Luna"]), c, n_candidates=10)
    names = [r["name"] for r in out]
    assert names and "Lucy" not in names and "Luna" not in names


async def test_spelling_variants_of_excluded_names_are_not_offered():
    # "Lucy" was already shown/rejected, so its phonetic twin "Lusy" must not come back,
    # while an unrelated name that merely shares the initial still can
    NAMES["F"] += [("Lusy", 30000)]
    try:
        c = _constraints(exclude={"lucy"})
        out = await precompute_candidates(_deps(), c, n_candidates=20)
        names = [r["name"] for r in out]
        assert "Lucy" not in names and "Lusy" not in names
        assert "Lila" in names
    finally:
        NAMES["F"].pop()
