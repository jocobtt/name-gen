from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlmodel import Field, Session, SQLModel, col, create_engine, select

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/namegen",
)

# Name the driver explicitly: SQLAlchemy >= 2.1 defaults a bare "postgresql://" to psycopg (v3),
# but this project installs psycopg2-binary.
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class UserSession(SQLModel, table=True):
    __tablename__ = "user_sessions"

    id: str = Field(
        default_factory=lambda: str(uuid.uuid4()), primary_key=True
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class LikedName(SQLModel, table=True):
    __tablename__ = "liked_names"

    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(foreign_key="user_sessions.id", index=True)
    name: str = Field(max_length=100)
    added_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class RejectedName(SQLModel, table=True):
    __tablename__ = "rejected_names"

    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(foreign_key="user_sessions.id", index=True)
    name: str = Field(max_length=100)
    added_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class SessionPreferences(SQLModel, table=True):
    __tablename__ = "session_preferences"

    session_id: str = Field(primary_key=True, foreign_key="user_sessions.id")
    preferences_json: str
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class NamePoolEntry(SQLModel, table=True):
    __tablename__ = "name_pool"

    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(foreign_key="user_sessions.id", index=True)
    name: str = Field(max_length=100)
    meaning: str
    origin: str = Field(max_length=100)
    uniqueness: float
    nickname: str = Field(max_length=100)
    score: float
    score_breakdown_json: str   # JSON-serialized ScoreBreakdown dict
    why_this_name: str
    shown: bool = Field(default=False, index=True)
    generation_run: int = Field(default=0)  # 0=first generation, 1=background refill
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class NameImpression(SQLModel, table=True):
    """One name shown to one user, with the context needed to evaluate the ranker offline.

    Outcomes are not stored here: a like or reject is joined in from liked_names / rejected_names
    (matching session and name), so un-liking in the UI is reflected without any extra bookkeeping.
    """
    __tablename__ = "name_impressions"

    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(foreign_key="user_sessions.id", index=True)
    batch_id: str = Field(index=True)       # one id per response, so rank is comparable within a batch
    name: str = Field(max_length=100)
    rank: int                               # 0 = first card shown in the batch
    score: float
    score_breakdown_json: str
    source: str = Field(max_length=20)      # generate | refine | pool | quick
    ranker_version: str = Field(max_length=50)
    config_id: str = Field(default="", max_length=20, index=True)   # -> run_configs: prompts, models, data, app build
    n_likes: int                            # taste signal available when this name was shown
    n_rejects: int
    shown_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class RunConfig(SQLModel, table=True):
    """What produced a batch of suggestions: ranker, prompt hash, LLM, embedding model, data, build."""
    __tablename__ = "run_configs"

    config_id: str = Field(primary_key=True, max_length=20)
    config_json: str
    first_seen: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class FeedbackEvent(SQLModel, table=True):
    """Append-only record of everything the user did. Unlike liked_names / rejected_names, an undo
    adds a row instead of erasing history, so 'liked then changed their mind' stays visible."""
    __tablename__ = "feedback_events"

    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(foreign_key="user_sessions.id", index=True)
    action: str = Field(max_length=20, index=True)   # like | unlike | reject | reject_reason | unreject | rate
    name: str | None = Field(default=None, max_length=100)
    reason: str | None = Field(default=None, max_length=30)   # reject reason, from REJECT_REASONS
    value: int | None = None                                  # rating 1-5 for action="rate"
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class RequestTrace(SQLModel, table=True):
    """One row per batch of suggestions: request shape, stage timings, LLM outcome. Joined to
    name_impressions on batch_id. Holds counts and flags only, never the family's names."""
    __tablename__ = "request_traces"

    trace_id: str = Field(primary_key=True, max_length=40)
    session_id: str = Field(foreign_key="user_sessions.id", index=True)
    batch_id: str = Field(index=True)
    source: str = Field(max_length=20)
    config_id: str = Field(default="", max_length=20, index=True)
    request_json: str
    stages_json: str                      # {"search": 0.12, "synthesis": 29.4, ...} seconds
    total_s: float
    llm_status: str = Field(max_length=12, index=True)   # n/a | ok | fallback
    llm_error: str = Field(default="", max_length=300)
    n_candidates: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ImpressionMeta(SQLModel, table=True):
    """How each shown name was selected. Separate from name_impressions so existing databases need
    no migration. Join on (batch_id, name)."""
    __tablename__ = "impression_meta"

    id: int | None = Field(default=None, primary_key=True)
    batch_id: str = Field(index=True)
    name: str = Field(max_length=100)
    trace_id: str = Field(default="", max_length=40)
    explored: bool = False                # True if an exploration draw put this name in the slot
    propensity: float = 1.0               # probability the policy gave this slot to this name
    epsilon: float = 0.0
    ranker_rank: int = 0                  # rank the ranker gave it (0 = best)


class BatchCandidate(SQLModel, table=True):
    """The validated candidate set a batch was chosen from, in the ranker's order. Dataset names only,
    no user data. Lets an alternative ranker be evaluated off-policy (see eval/offpolicy.py)."""
    __tablename__ = "batch_candidates"

    id: int | None = Field(default=None, primary_key=True)
    batch_id: str = Field(index=True)
    name: str = Field(max_length=100)
    ranker_rank: int
    score: float


REJECT_REASONS = ("too_common", "too_unusual", "dislike_sound", "family_or_ex", "meaning", "other")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def create_tables() -> None:
    SQLModel.metadata.create_all(engine)


def get_db():
    with Session(engine) as session:
        yield session


def get_or_create_session(db: Session, session_id: str) -> UserSession:
    row = db.get(UserSession, session_id)
    if row is None:
        row = UserSession(id=session_id)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def get_liked_names(db: Session, session_id: str) -> list[str]:
    rows = db.exec(
        select(LikedName)
        .where(LikedName.session_id == session_id)
        .order_by(col(LikedName.added_at))
    ).all()
    return [r.name for r in rows]


def add_liked_name(db: Session, session_id: str, name: str) -> None:
    exists = db.exec(
        select(LikedName).where(
            LikedName.session_id == session_id, LikedName.name == name
        )
    ).first()
    if not exists:
        db.add(LikedName(session_id=session_id, name=name))
        db.commit()


def remove_liked_name(db: Session, session_id: str, name: str) -> None:
    row = db.exec(
        select(LikedName).where(
            LikedName.session_id == session_id, LikedName.name == name
        )
    ).first()
    if row:
        db.delete(row)
        db.commit()


def get_rejected_names(db: Session, session_id: str) -> list[str]:
    rows = db.exec(
        select(RejectedName)
        .where(RejectedName.session_id == session_id)
        .order_by(col(RejectedName.added_at))
    ).all()
    return [r.name for r in rows]


def add_rejected_name(db: Session, session_id: str, name: str) -> None:
    exists = db.exec(
        select(RejectedName).where(
            RejectedName.session_id == session_id, RejectedName.name == name
        )
    ).first()
    if not exists:
        db.add(RejectedName(session_id=session_id, name=name))
        db.commit()


def remove_rejected_name(db: Session, session_id: str, name: str) -> None:
    row = db.exec(
        select(RejectedName).where(
            RejectedName.session_id == session_id, RejectedName.name == name
        )
    ).first()
    if row:
        db.delete(row)
        db.commit()


def upsert_session_preferences(db: Session, session_id: str, prefs: dict) -> None:
    row = db.get(SessionPreferences, session_id)
    if row is None:
        db.add(SessionPreferences(
            session_id=session_id,
            preferences_json=json.dumps(prefs),
        ))
    else:
        row.preferences_json = json.dumps(prefs)
        row.updated_at = datetime.now(timezone.utc)
        db.add(row)
    db.commit()


def get_session_preferences(db: Session, session_id: str) -> dict | None:
    row = db.get(SessionPreferences, session_id)
    if row is None:
        return None
    return dict(json.loads(row.preferences_json))


# ---------------------------------------------------------------------------
# Name pool CRUD
# ---------------------------------------------------------------------------

def save_pool_entries(
    db: Session, session_id: str, candidates: list, generation_run: int = 0, shown: bool = False
) -> int:
    """Persist candidates to the pool. Skips rejected names; returns the number newly inserted.

    With shown=True the candidates are being displayed to the user right now: new rows are
    stored as shown and already-pooled rows are flipped to shown, so later generations
    won't recommend them again.
    """
    existing = {
        r.name: r for r in db.exec(
            select(NamePoolEntry).where(NamePoolEntry.session_id == session_id)
        ).all()
    }
    rejected = set(get_rejected_names(db, session_id))

    inserted = 0
    changed = False
    for c in candidates:
        if c.name in rejected:
            continue
        row = existing.get(c.name)
        if row is not None:
            if shown and not row.shown:
                row.shown = True
                db.add(row)
                changed = True
            continue
        bd = c.score_breakdown.model_dump() if c.score_breakdown else {}
        db.add(NamePoolEntry(
            session_id=session_id,
            name=c.name,
            meaning=c.meaning,
            origin=c.origin,
            uniqueness=c.uniqueness,
            nickname=c.nickname,
            score=c.score,
            score_breakdown_json=json.dumps(bd),
            why_this_name=c.why_this_name,
            shown=shown,
            generation_run=generation_run,
        ))
        inserted += 1
    if inserted or changed:
        db.commit()
    return inserted


def get_shown_entries(db: Session, session_id: str) -> list[NamePoolEntry]:
    """Pool rows already displayed to this session, newest first."""
    return list(db.exec(
        select(NamePoolEntry)
        .where(NamePoolEntry.session_id == session_id, NamePoolEntry.shown == True)  # noqa: E712
        .order_by(col(NamePoolEntry.id).desc())
    ).all())


def get_shown_names(db: Session, session_id: str) -> list[str]:
    """Names this session has already been shown."""
    return list(db.exec(
        select(NamePoolEntry.name)
        .where(NamePoolEntry.session_id == session_id, NamePoolEntry.shown == True)  # noqa: E712
    ).all())


def pop_unshown_entries(db: Session, session_id: str, count: int) -> list[NamePoolEntry]:
    """Fetch up to `count` unshown pool entries and mark them shown in one transaction."""
    rows = db.exec(
        select(NamePoolEntry)
        .where(NamePoolEntry.session_id == session_id, NamePoolEntry.shown == False)  # noqa: E712
        .order_by(col(NamePoolEntry.generation_run), col(NamePoolEntry.id))
        .limit(count)
    ).all()
    for row in rows:
        row.shown = True
        db.add(row)
    if rows:
        db.commit()
    return list(rows)


def count_unshown_entries(db: Session, session_id: str) -> int:
    """Count unshown pool entries remaining for a session."""
    return len(db.exec(
        select(NamePoolEntry.id)
        .where(NamePoolEntry.session_id == session_id, NamePoolEntry.shown == False)  # noqa: E712
    ).all())


def get_pool_names(db: Session, session_id: str) -> list[str]:
    """Every name ever pooled for this session (shown or not)."""
    return list(db.exec(
        select(NamePoolEntry.name).where(NamePoolEntry.session_id == session_id)
    ).all())


def clear_unshown_entries(db: Session, session_id: str) -> None:
    """Delete pool entries the user hasn't seen (used when parameters change)."""
    rows = db.exec(
        select(NamePoolEntry)
        .where(NamePoolEntry.session_id == session_id, NamePoolEntry.shown == False)  # noqa: E712
    ).all()
    for row in rows:
        db.delete(row)
    if rows:
        db.commit()


# ---------------------------------------------------------------------------
# Impression log
# ---------------------------------------------------------------------------

def record_event(
    db: Session, session_id: str, action: str, name: str | None = None,
    reason: str | None = None, value: int | None = None,
) -> None:
    """Append a feedback event. Never raises: analytics must not break the user's click."""
    try:
        db.add(FeedbackEvent(session_id=session_id, action=action, name=name, reason=reason, value=value))
        db.commit()
    except Exception as exc:
        db.rollback()
        print(f"[events] not recorded: {exc}", flush=True)


def log_impressions(
    db: Session, session_id: str, candidates: list, source: str, ranker_version: str,
    config_id: str = "", config: dict | None = None,
) -> str:
    """Record that `candidates` (in display order) were shown. Returns the batch id."""
    batch_id = str(uuid.uuid4())
    try:
        if config_id and db.get(RunConfig, config_id) is None:
            db.add(RunConfig(config_id=config_id, config_json=json.dumps(config or {}, sort_keys=True)))
        n_likes = len(get_liked_names(db, session_id))
        n_rejects = len(get_rejected_names(db, session_id))
        for rank, c in enumerate(candidates):
            db.add(NameImpression(
                session_id=session_id,
                batch_id=batch_id,
                name=c.name,
                rank=rank,
                score=c.score,
                score_breakdown_json=json.dumps(c.score_breakdown.model_dump() if c.score_breakdown else {}),
                source=source,
                ranker_version=ranker_version,
                config_id=config_id,
                n_likes=n_likes,
                n_rejects=n_rejects,
            ))
        if candidates:
            db.commit()
    except Exception as exc:   # logging must never break serving names (e.g. an unknown session id)
        db.rollback()
        print(f"[impressions] not logged: {exc}", flush=True)
    return batch_id


def log_trace(db: Session, session_id: str, batch_id: str, trace, config_id: str = "") -> None:
    """Persist the request trace and per-impression selection metadata. Never raises."""
    try:
        db.add(RequestTrace(
            trace_id=trace.trace_id, session_id=session_id, batch_id=batch_id, source=trace.source,
            config_id=config_id, request_json=json.dumps(trace.request, sort_keys=True),
            stages_json=json.dumps(trace.stages, sort_keys=True), total_s=trace.total(),
            llm_status=trace.llm_status, llm_error=(trace.llm_error or "")[:300],
            n_candidates=trace.n_candidates,
        ))
        for slot in trace.slots:
            db.add(ImpressionMeta(
                batch_id=batch_id, name=slot["name"], trace_id=trace.trace_id,
                explored=bool(slot.get("explored")), propensity=float(slot.get("propensity", 1.0)),
                epsilon=trace.epsilon, ranker_rank=int(slot.get("ranker_rank", 0)),
            ))
        for rank, c in enumerate(getattr(trace, "candidates", None) or []):
            db.add(BatchCandidate(batch_id=batch_id, name=c["name"], ranker_rank=rank, score=float(c.get("score", 0.0))))
        db.commit()
    except Exception as exc:
        db.rollback()
        print(f"[trace] not recorded: {exc}", flush=True)


def log_failure_trace(db: Session, session_id: str, trace, source: str, exc: BaseException, config_id: str = "") -> None:
    """Record that a request failed and why, so failure rates are visible alongside successes. Never raises."""
    try:
        db.add(RequestTrace(
            trace_id=trace.trace_id, session_id=session_id, batch_id=f"failed-{trace.trace_id}", source=source,
            config_id=config_id, request_json=json.dumps(trace.request, sort_keys=True),
            stages_json=json.dumps(trace.stages, sort_keys=True), total_s=trace.total(), llm_status="error",
            llm_error=f"{type(exc).__name__}: {str(exc)[:120]}", n_candidates=trace.n_candidates,
        ))
        db.commit()
    except Exception as e:
        db.rollback()
        print(f"[trace] failure not recorded: {e}", flush=True)


_SESSION_TABLES = (LikedName, RejectedName, SessionPreferences, NamePoolEntry, NameImpression, FeedbackEvent, RequestTrace)


def get_rejected_by_reason(db: Session, session_id: str) -> dict[str, list[str]]:
    """Names the parent currently rejects, grouped by their latest stated reason (names with no reason are left out)."""
    rejected = set(get_rejected_names(db, session_id))
    latest: dict[str, str] = {}
    for e in db.exec(select(FeedbackEvent).where(FeedbackEvent.session_id == session_id).order_by(col(FeedbackEvent.id))).all():
        if e.action in ("reject", "reject_reason") and e.name and e.reason:
            latest[e.name] = e.reason
    out: dict[str, list[str]] = {}
    for n, reason in latest.items():
        if n in rejected:
            out.setdefault(reason, []).append(n)
    return out


def get_sound_rejected_names(db: Session, session_id: str) -> list[str]:
    """Names the parent currently rejects, whose latest stated reason is that they dislike the sound."""
    return get_rejected_by_reason(db, session_id).get("dislike_sound", [])


def delete_session_data(db: Session, session_id: str) -> dict[str, int]:
    """Erase everything stored about one session, including the logs, and return rows removed per table.

    Child tables go first (foreign keys), then the batch-keyed tables, which have no session column
    and are found through the session's batches. Idempotent: an unknown session removes nothing.
    """
    batch_ids = {i.batch_id for i in db.exec(select(NameImpression).where(NameImpression.session_id == session_id)).all()}
    batch_ids |= {t.batch_id for t in db.exec(select(RequestTrace).where(RequestTrace.session_id == session_id)).all()}
    removed: dict[str, int] = {}
    try:
        if batch_ids:
            for batch_model in (ImpressionMeta, BatchCandidate):
                batch_rows = db.exec(select(batch_model).where(col(batch_model.batch_id).in_(batch_ids))).all()
                removed[batch_model.__tablename__] = len(batch_rows)
                for r in batch_rows:
                    db.delete(r)
        for model in _SESSION_TABLES:
            rows = db.exec(select(model).where(col(model.session_id) == session_id)).all()
            removed[model.__tablename__] = len(rows)
            for r in rows:
                db.delete(r)
        db.flush()
        parent = db.get(UserSession, session_id)
        removed[UserSession.__tablename__] = 1 if parent else 0
        if parent:
            db.delete(parent)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return removed


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def stale_session_ids(db: Session, days: float, now: datetime | None = None) -> list[str]:
    """Sessions whose latest activity (creation, feedback, or a batch shown) is more than `days` old."""
    cutoff = _utc(now or datetime.now(timezone.utc)) - timedelta(days=days)
    last: dict[str, datetime] = {s.id: _utc(s.created_at) for s in db.exec(select(UserSession)).all()}
    for model, field in ((FeedbackEvent, "created_at"), (NameImpression, "shown_at"), (RequestTrace, "created_at")):
        for sid, ts in db.exec(select(model.session_id, func.max(getattr(model, field))).group_by(model.session_id)).all():
            if sid in last and ts is not None:
                last[sid] = max(last[sid], _utc(ts))
    return sorted(sid for sid, ts in last.items() if ts < cutoff)


def impression_outcomes(db: Session) -> list[dict]:
    """Every impression with its outcome: 'liked', 'rejected' or 'ignored'."""
    liked = {(r.session_id, r.name) for r in db.exec(select(LikedName)).all()}
    rejected = {(r.session_id, r.name) for r in db.exec(select(RejectedName)).all()}
    out = []
    for i in db.exec(select(NameImpression).order_by(col(NameImpression.id))).all():
        key = (i.session_id, i.name)
        out.append({
            "session_id": i.session_id, "batch_id": i.batch_id, "name": i.name, "rank": i.rank,
            "score": i.score, "source": i.source, "ranker_version": i.ranker_version, "config_id": i.config_id,
            "n_likes": i.n_likes, "n_rejects": i.n_rejects,
            "outcome": "liked" if key in liked else "rejected" if key in rejected else "ignored",
        })
    return out
