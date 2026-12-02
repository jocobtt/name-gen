"""Erasing a session removes everything derived from it, and only that; retention finds idle sessions."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlmodel import Session, SQLModel, select

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import db as D  # noqa: E402
from tests.test_impressions import cand  # noqa: E402
from tracing import Trace  # noqa: E402


def _populate(db, sid):
    db.add(D.UserSession(id=sid))
    db.commit()
    D.add_liked_name(db, sid, "Ella")
    D.add_rejected_name(db, sid, "Zoe")
    D.upsert_session_preferences(db, sid, {"gender": "girl"})
    D.save_pool_entries(db, sid, [cand("Mia", 0.8)])
    D.record_event(db, sid, "like", "Ella")
    batch = D.log_impressions(db, sid, [cand("Ella", 0.9)], "generate", "v", "cfg")
    D.log_trace(db, sid, batch, Trace(source="generate", slots=[{"name": "Ella"}], candidates=[{"name": "Ella", "score": 0.9}]), "cfg")
    D.log_failure_trace(db, sid, Trace(), "generate", RuntimeError("x"), "cfg")


def _counts(engine):
    with Session(engine) as db:
        return {t.name: len(db.exec(t.select()).all()) for t in SQLModel.metadata.sorted_tables}


def test_delete_removes_one_session_everywhere_and_leaves_others(sqlite_engine):
    with Session(sqlite_engine) as db:
        _populate(db, "a")
        _populate(db, "b")
        before = _counts(sqlite_engine)
        removed = D.delete_session_data(db, "a")
    after = _counts(sqlite_engine)
    assert removed["user_sessions"] == 1 and removed["impression_meta"] == 1 and removed["batch_candidates"] == 1
    for table, n in before.items():
        if table in ("run_configs",):
            assert after[table] == n                           # shared build fingerprints are not user data
        else:
            assert after[table] == n // 2, table               # exactly session a's half is gone
    with Session(sqlite_engine) as db:
        assert D.get_liked_names(db, "b") == ["Ella"]
        assert D.delete_session_data(db, "a")["user_sessions"] == 0      # idempotent


def test_unknown_session_is_a_no_op(sqlite_engine):
    with Session(sqlite_engine) as db:
        assert sum(D.delete_session_data(db, "nobody").values()) == 0


def test_stale_sessions_are_found_by_latest_activity(sqlite_engine):
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    with Session(sqlite_engine) as db:
        db.add(D.UserSession(id="idle", created_at=now - timedelta(days=200)))
        db.add(D.UserSession(id="old-but-active", created_at=now - timedelta(days=200)))
        db.add(D.UserSession(id="new", created_at=now - timedelta(days=1)))
        db.commit()                                      # parents before children (foreign keys)
        db.add(D.FeedbackEvent(session_id="old-but-active", action="like", name="Ella", created_at=now - timedelta(days=2)))
        db.commit()
        assert D.stale_session_ids(db, 90, now=now) == ["idle"]
        assert D.stale_session_ids(db, 0.5, now=now) == ["idle", "new", "old-but-active"]


async def test_delete_endpoint_and_trace_header(client, sqlite_engine):
    sid = (await client.post("/sessions")).json()["session_id"]
    await client.post(f"/sessions/{sid}/liked-names/Ella")
    with Session(sqlite_engine) as db:
        D.save_pool_entries(db, sid, [cand("Ella", 0.9), cand("Mia", 0.8), cand("Zoe", 0.7)])
    r = await client.post("/next_names", json={"session_id": sid, "gender": "girl", "count": 3})
    trace_id = r.headers["x-trace-id"]
    with Session(sqlite_engine) as db:
        assert db.exec(select(D.RequestTrace)).one().trace_id == trace_id      # the header quotes the stored trace
    out = await client.delete(f"/sessions/{sid}")
    assert out.status_code == 200 and out.json()["deleted"]["user_sessions"] == 1
    assert sum(_counts(sqlite_engine)[t] for t in ("user_sessions", "name_impressions", "request_traces", "feedback_events", "impression_meta")) == 0
    assert json.dumps(out.json())                               # serialisable
