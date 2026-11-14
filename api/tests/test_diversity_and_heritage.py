"""Suggestions must not lock onto one cluster or one culture: found in a real session (see the commit message)."""
import agents
from agents import (_diverse_pick, family_background, precompute_candidates, resolve_origin, sound_rejected_endings,
                    split_backgrounds)
from tests.test_candidates import _constraints, _deps
from sqlmodel import Session
import db as D


def test_multiple_heritages_in_one_field_are_split_and_both_parents_are_combined():
    assert split_backgrounds("Swiss, Irish") == ["Swiss", "Irish"]
    assert split_backgrounds("Irish and Chinese / Swiss") == ["Irish", "Chinese", "Swiss"]
    assert split_backgrounds("irish, Irish") == ["irish"] and split_backgrounds(None) == []
    assert family_background("Swiss, Irish", "Chinese") == "Swiss, Irish, Chinese"
    assert family_background(None, None) is None
    assert resolve_origin("Swiss") == "germanic" and resolve_origin("Irish") == "celtic"


async def test_every_stated_heritage_is_looked_up_not_just_the_first(monkeypatch):
    asked = []

    async def fake_heritage(background, sex, n=40):
        asked.append(background)
        return []

    monkeypatch.setattr(agents, "heritage_names", fake_heritage)
    await precompute_candidates(_deps(liked=["Lucy"]), _constraints(), cultural_background="Swiss, Irish, Chinese", n_candidates=5)
    assert asked == ["Swiss", "Irish", "Chinese"]


def _c(name, score, origin="latin"):
    return {"name": name, "score": score, "origin": origin}


def test_a_cluster_of_look_alikes_cannot_fill_the_top_of_the_list():
    scored = [_c("Braxton", 0.90), _c("Paxton", 0.89), _c("Daxton", 0.88), _c("Colton", 0.87), _c("Easton", 0.86),
              _c("Felix", 0.80), _c("Jonas", 0.79), _c("Stefan", 0.78)]
    top5 = [c["name"] for c in _diverse_pick(scored, 5)]
    assert sum(n.endswith("ton") for n in top5) <= 3 and "Felix" in top5
    assert [c["name"] for c in _diverse_pick(scored, 8)][0] == "Braxton"           # the best name still leads
    assert len(_diverse_pick(scored, 20)) == 8                                       # never invents or duplicates


def test_diverse_pick_still_drops_spelling_variants_and_keeps_scores_unchanged():
    scored = [_c("Aiden", 0.9), _c("Aidan", 0.89), _c("Ayden", 0.88), _c("Felix", 0.5)]
    out = _diverse_pick(scored, 4)
    assert [c["name"] for c in out] == ["Aiden", "Felix"] and out[0]["score"] == 0.9


def test_origin_pile_up_is_discouraged_but_a_clearly_better_name_still_wins():
    scored = [_c(f"N{i}", 0.90 - i * 0.001, "celtic") for i in range(5)] + [_c("Other", 0.85, "latin")]
    names = [c["name"] for c in _diverse_pick(scored, 6)]
    assert names.index("Other") < 5                      # not left until the end
    solo = [_c("A", 0.9, "celtic"), _c("B", 0.5, "latin")]
    assert [c["name"] for c in _diverse_pick(solo, 2)] == ["A", "B"]


def test_sound_rejected_endings_need_repeated_dislike_and_are_offset_by_likes():
    rej = ["Braxton", "Layton", "Easton", "Nolan"]
    assert sound_rejected_endings(rej, []) == {"ton"}
    assert sound_rejected_endings(rej, ["Paxton", "Brantley", "Kingston"]) == set()        # two liked "-ton" names offset it
    assert sound_rejected_endings(["Braxton"], []) == set()                                # one is not a pattern


async def test_names_ending_like_sound_rejects_are_scored_down():
    base = await precompute_candidates(_deps(liked=["Lucy"]), _constraints(), n_candidates=10)
    deps = _deps(liked=["Lucy"])
    deps._sound_rejected = ["Anna", "Hanna", "Ianna"]            # three names ending in "nna"
    pen = await precompute_candidates(deps, _constraints(), n_candidates=10)
    b = {c["name"]: c["score"] for c in base}
    p = {c["name"]: c["score"] for c in pen}
    assert p["Anna"] < b["Anna"] and p["Luna"] == b["Luna"]


def test_sound_rejections_are_read_from_the_latest_reason_of_currently_rejected_names(sqlite_engine):
    with Session(sqlite_engine) as db:
        db.add(D.UserSession(id="s"))
        db.commit()
        for n, reason in [("Braxton", "dislike_sound"), ("Layton", None), ("Bailey", "dislike_sound"), ("Nolan", "too_common")]:
            D.add_rejected_name(db, "s", n)
            D.record_event(db, "s", "reject", n, reason=reason)
        D.record_event(db, "s", "reject_reason", "Layton", reason="dislike_sound")       # asked afterwards
        D.record_event(db, "s", "reject_reason", "Nolan", reason="dislike_sound")        # changed their mind about the reason
        D.record_event(db, "s", "reject_reason", "Bailey", reason="meaning")             # ...and here, away from sound
        D.remove_rejected_name(db, "s", "Braxton")                                       # un-rejected: no longer counts
        assert sorted(D.get_sound_rejected_names(db, "s")) == ["Layton", "Nolan"]


# ---- rarer names for a stated heritage ------------------------------------------------------------------

def test_a_heritage_listed_name_may_be_rarer_but_never_invented_or_for_other_reasons():
    from constraints import Constraints
    counts = {"Wei": 300, "Rareone": 40, "Emma": 90000}
    c = Constraints(sex="M", min_known_count=1000, known_count=lambda n, s: counts.get(n.title(), 0))
    assert c.violations("Wei") and c.violations("Rareone")               # below the usual floor: refused
    c.heritage_names = {"wei", "rareone"}
    assert c.violations("Wei") == []                                      # listed for the heritage and in the data: allowed
    assert c.violations("Rareone")                                        # still refused: under 100 recorded uses
    assert c.violations("Unknownname") and not c.violations("Emma")       # invented stays out; ordinary names unaffected
    c.starting_letter = "L"
    assert c.violations("Wei") == ["doesn't start with L"]               # other hard constraints still apply


async def test_precompute_shows_a_rare_heritage_name_but_not_a_rare_name_without_one(monkeypatch):
    import tests.test_candidates as TC

    ds = TC.FakeDataset()
    TC.NAMES["F"].append(("Lian", 400))                                    # rare: under the 1,000 floor
    try:
        async def fake_heritage(background, sex, n=40):
            return ["Lian"] if background == "Chinese" else []

        monkeypatch.setattr(agents, "heritage_names", fake_heritage)
        c1 = TC._constraints()
        with_h = await precompute_candidates(TC._deps(liked=["Lucy"]), c1, cultural_background="Chinese", n_candidates=12)
        without = await precompute_candidates(TC._deps(liked=["Lucy"]), TC._constraints(), n_candidates=12)
        assert "Lian" in [x["name"] for x in with_h]
        assert "Lian" not in [x["name"] for x in without] and ds
    finally:
        TC.NAMES["F"].pop()
