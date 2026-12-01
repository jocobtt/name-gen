from sqlmodel import Session

from agents import NameCandidate, ScoreBreakdown
from db import UserSession, impression_outcomes, log_impressions, add_liked_name, add_rejected_name


def cand(name: str, score: float) -> NameCandidate:
    return NameCandidate(
        name=name, meaning="m", origin="o", uniqueness=0.5, nickname="n", score=score,
        score_breakdown=ScoreBreakdown(trend=0.5, length=0.5, letter=0.5, style=0.5, affinity=0.2),
        why_this_name="w",
    )


def test_impressions_record_rank_context_and_outcome(sqlite_engine):
    with Session(sqlite_engine) as db:
        db.add(UserSession(id="s1"))
        db.commit()
        add_liked_name(db, "s1", "Emma")

        batch = log_impressions(db, "s1", [cand("Ella", 0.9), cand("Mia", 0.8), cand("Zoe", 0.7)], "pool", "v-test")
        add_liked_name(db, "s1", "Ella")
        add_rejected_name(db, "s1", "Zoe")

        rows = impression_outcomes(db)

    assert [(r["name"], r["rank"], r["outcome"]) for r in rows] == [
        ("Ella", 0, "liked"), ("Mia", 1, "ignored"), ("Zoe", 2, "rejected"),
    ]
    assert {r["batch_id"] for r in rows} == {batch}
    assert all(r["n_likes"] == 1 and r["n_rejects"] == 0 and r["ranker_version"] == "v-test" for r in rows)


def test_unknown_session_never_raises(sqlite_engine):
    with Session(sqlite_engine) as db:
        log_impressions(db, "no-such-session", [cand("Ella", 0.9)], "quick", "v-test")
        assert impression_outcomes(db) == []


async def test_next_names_logs_what_it_served(client, sqlite_engine):
    from db import save_pool_entries

    sid = (await client.post("/sessions")).json()["session_id"]
    with Session(sqlite_engine) as db:
        save_pool_entries(db, sid, [cand(n, 0.9 - i / 10) for i, n in enumerate(["Ella", "Mia", "Zoe", "Ava"])])

    r = await client.post("/next_names", json={"session_id": sid, "gender": "girl", "count": 3})
    assert r.status_code == 200
    served = [c["name"] for c in r.json()["results"]]

    with Session(sqlite_engine) as db:
        rows = impression_outcomes(db)
    assert [x["name"] for x in rows] == served
    assert [x["rank"] for x in rows] == [0, 1, 2]
    assert {x["source"] for x in rows} == {"pool"}
