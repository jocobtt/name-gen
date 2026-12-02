from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Optional, Protocol, runtime_checkable


@dataclass
class SimilarName:
    name: str
    sex: str       # "M" or "F"
    score: float   # cosine similarity 0-1
    count: int     # aggregate historical popularity


@runtime_checkable
class VectorSearchService(Protocol):
    def search(self, query: str, sex: Optional[str], top_k: int) -> list[SimilarName]:
        ...

    def get_embedding(self, text: str) -> list[float]:
        ...


# ---------------------------------------------------------------------------
# OpenSearch backend  (local dev, free — sentence-transformers + HNSW/faiss)
# ---------------------------------------------------------------------------

class OpenSearchSearchService:
    def __init__(self) -> None:
        self._url = os.environ.get("OPENSEARCH_URL", "http://opensearch:9200")
        self._index = os.environ.get("OPENSEARCH_INDEX", "baby_names")
        self._model: Any = None   # lazy-loaded on first search
        self._client: Any = None  # lazy-loaded on first search

    def _ensure_ready(self) -> None:
        if self._client is not None:
            return
        from opensearchpy import OpenSearch
        from sentence_transformers import SentenceTransformer

        self._client = OpenSearch(
            hosts=[self._url],
            http_compress=True,
            use_ssl=False,
            verify_certs=False,
        )
        self._model = SentenceTransformer("all-MiniLM-L6-v2")

    def get_embedding(self, text: str) -> list[float]:
        self._ensure_ready()
        return list(self._model.encode(text).tolist())

    def search(self, query: str, sex: Optional[str], top_k: int) -> list[SimilarName]:
        self._ensure_ready()
        vector = self._model.encode(query).tolist()

        # NMSLIB engine doesn't support inline knn filters — fetch extra and post-filter.
        fetch_k = top_k * 4 if sex else top_k
        body: dict = {
            "size": fetch_k,
            "query": {"knn": {"embedding": {"vector": vector, "k": fetch_k}}},
            "_source": ["name", "sex", "count"],
        }

        resp = self._client.search(index=self._index, body=body)
        results = []
        for hit in resp["hits"]["hits"]:
            src = hit["_source"]
            if sex and src.get("sex") != sex:
                continue
            results.append(SimilarName(
                name=src["name"],
                sex=src["sex"],
                score=float(hit["_score"]),
                count=int(src.get("count", 0)),
            ))
            if len(results) >= top_k:
                break
        return results


# ---------------------------------------------------------------------------
# Pinecone backend  (production — OpenAI text-embedding-3-small, 1536-dim)
# ---------------------------------------------------------------------------

class PineconeSearchService:
    def __init__(self) -> None:
        self._api_key = os.environ.get("PINECONE_API_KEY", "")
        self._index_name = os.environ.get("PINECONE_INDEX", "bb-name")
        self._namespace = os.environ.get("PINECONE_NAMESPACE", "baby_names")
        self._index: Any = None   # lazy-loaded
        self._openai: Any = None  # lazy-loaded

    def _ensure_ready(self) -> None:
        if self._index is not None:
            return
        from openai import OpenAI
        from pinecone import Pinecone

        self._openai = OpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))
        pc = Pinecone(api_key=self._api_key)
        self._index = pc.Index(self._index_name)

    def _embed(self, text: str) -> list[float]:
        resp = self._openai.embeddings.create(
            input=text,
            model="text-embedding-3-small",
        )
        return list(resp.data[0].embedding)

    def get_embedding(self, text: str) -> list[float]:
        self._ensure_ready()
        return self._embed(text)

    def search(self, query: str, sex: Optional[str], top_k: int) -> list[SimilarName]:
        self._ensure_ready()
        vector = self._embed(query)

        filter_expr = {"sex": {"$eq": sex}} if sex else None
        resp = self._index.query(
            vector=vector,
            filter=filter_expr,
            top_k=top_k,
            include_metadata=True,
            namespace=self._namespace,
        )

        results = []
        for match in resp.get("matches", []):
            meta = match.get("metadata", {})
            results.append(SimilarName(
                name=meta.get("name", match["id"]),
                sex=meta.get("sex", ""),
                score=float(match["score"]),
                count=int(meta.get("count", 0)),
            ))
        return results


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def get_vector_search_service() -> VectorSearchService:
    backend = os.environ.get("VECTOR_BACKEND", "opensearch").lower()
    if backend == "pinecone":
        return PineconeSearchService()
    return OpenSearchSearchService()
