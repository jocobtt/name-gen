import pytest

import db  # noqa: F401  registers tables on SQLModel.metadata before create_all runs
from httpx import AsyncClient, ASGITransport
from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool


class MockVectorSearch:
    def search(self, query, sex, top_k):
        from vector_search import SimilarName
        names = [
            SimilarName(name="Emma", sex="F", score=0.95, count=50000),
            SimilarName(name="Ella", sex="F", score=0.91, count=40000),
            SimilarName(name="Liam", sex="M", score=0.88, count=45000),
        ]
        filtered = [n for n in names if sex is None or n.sex == sex]
        return filtered[:top_k]


class MockNameDataset:
    def get_trend(self, name, sex):
        return {
            "name": name.title(),
            "sex": sex.upper(),
            "total_count": 10000,
            "peak_year": 2015,
            "peak_count": 5000,
            "trend": "rising",
            "recent_count": 3000,
        }


@pytest.fixture
def sqlite_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # SQLite ignores foreign keys unless asked; Postgres enforces them, so tests must too
    @event.listens_for(engine, "connect")
    def _enforce_fks(dbapi_conn, _record):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    SQLModel.metadata.create_all(engine)
    yield engine
    SQLModel.metadata.drop_all(engine)


@pytest.fixture
async def client(sqlite_engine, monkeypatch):
    import app as app_module
    from db import get_db

    def override_get_db():
        with Session(sqlite_engine) as session:
            yield session

    monkeypatch.setattr(app_module, "create_tables", lambda: None)
    # Background steps open their own sessions on this engine — keep them off the real database
    monkeypatch.setattr(app_module, "db_engine", sqlite_engine)
    # ...and code that imports the engine lazily (agents.load_preferences without a session) must not
    # reach for the default DATABASE_URL either
    import db as db_module
    monkeypatch.setattr(db_module, "engine", sqlite_engine)
    monkeypatch.setattr(app_module, "_vector_search", MockVectorSearch())
    monkeypatch.setattr(app_module, "_name_dataset", MockNameDataset())

    app_module.app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(transport=ASGITransport(app=app_module.app), base_url="http://test") as ac:
        yield ac

    app_module.app.dependency_overrides.clear()


