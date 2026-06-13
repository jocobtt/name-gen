"""End-to-end smoke test for the baby name generator API.

Tests the full live stack (no mocks) including the LLM pipeline.

Usage:
    uv run python tests/e2e_smoke.py [--api-url http://localhost:8001]

Prerequisites:
- API running on host: uvicorn app:app --port 8001
- PostgreSQL accessible via DATABASE_URL
- OpenSearch seeded with name vectors
- Ollama running with the configured LLM_MODEL pulled
"""

import argparse
import json
import sys
import time

import httpx


def parse_sse(text: str) -> list[dict]:
    events = []
    for line in text.splitlines():
        if line.startswith("data: "):
            try:
                events.append(json.loads(line[6:]))
            except json.JSONDecodeError:
                pass
    return events


def check(label: str, ok: bool, detail: str = "") -> None:
    mark = "PASS" if ok else "FAIL"
    msg = f"[{mark}] {label}"
    if detail:
        msg += f"  ({detail})"
    print(msg)
    if not ok:
        sys.exit(1)


def run_smoke(api_url: str) -> None:
    base = api_url.rstrip("/")
    # gemma4 needs ~270s for a full run; use 600s to be safe
    client = httpx.Client(timeout=600)

    print(f"\n=== E2E Smoke Test  →  {base} ===\n")

    # 1. Health check
    t0 = time.time()
    r = client.get(f"{base}/health")
    check("GET /health → 200", r.status_code == 200, f"{time.time()-t0:.1f}s")
    check("health body", r.json() == {"status": "ok"}, str(r.json()))

    # 2. Create session
    t0 = time.time()
    r = client.post(f"{base}/sessions")
    check("POST /sessions → 200", r.status_code == 200, f"{time.time()-t0:.1f}s")
    session_id = r.json()["session_id"]
    check("session_id present", bool(session_id), session_id)

    # 3. First generation (no liked names yet)
    print(f"\n  Streaming /smart_generator_stream (session {session_id[:8]}…)")
    t0 = time.time()
    request_body = {
        "gender": "girl",
        "name1": "Sarah",
        "background1": "Irish",
        "session_id": session_id,
    }
    with client.stream("POST", f"{base}/smart_generator_stream", json=request_body) as resp:
        check("POST /smart_generator_stream → 200", resp.status_code == 200)
        raw = resp.read().decode()

    elapsed = time.time() - t0
    events = parse_sse(raw)
    progress = [e for e in events if e.get("type") == "progress"]
    result_events = [e for e in events if e.get("type") == "result"]
    error_events = [e for e in events if e.get("type") == "error"]

    check("No error events", not error_events, str(error_events[0]) if error_events else "")
    check("At least 1 progress event", len(progress) >= 1, f"{len(progress)} progress events")

    for p in progress:
        print(f"    → {p.get('message', '')}  {p.get('detail', '')}")

    check("Result event received", bool(result_events), f"({elapsed:.1f}s total)")
    candidates = result_events[0]["data"]["candidates"]
    check("≥3 candidates returned", len(candidates) >= 3, str([c["name"] for c in candidates]))

    print(f"\n  Candidates:")
    for c in candidates:
        sb = c.get("score_breakdown") or {}
        print(f"    {c['name']:12s}  score={c['score']:.2f}  origin={c['origin']}")
        print(f"                affinity={sb.get('affinity', 0):.2f}  trend={sb.get('trend', 0):.2f}")

    first_name = candidates[0]["name"]

    # 4. Like the top candidate
    t0 = time.time()
    r = client.post(f"{base}/sessions/{session_id}/liked-names/{first_name}")
    check(f"POST like '{first_name}' → 200", r.status_code == 200, f"{time.time()-t0:.1f}s")

    # 5. Verify liked name persists
    r = client.get(f"{base}/sessions/{session_id}/liked-names")
    check("Liked name persisted", first_name in r.json()["liked_names"])

    # 6. Second generation — preference feedback loop should activate
    print(f"\n  Second generation with liked name '{first_name}'…")
    t0 = time.time()
    request_body["liked_names"] = [first_name]
    with client.stream("POST", f"{base}/smart_generator_stream", json=request_body) as resp:
        check("Second stream → 200", resp.status_code == 200)
        raw2 = resp.read().decode()

    elapsed2 = time.time() - t0
    events2 = parse_sse(raw2)
    result2 = [e for e in events2 if e.get("type") == "result"]
    error2 = [e for e in events2 if e.get("type") == "error"]

    check("No error on second run", not error2, str(error2[0]) if error2 else "")
    check("≥3 candidates on second run", bool(result2) and len(result2[0]["data"]["candidates"]) >= 3,
          f"({elapsed2:.1f}s)")

    candidates2 = result2[0]["data"]["candidates"]
    print(f"\n  Second-run candidates:")
    for c in candidates2:
        sb = c.get("score_breakdown") or {}
        affinity = sb.get("affinity", 0)
        print(f"    {c['name']:12s}  score={c['score']:.2f}  affinity={affinity:.2f}")

    any_affinity = any(
        (c.get("score_breakdown") or {}).get("affinity", 0) > 0
        for c in candidates2
    )
    check("Affinity score non-zero (feedback loop active)", any_affinity,
          "affinity=0 for all candidates — preference profile may not have loaded")

    # 7. Similar names
    t0 = time.time()
    r = client.post(f"{base}/similar_names", json={"query_name": first_name, "sex": "F", "top_k": 5})
    check("POST /similar_names → 200", r.status_code == 200, f"{time.time()-t0:.1f}s")
    sim = r.json()["results"]
    check("Similar names returned", len(sim) > 0, f"{len(sim)} results")
    print(f"\n  Similar to '{first_name}': {[s['name'] for s in sim[:5]]}")

    # 8. Next names — serve LLM-quality candidates from pool instantly
    print(f"\n  Next names from pool…")
    t0 = time.time()
    r = client.post(f"{base}/next_names", json={
        "session_id": session_id,
        "gender": "girl",
        "count": 5,
    })
    elapsed_n = time.time() - t0
    check("POST /next_names → 200", r.status_code == 200, f"{elapsed_n:.1f}s")
    next_resp = r.json()
    next_results = next_resp["results"]
    check("Next names fast (<1s)", elapsed_n < 1.0, f"{elapsed_n:.2f}s")
    check("Next names source is pool or quick", next_resp["source"] in ("pool", "pool+quick", "quick"))
    if next_resp["source"] == "pool":
        check("Pool results have meaning", all(c.get("meaning", "–") not in ("", "–") for c in next_results),
              "some entries missing meaning")
    print(f"  /next_names ({elapsed_n:.2f}s, source={next_resp['source']}, remaining={next_resp['pool_remaining']})")

    # 10. Quick names — fast follow-up suggestions (no LLM)
    print(f"\n  Quick names (liked={first_name}, no LLM)…")
    t0 = time.time()
    r = client.post(f"{base}/quick_names", json={
        "session_id": session_id,
        "gender": "girl",
        "count": 8,
        "exclude_names": [c["name"] for c in candidates],
    })
    elapsed_q = time.time() - t0
    check("POST /quick_names → 200", r.status_code == 200, f"{elapsed_q:.1f}s")
    quick = r.json()["results"]
    check("Quick names returned ≥5", len(quick) >= 5, f"{len(quick)} results")
    check("Quick names fast (<5s)", elapsed_q < 5.0, f"{elapsed_q:.1f}s")
    check("Quick names source = liked_names", r.json()["source"] == "liked_names")
    print(f"  Quick suggestions ({elapsed_q:.1f}s): {[q['name'] for q in quick[:5]]}")

    print("\n=== ALL CHECKS PASSED ===\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", default="http://localhost:8001")
    args = parser.parse_args()
    run_smoke(args.api_url)
