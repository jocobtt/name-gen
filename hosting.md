 ---
  ToDo tasks worth doing (prioritized by actual leverage)
  
  Given where the project is now (pydantic-ai agent built, Next.js frontend, OpenSearch for vectors, Postgres for session state), here's what has real payoff vs. noise:

  Do these:

  ┌────────────────────────────────────────────────────────────────────┬─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
  │                                Task                                │                                                                           Why                                                                           │
  ├────────────────────────────────────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
  │ Richer intake form (siblings, last name, cultural bg, style prefs) │ Zero backend changes needed — just expand the request schema. Biggest immediate quality improvement per hour of effort.                                 │
  ├────────────────────────────────────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
  │ Wire vector search as a live tool                                  │ OpenSearch is seeded and running — the VectorSearchService just needs to be exposed as a pydantic-ai tool so the agent can call it. ~80% already built. │
  ├────────────────────────────────────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
  │ Add API rate limiting per IP                                       │ Before you share this publicly it needs at minimum slowapi or a simple middleware. One file change.                                                     │
  ├────────────────────────────────────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
  │ Fix CORS (allow_origins=["*"])                                     │ Security hygiene, easy fix once you have a stable domain.                                                                                               │
  ├────────────────────────────────────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
  │ Add health check endpoint                                          │ app.py has one wired in docker-compose but it may be broken — your smoke test flagged /health missing.                                                  │
  ├────────────────────────────────────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
  │ Streaming UI hookup                                                │ The FastAPI side already uses StreamingResponse — the frontend just needs to consume SSE properly. High perceived quality improvement.                  │
  ├────────────────────────────────────────────────────────────────────┼─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┤
  │ Pytest suite in api/tests/                                         │ The directory exists. Even a handful of happy-path tests would catch regressions.                                                                       │
  └────────────────────────────────────────────────────────────────────┴─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘

  Skip for now:
  - LangGraph/CrewAI/multi-agent refactor — you already have pydantic-ai doing ReAct, this is a lateral move
  - MLflow, model versioning, vllm, GPU Dockerfile — overkill for a hobby project
  - OAuth/user profiles, GDPR, WAF — premature

  ---
  Deploying everything free (Vercel hobby tier)
  
  The honest constraint: Vercel hobby serverless functions time out at 10 seconds. Your pydantic-ai agent (multi-tool ReAct loop + LLM call) easily runs 15–30s. That's a wall you can't engineer around without Pro ($20/mo).

  But you don't need Vercel for the backend. Here's a fully free stack:

  Frontend  → Vercel Hobby (already there, stays free)
  Backend   → Railway (free $5/month credit — a small FastAPI container uses ~$1–2/month)
  Postgres  → Neon (free tier: 512MB, branching, serverless)
  Vectors   → Pinecone free tier (1 index, 100K vectors — already in your codebase as the "prod" backend)

  What changes:
  1. VECTOR_BACKEND=pinecone instead of opensearch (the toggle already exists in vector_search.py)
  2. DATABASE_URL points to Neon instead of local Postgres — one env var
  3. Deploy the API container to Railway (push to GitHub → Railway auto-deploys)
  4. Remove OpenSearch from docker-compose for prod (keep for local dev)
  5. Done — no GCP, no container registry costs, no Cloud Run 
  
  Railway specifics: You get $5/month free credit without a credit card. A FastAPI container at low traffic uses maybe $1–2/month. It stays always-on (unlike Render which sleeps), and you can point your Vercel frontend at the Railway API URL via an env var.

  If you truly want everything on Vercel: You'd need to convert the FastAPI app to Vercel Python serverless functions (api/index.py pattern) and accept that the pydantic-ai agent calls need to complete in 10s or you stream aggressively. This is doable but it's a real
  refactor, not a configuration change.

  My recommendation: Railway + Neon + Pinecone eliminates all GCP costs for ~$0–2/month and requires minimal code changes. The richer intake form is the highest-value feature task to do next.
