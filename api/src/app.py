from dotenv import find_dotenv, load_dotenv
load_dotenv(find_dotenv())  # must run before any module that reads env vars

from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import asyncio
import json
import uvicorn
from typing import Optional, List
import os

from agents import (
    family_background,
    run_smart_pipeline,
    run_fast_pipeline,
    validate_candidates,
    precompute_candidates,
    load_preferences,
    build_constraints,
    _candidate_from_scored,
    NameGenDeps,
    NameCandidate,
    ScoreBreakdown,
)
from preferences import RANKER_VERSION  # noqa: F401  (re-exported for tests)
from versioning import current_config
from tracing import Trace, summarize_request
from vector_search import VectorSearchService, get_vector_search_service
from name_dataset import NameDataset, get_name_dataset
from db import (
    Session as DbSession,
    engine as db_engine,
    NamePoolEntry,
    create_tables,
    log_impressions,
    log_failure_trace,
    log_trace,
    delete_session_data,
    record_event,
    REJECT_REASONS,
    get_db,
    get_or_create_session,
    get_liked_names,
    add_liked_name,
    remove_liked_name,
    get_rejected_names,
    add_rejected_name,
    remove_rejected_name,
    upsert_session_preferences,
    get_session_preferences,
    save_pool_entries,
    pop_unshown_entries,
    count_unshown_entries,
    get_pool_names,
    get_shown_names,
    get_shown_entries,
    clear_unshown_entries,
)

# Guard against duplicate background refill tasks per session
_active_refills: set[str] = set()

# Singletons initialized on startup
_vector_search: Optional[VectorSearchService] = None
_name_dataset: Optional[NameDataset] = None


class SmartNameRequest(BaseModel):
    gender: str
    name1: Optional[str] = None
    name2: Optional[str] = None
    background1: Optional[str] = None
    background2: Optional[str] = None
    last_name: Optional[str] = None
    siblings: Optional[List[str]] = []
    traditions: Optional[str] = None
    styles: Optional[List[str]] = []
    length: Optional[str] = None
    starting_letter: Optional[str] = None
    names_to_avoid: Optional[List[str]] = []
    liked_names: Optional[List[str]] = []
    session_id: Optional[str] = None


class RefineRequest(BaseModel):
    session_id: str
    message: str
    gender: Optional[str] = None            # only needed if the session has no saved parameters
    history: Optional[List[dict]] = []      # [{"role": "user"|"assistant", "content": str}]


class SimilarNamesRequest(BaseModel):
    query_name: str
    sex: Optional[str] = None     # "M", "F", or None for unfiltered
    top_k: Optional[int] = 10     # clamped to 1-50


class SimilarNameResult(BaseModel):
    name: str
    sex: str
    score: float
    count: int


class SimilarNamesResponse(BaseModel):
    results: List[SimilarNameResult]
    query_name: str
    backend: str


class QuickNamesRequest(BaseModel):
    session_id: Optional[str] = None
    gender: str
    count: Optional[int] = 10        # clamped to 5-25
    exclude_names: Optional[List[str]] = []


class QuickNameResult(BaseModel):
    name: str
    sex: str
    score: float
    score_breakdown: dict
    origin: str
    similarity: float


class QuickNamesResponse(BaseModel):
    results: List[QuickNameResult]
    source: str   # "liked_names" or "popular"


class NextNamesRequest(BaseModel):
    session_id: str
    gender: str
    count: Optional[int] = 5       # clamped 3-10
    exclude_names: Optional[List[str]] = []


class NextNamesResponse(BaseModel):
    results: List[NameCandidate]   # full LLM-quality candidates from pool
    source: str                    # "pool" | "pool+quick" | "quick"
    pool_remaining: int            # unshown entries left after this response
    refill_triggered: bool


async def _ensure_opensearch_seeded() -> None:
    """Seed the baby_names index if it is missing or empty. No-op if already seeded."""
    import sys
    opensearch_url = os.environ.get("OPENSEARCH_URL", "http://localhost:9200")
    index = os.environ.get("OPENSEARCH_INDEX", "baby_names")

    try:
        from opensearchpy import OpenSearch
        client = OpenSearch(hosts=[opensearch_url], http_compress=True, use_ssl=False, verify_certs=False)
        try:
            count = client.count(index=index).get("count", 0)
        except Exception:
            count = 0
        if count > 0:
            print(f"[startup] OpenSearch '{index}' has {count:,} docs — seeding skipped", flush=True)
            return
    except Exception as exc:
        print(f"[startup] Cannot reach OpenSearch ({exc}) — seeding skipped", flush=True)
        return

    seed_script = os.path.join(os.path.dirname(__file__), "scripts", "seed_opensearch.py")
    print(f"[startup] OpenSearch '{index}' is empty — seeding now (~60s)…", flush=True)
    proc = await asyncio.create_subprocess_exec(
        sys.executable, seed_script,
        "--opensearch-url", opensearch_url,
        "--index", index,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    stdout, _ = await proc.communicate()
    if proc.returncode == 0:
        print("[startup] OpenSearch seeding complete", flush=True)
    else:
        print(f"[startup] OpenSearch seeding failed (rc={proc.returncode}):\n{stdout.decode()}", flush=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _vector_search, _name_dataset
    create_tables()
    _vector_search = get_vector_search_service()
    _name_dataset = get_name_dataset()
    await _ensure_opensearch_seeded()
    # Pre-warm lazy models so first user request is not slow
    _name_dataset.get_popular_names("F", 1)
    _vector_search.search("Emma", "F", 1)
    yield


app = FastAPI(lifespan=lifespan)

_cors_origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Trace-Id"],      # so the browser can read it and quote it in a bug report
)


# https://testdriven.io/blog/developing-a-single-page-app-with-fastapi-and-vuejs/
# https://blog.logrocket.com/deploying-fastapi-applications-to-vercel/
@app.get("/")
def home():
    return "Welcome to baby name generator!"

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/similar_names", response_model=SimilarNamesResponse)
async def similar_names(data: SimilarNamesRequest):
    top_k = max(1, min(data.top_k or 10, 50))
    sex_filter = data.sex.upper() if data.sex else None
    assert _vector_search is not None
    results = _vector_search.search(data.query_name, sex_filter, top_k)
    return SimilarNamesResponse(
        results=[SimilarNameResult(name=r.name, sex=r.sex, score=r.score, count=r.count) for r in results],
        query_name=data.query_name,
        backend=os.environ.get("VECTOR_BACKEND", "opensearch"),
    )


async def _run_pipeline(data: "SmartNameRequest", deps: NameGenDeps):
    """Fast (default) or ReAct pipeline; either way the result satisfies every hard constraint."""
    if os.getenv("USE_FAST_PIPELINE", "true").lower() == "true":
        return await run_fast_pipeline(data, deps, family_context=build_smart_prompt(data))
    deps.trace.request = summarize_request(data)
    output = await run_smart_pipeline(build_smart_prompt(data), deps=deps)
    with deps.trace.stage("validation"):
        result = await validate_candidates(output, data, deps)
    deps.trace.n_candidates = len(result.candidates)
    return result


async def _quick_candidates(
    db: DbSession, session_id: Optional[str], gender: str, count: int, exclude: set[str]
) -> list[dict]:
    """LLM-free candidates honouring the session's saved parameters and learned preferences."""
    prefs = (get_session_preferences(db, session_id) if session_id else None) or {}
    req = SmartNameRequest(**{**prefs, "gender": gender, "session_id": session_id})
    req.names_to_avoid = list(set(req.names_to_avoid or []) | exclude)
    deps = NameGenDeps(
        vector_search=_vector_search,
        dataset=_name_dataset,
        session_id=session_id,
        db_session=db,
    )
    await load_preferences(deps)
    candidates: list[dict] = await precompute_candidates(
        deps,
        build_constraints(req, deps),
        cultural_background=family_background(req.background1, req.background2),
        preferred_length=req.length,
        preferred_letter=req.starting_letter,
        styles=req.styles,
        n_candidates=count,
        sample_size=60,
    )
    return candidates


def _log_shown(
    db: DbSession, session_id: str, candidates: list, source: str, trace: Trace | None = None
) -> None:
    """Record what was shown, and the trace of how it was produced.

    Analytics must never cost the user their names: anything that goes wrong here is logged and dropped.
    """
    try:
        config_id, config = current_config()
        batch_id = log_impressions(db, session_id, candidates, source, RANKER_VERSION, config_id, config)
        trace = trace or Trace()
        trace.source = source
        if not trace.slots:    # selection was the ranker's own order (pool, quick, refine): no exploration
            trace.slots = [{"name": c.name, "explored": False, "propensity": 1.0, "ranker_rank": i}
                           for i, c in enumerate(candidates)]
        log_trace(db, session_id, batch_id, trace, config_id)
        print(f"[trace] id={trace.trace_id} source={source} llm={trace.llm_status} total_s={trace.total()}", flush=True)
    except Exception as exc:
        print(f"[trace] not logged: {exc}", flush=True)


def _log_failed(session_id: str | None, trace: Trace, source: str, exc: BaseException) -> None:
    """Record a failed request in its own database session (the request's may be mid-error)."""
    print(f"[trace] id={trace.trace_id} source={source} FAILED {type(exc).__name__}", flush=True)
    if not session_id:
        return
    try:
        config_id, _ = current_config()
    except Exception:
        config_id = ""
    with DbSession(db_engine) as fail_db:
        log_failure_trace(fail_db, session_id, trace, source, exc, config_id)


@app.post("/quick_names", response_model=QuickNamesResponse)
async def quick_names(data: QuickNamesRequest, db: DbSession = Depends(get_db)):
    """Fast name suggestions — no LLM, results in a few seconds.

    Honours the session's saved parameters (letter, length, siblings, avoid list…) as
    hard constraints and ranks by the learned preference model.
    """
    count = max(5, min(data.count or 10, 25))
    sex = "F" if data.gender.lower() in ("girl", "female", "f") else "M"
    has_likes = bool(data.session_id and get_liked_names(db, data.session_id))

    cands = await _quick_candidates(db, data.session_id, data.gender, count, set(data.exclude_names or []))
    return QuickNamesResponse(
        results=[
            QuickNameResult(
                name=c["name"], sex=sex, score=c["score"], score_breakdown=c["score_breakdown"],
                origin=c["origin"], similarity=round(c["affinity"] or 0.0, 3),
            )
            for c in cands
        ],
        source="liked_names" if has_likes else "popular",
    )


def _pool_entry_to_candidate(entry: NamePoolEntry) -> NameCandidate:
    bd = json.loads(entry.score_breakdown_json) if entry.score_breakdown_json else {}
    return NameCandidate(
        name=entry.name,
        meaning=entry.meaning,
        origin=entry.origin,
        uniqueness=entry.uniqueness,
        nickname=entry.nickname,
        score=entry.score,
        score_breakdown=ScoreBreakdown(**bd) if bd else None,
        why_this_name=entry.why_this_name,
    )


async def _background_refill(session_id: str, prefs: dict) -> None:
    """Run the LLM pipeline silently and save all candidates to the pool."""
    if session_id in _active_refills:
        return
    _active_refills.add(session_id)
    try:
        request_data = SmartNameRequest(**prefs)
        with DbSession(db_engine) as db:
            request_data.names_to_avoid = list(
                set(request_data.names_to_avoid or []) | set(get_rejected_names(db, session_id))
            )
            request_data.liked_names = get_liked_names(db, session_id)
            # New names only: everything already pooled (shown or not) is excluded
            request_data.names_to_avoid = list(
                set(request_data.names_to_avoid or []) | set(get_pool_names(db, session_id))
            )

        deps = NameGenDeps(
            vector_search=_vector_search,
            dataset=_name_dataset,
            progress_queue=None,   # silent — no SSE client
            session_id=session_id,
            db_session=None,       # refill opens its own sessions via get_preference_profile
        )
        output = await _run_pipeline(request_data, deps)

        with DbSession(db_engine) as db:
            n = save_pool_entries(db, session_id, output.candidates, generation_run=1)
        print(f"[refill] session={session_id[:8]} added {n} names to pool", flush=True)
    except Exception as exc:
        print(f"[refill] session={session_id[:8]} failed: {exc}", flush=True)
    finally:
        _active_refills.discard(session_id)


@app.post("/next_names", response_model=NextNamesResponse)
async def next_names(data: NextNamesRequest, response: Response, db: DbSession = Depends(get_db)):
    """Serve the next batch of names from the pre-generated pool — no LLM wait.

    Falls back to /quick_names-style results when the pool is exhausted.
    Automatically triggers a background LLM refill when pool runs low.
    """
    count = max(3, min(data.count or 5, 10))
    trace = Trace()
    response.headers["X-Trace-Id"] = trace.trace_id
    rejected_set = set(get_rejected_names(db, data.session_id))
    exclude = rejected_set | set(data.exclude_names or [])

    # Drain pool, filtering out any names that have since been rejected
    raw_entries = pop_unshown_entries(db, data.session_id, count + len(exclude))
    pool_results = [
        _pool_entry_to_candidate(e) for e in raw_entries if e.name not in exclude
    ][:count]
    remaining = count_unshown_entries(db, data.session_id)

    # Trigger background refill if pool is running low
    refill_triggered = False
    if remaining < 5:
        prefs = get_session_preferences(db, data.session_id)
        if prefs:
            asyncio.create_task(_background_refill(data.session_id, prefs))
            refill_triggered = True

    if len(pool_results) >= count:
        _log_shown(db, data.session_id, pool_results, "pool", trace)
        return NextNamesResponse(
            results=pool_results,
            source="pool",
            pool_remaining=remaining,
            refill_triggered=refill_triggered,
        )

    # Gap — supplement with constraint-checked, preference-ranked names (no LLM)
    needed = count - len(pool_results)
    already_shown = {r.name for r in pool_results} | exclude
    with trace.stage("quick_search"):
        quick = await _quick_candidates(db, data.session_id, data.gender, needed, already_shown)
    quick_candidates = [_candidate_from_scored(c) for c in quick]

    source = "pool+quick" if pool_results else "quick"
    shown_now = (pool_results + quick_candidates)[:count]
    _log_shown(db, data.session_id, shown_now, source, trace)
    return NextNamesResponse(
        results=shown_now,
        source=source,
        pool_remaining=remaining,
        refill_triggered=refill_triggered,
    )


def build_smart_prompt(data: SmartNameRequest) -> str:
    sections = [f"Baby's gender: {data.gender}"]

    parents = []
    if data.name1:
        p = data.name1 + (f" ({data.background1} background)" if data.background1 else "")
        parents.append(p)
    if data.name2:
        p = data.name2 + (f" ({data.background2} background)" if data.background2 else "")
        parents.append(p)
    if parents:
        sections.append("Parents: " + " and ".join(parents))

    if data.last_name:
        sections.append(f"Family last name: {data.last_name}")
    if data.siblings:
        sections.append(f"Siblings: {', '.join(data.siblings)}")
    if data.traditions:
        sections.append(f"Naming traditions: {data.traditions}")

    prefs = []
    if data.styles:
        prefs.append("Style: " + ", ".join(data.styles))
    if data.length:
        prefs.append(f"Length: {data.length}")
    if data.starting_letter:
        prefs.append(f"Must start with: {data.starting_letter.upper()}")
    if prefs:
        sections.append("Preferences: " + "; ".join(prefs))

    if data.names_to_avoid:
        sections.append("Avoid these names: " + ", ".join(data.names_to_avoid))

    if data.liked_names:
        sections.append(
            "Previously liked names (use each as a seed query for search_similar_names): "
            + ", ".join(data.liked_names)
        )

    context = "\n".join(f"- {s}" for s in sections)

    constraints = []
    if data.last_name:
        constraints.append(f"The full name must flow naturally with the last name '{data.last_name}' and the initials should not spell anything unfortunate.")
    if data.siblings:
        sib_list = ", ".join(data.siblings)
        constraints.append(f"The name must be clearly distinct from siblings ({sib_list}) — avoid rhyming or sharing a first letter.")
    constraints_text = "\n".join(f"- {c}" for c in constraints) if constraints else "- None"

    return f"""FAMILY CONTEXT:
{context}

HARD CONSTRAINTS:
{constraints_text}

Based on this specific family's context, suggest one perfect baby name. Avoid generic choices — the name should genuinely reflect this family's heritage, preferences, and situation."""


@app.post("/smart_generator_stream")
async def smart_name_generator_stream(data: SmartNameRequest, db: DbSession = Depends(get_db)):
    # Merge persisted rejections into names_to_avoid before building the prompt
    if data.session_id:
        # The browser may hold a session id this database has never seen (fresh/reset DB);
        # preferences and pool rows have a foreign key to it, so create it first.
        get_or_create_session(db, data.session_id)
        rejected = get_rejected_names(db, data.session_id)
        shown = get_shown_names(db, data.session_id)   # later rounds must give *new* names
        user_avoid = list(data.names_to_avoid or [])   # the user's own list — this is what we persist
        data.names_to_avoid = list(set(user_avoid + rejected + shown))
        prefs = data.model_dump(exclude={"session_id", "liked_names", "names_to_avoid"})
        prefs["names_to_avoid"] = user_avoid
        upsert_session_preferences(db, data.session_id, prefs)
        # Unshown pool entries were generated for the old parameters — drop them
        clear_unshown_entries(db, data.session_id)

    queue: asyncio.Queue = asyncio.Queue()
    trace = Trace()

    async def run_agent() -> None:
        try:
            deps = NameGenDeps(
                vector_search=_vector_search,
                dataset=_name_dataset,
                progress_queue=queue,
                session_id=data.session_id,
                db_session=db,
                trace=trace,
            )
            output = await _run_pipeline(data, deps)

            # Persist all candidates to pool before streaming result
            if data.session_id:
                with DbSession(db_engine) as pool_db:
                    save_pool_entries(
                        pool_db, data.session_id, output.candidates, generation_run=0, shown=True
                    )
                    _log_shown(pool_db, data.session_id, output.candidates, "generate", deps.trace)
                # Immediately start a background second generation to pre-fill the pool
                prefs = get_session_preferences(db, data.session_id)
                if prefs:
                    asyncio.create_task(_background_refill(data.session_id, prefs))

            await queue.put({"type": "result", "data": output.model_dump()})
        except Exception as e:
            _log_failed(data.session_id, trace, "generate", e)
            await queue.put({"type": "error", "message": str(e), "trace_id": trace.trace_id})
        finally:
            await queue.put(None)

    async def event_generator():
        task = asyncio.create_task(run_agent())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield f"data: {json.dumps(item)}\n\n"
        finally:
            task.cancel()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "X-Trace-Id": trace.trace_id},
    )


@app.post("/refine_stream")
async def refine_stream(data: RefineRequest, db: DbSession = Depends(get_db)):
    """Chat-style refinement ("more like Eleanor but shorter") over the same validated search."""
    from refine import run_refine

    get_or_create_session(db, data.session_id)
    prefs = get_session_preferences(db, data.session_id) or {}
    gender = prefs.get("gender") or data.gender
    queue: asyncio.Queue = asyncio.Queue()
    trace = Trace()

    async def run_agent() -> None:
        try:
            if not gender:
                raise ValueError("No saved parameters for this session — generate names first.")
            base = SmartNameRequest(**{**prefs, "gender": gender, "session_id": data.session_id})
            deps = NameGenDeps(
                vector_search=_vector_search,
                dataset=_name_dataset,
                progress_queue=queue,
                session_id=data.session_id,
                db_session=db,
                trace=trace,
            )
            with deps.trace.stage("refine_total"):
                result = await run_refine(
                    data.message, deps, base, data.history or [],
                    shown=get_shown_names(db, data.session_id),
                )
            if result.candidates:
                with DbSession(db_engine) as pool_db:
                    save_pool_entries(
                        pool_db, data.session_id, result.candidates, generation_run=0, shown=True
                    )
                    _log_shown(pool_db, data.session_id, result.candidates, "refine", deps.trace)
            await queue.put({"type": "result", "data": result.model_dump()})
        except Exception as e:
            _log_failed(data.session_id, trace, "refine", e)
            from openai import APIConnectionError, APITimeoutError
            cause = e.__cause__ or e
            if isinstance(cause, (APIConnectionError, APITimeoutError)):
                msg = (
                    "The language model isn't reachable at "
                    f"{os.getenv('OLLAMA_BASE_URL', 'the configured Ollama URL')}. "
                    "Check that Ollama is running and OLLAMA_BASE_URL is correct."
                )
            else:
                msg = str(e)
            await queue.put({"type": "error", "message": msg, "trace_id": trace.trace_id})
        finally:
            await queue.put(None)

    async def event_generator():
        task = asyncio.create_task(run_agent())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield f"data: {json.dumps(item)}\n\n"
        finally:
            task.cancel()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "X-Trace-Id": trace.trace_id},
    )


# ---------------------------------------------------------------------------
# Preferences / session endpoints
# ---------------------------------------------------------------------------

@app.post("/sessions")
def create_session(db: DbSession = Depends(get_db)):
    from db import UserSession
    row = UserSession()
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"session_id": row.id}


@app.delete("/sessions/{session_id}")
def delete_session(session_id: str, db: DbSession = Depends(get_db)):
    """Erase everything stored about a session: names, reactions, preferences, and the logs derived from them."""
    return {"deleted": delete_session_data(db, session_id)}


@app.get("/sessions/{session_id}/liked-names")
def list_liked_names(session_id: str, db: DbSession = Depends(get_db)):
    return {"liked_names": get_liked_names(db, session_id)}


@app.post("/sessions/{session_id}/liked-names/{name}")
def like_name(session_id: str, name: str, db: DbSession = Depends(get_db)):
    get_or_create_session(db, session_id)
    add_liked_name(db, session_id, name)
    record_event(db, session_id, "like", name)
    return {"ok": True}


@app.delete("/sessions/{session_id}/liked-names/{name}")
def unlike_name(session_id: str, name: str, db: DbSession = Depends(get_db)):
    remove_liked_name(db, session_id, name)
    record_event(db, session_id, "unlike", name)
    return {"ok": True}


@app.get("/sessions/{session_id}/rejected-names")
def list_rejected_names(session_id: str, db: DbSession = Depends(get_db)):
    return {"rejected_names": get_rejected_names(db, session_id)}


@app.post("/sessions/{session_id}/rejected-names/{name}")
def reject_name(session_id: str, name: str, reason: Optional[str] = None, db: DbSession = Depends(get_db)):
    """Reject a name. `reason` is optional; one of db.REJECT_REASONS."""
    if reason is not None and reason not in REJECT_REASONS:
        raise HTTPException(status_code=422, detail=f"reason must be one of {', '.join(REJECT_REASONS)}")
    get_or_create_session(db, session_id)
    already = name in get_rejected_names(db, session_id)
    add_rejected_name(db, session_id, name)
    # The UI rejects on click and asks "why?" afterwards, so a reason for an existing rejection
    # is recorded as its own event rather than as a second rejection.
    record_event(db, session_id, "reject_reason" if already and reason else "reject", name, reason=reason)
    return {"ok": True}


@app.delete("/sessions/{session_id}/rejected-names/{name}")
def unreject_name(session_id: str, name: str, db: DbSession = Depends(get_db)):
    remove_rejected_name(db, session_id, name)
    record_event(db, session_id, "unreject", name)
    return {"ok": True}


@app.post("/sessions/{session_id}/rating")
def rate_session(session_id: str, score: int, db: DbSession = Depends(get_db)):
    """Overall 'how good were these suggestions?' rating, 1 (poor) to 5 (great)."""
    if not 1 <= score <= 5:
        raise HTTPException(status_code=422, detail="score must be between 1 and 5")
    get_or_create_session(db, session_id)
    record_event(db, session_id, "rate", value=score)
    return {"ok": True}


@app.get("/sessions/{session_id}/shown-names")
def list_shown_names(session_id: str, db: DbSession = Depends(get_db)):
    """Every name already displayed to this session (newest first), for the 'Seen' view."""
    return {"shown": [_pool_entry_to_candidate(e).model_dump() for e in get_shown_entries(db, session_id)]}


@app.get("/sessions/{session_id}/taste")
def taste_summary(session_id: str, db: DbSession = Depends(get_db)):
    """Plain-English summary of what the liked names have in common."""
    from constraints import count_syllables
    from model_source.origin_classifier import predict_origin
    from preferences import summarize_taste

    liked = get_liked_names(db, session_id)

    assert _name_dataset is not None

    def peak_year(name: str):
        trends = [_name_dataset.get_trend(name, sx) for sx in ("F", "M")]
        best = max(trends, key=lambda t: t.get("total_count", 0))
        return best.get("peak_year")

    summary = summarize_taste(
        liked, count_syllables, lambda n: predict_origin(n)["origin"], peak_year
    ) if liked else None
    return {
        "summary": summary,
        "liked_count": len(liked),
        "rejected_count": len(get_rejected_names(db, session_id)),
    }


@app.get("/sessions/{session_id}/preferences")
def get_preferences(session_id: str, db: DbSession = Depends(get_db)):
    return {"preferences": get_session_preferences(db, session_id)}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)