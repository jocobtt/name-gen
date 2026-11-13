import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlmodel import Session

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import breakdowns as BD  # noqa: E402
from db import FeedbackEvent, ImpressionMeta, UserSession  # noqa: E402


def test_position_table_counts_outcomes_and_explored_slots_separately():
    rows = [{"position": 0, "explored": False, "outcome": "liked"}, {"position": 0, "explored": False, "outcome": "rejected"},
            {"position": 0, "explored": True, "outcome": "liked"}, {"position": 1, "explored": None, "outcome": "ignored"}]
    t = BD.by_position(rows)
    assert t[0]["all"] == (3, 2, 1) and t[0]["explored"] == (1, 1, 0)
    assert t[1]["all"] == (1, 0, 0) and "explored" not in t[1]


def test_reject_reasons_come_from_the_reject_or_a_later_event_and_count_each_name_once():
    d = lambda day: datetime(2026, 3, day, 12, tzinfo=timezone.utc)      # noqa: E731  (Mar 2 is a Monday, week 10)
    e = lambda day, action, name, reason=None, s="s1": {"session_id": s, "name": name, "action": action, "reason": reason, "created_at": d(day)}  # noqa: E731
    ev = [e(2, "reject", "Zoe", "too_common"),                       # reason given at click time
          e(3, "reject", "Ava"), e(3, "reject_reason", "Ava", "meaning"),   # asked afterwards
          e(10, "reject", "Mia"),                                    # never gave a reason
          e(10, "reject", "Zoe", s="s2", reason="meaning"), e(11, "reject_reason", "Zoe", "other", s="s2"),   # changed it: last wins
          e(10, "like", "Ella")]
    r = BD.reasons_over_time(ev)
    assert r["buckets"] == ["2026-W10", "2026-W11"]
    assert r["reject_n"] == {"2026-W10": 2, "2026-W11": 2} and r["with_reason"] == {"2026-W10": 2, "2026-W11": 1}
    assert r["reasons"]["2026-W10"] == {"too_common": 1, "meaning": 1} and r["reasons"]["2026-W11"] == {"other": 1}
    assert "3 of 4 rejections carry a reason" in BD.render(BD.by_position([]), r)


def test_render_handles_no_rejections():
    assert "No rejections logged yet" in BD.render({}, BD.reasons_over_time([]))


async def test_loads_real_logged_rows_from_the_database(sqlite_engine):
    from db import log_impressions, record_event
    from tests.test_impressions import cand

    with Session(sqlite_engine) as db:
        db.add(UserSession(id="s1"))
        db.commit()
        record_event(db, "s1", "like", "Seed")
        batch = log_impressions(db, "s1", [cand("Ella", 0.9), cand("Mia", 0.8)], "generate", "v", "cfg")
        db.add(ImpressionMeta(batch_id=batch, name="Mia", explored=True, propensity=0.05, epsilon=0.2, ranker_rank=7))
        db.add(FeedbackEvent(session_id="s1", action="like", name="Mia"))
        db.commit()
    rows, events = BD.load(sqlite_engine)
    by_name = {(r["position"], r["explored"], r["outcome"]) for r in rows}
    assert by_name == {(0, None, "ignored"), (1, True, "liked")}
    assert {e["action"] for e in events} == {"like"}
