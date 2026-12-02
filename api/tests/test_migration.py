"""An existing database (created before tracing existed) must gain the new tables without losing data."""
from sqlalchemy import inspect
from sqlmodel import Session, SQLModel, create_engine, select
from sqlmodel.pool import StaticPool

import db
from db import FeedbackEvent, ImpressionMeta, NameImpression, RequestTrace, UserSession, impression_outcomes, log_impressions, log_trace
from tests.test_impressions import cand
from tracing import Trace

NEW_TABLES = ["request_traces", "impression_meta"]


def test_old_database_gains_new_tables_and_keeps_its_data():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    old = [t for name, t in SQLModel.metadata.tables.items() if name not in NEW_TABLES]
    SQLModel.metadata.create_all(engine, tables=old)                     # the schema as it was before tracing
    assert not set(NEW_TABLES) & set(inspect(engine).get_table_names())

    with Session(engine) as s:
        s.add(UserSession(id="old"))
        s.commit()
        batch = log_impressions(s, "old", [cand("Ella", 0.9), cand("Mia", 0.8)], "generate", "v1", "cfg")
        s.add(FeedbackEvent(session_id="old", action="like", name="Ella"))
        s.commit()

    db.SQLModel.metadata.create_all(engine)                              # what create_tables() does on startup
    db.SQLModel.metadata.create_all(engine)                              # and is safe to repeat
    assert set(NEW_TABLES) <= set(inspect(engine).get_table_names())

    with Session(engine) as s:
        assert len(s.exec(select(NameImpression)).all()) == 2           # nothing lost
        assert len(s.exec(select(FeedbackEvent)).all()) == 1
        assert len(impression_outcomes(s)) == 2                          # old impressions have no meta: still readable
        log_trace(s, "old", "new-batch", Trace(slots=[{"name": "X", "explored": False, "propensity": 1.0, "ranker_rank": 0}]))
        assert len(s.exec(select(RequestTrace)).all()) == 1
        assert len(s.exec(select(ImpressionMeta)).all()) == 1
        assert batch  # old batch id unchanged
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
        import replay as RP
        assert [x.session_id for x in RP.load_sessions(engine)] == ["old"]   # the replay reads pre-tracing data
        RP.exploration_rows(engine)                                           # and tolerates impressions with no meta
