import pytest


async def test_similar_names_returns_results(client):
    r = await client.post("/similar_names", json={"query_name": "Emma"})
    assert r.status_code == 200
    data = r.json()
    assert "results" in data
    assert data["query_name"] == "Emma"
    assert len(data["results"]) > 0
    first = data["results"][0]
    assert {"name", "sex", "score", "count"} <= first.keys()


async def test_similar_names_respects_sex_filter(client):
    r = await client.post("/similar_names", json={"query_name": "Emma", "sex": "F", "top_k": 3})
    assert r.status_code == 200
    results = r.json()["results"]
    assert len(results) <= 3
    assert all(res["sex"] == "F" for res in results)
