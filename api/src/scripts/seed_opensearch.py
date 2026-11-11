"""
One-shot script to seed OpenSearch with the jbrazzy/baby_names dataset.

Usage:
    python src/scripts/seed_opensearch.py [--opensearch-url URL] [--index INDEX] [--verify]

Run via docker-compose:
    docker-compose --profile seed run --rm seed-opensearch

Re-running is idempotent — existing documents are overwritten by _id.
"""

from typing import TYPE_CHECKING
import argparse
import sys
import time

if TYPE_CHECKING:
    import pandas as pd


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Seed OpenSearch with baby name embeddings")
    p.add_argument("--opensearch-url", default="http://localhost:9200")
    p.add_argument("--index", default="baby_names")
    p.add_argument("--batch-size", type=int, default=256)
    p.add_argument("--min-count", type=int, default=1000,
                   help="Skip names used fewer than this many times (1970-2021). 1000 matches the app's "
                        "real-name floor, so skipped names could never be shown; 0 indexes everything.")
    p.add_argument("--verify", action="store_true", help="Run a test query after seeding")
    return p.parse_args()


INDEX_MAPPING = {
    "settings": {
        "index": {
            "knn": True,
            "number_of_shards": 1,
            "number_of_replicas": 0,
        }
    },
    "mappings": {
        "properties": {
            "name":  {"type": "keyword"},
            "sex":   {"type": "keyword"},
            "count": {"type": "integer"},
            "embedding": {
                "type": "knn_vector",
                "dimension": 384,
                "method": {
                    "name": "hnsw",
                    "space_type": "cosinesimil",
                    "engine": "nmslib",
                    "parameters": {"ef_construction": 128, "m": 16},
                },
            },
        }
    },
}


def wait_for_opensearch(client, retries: int = 20, delay: float = 3.0) -> None:
    print(f"Waiting for OpenSearch at {client.transport.hosts}...")
    for attempt in range(retries):
        try:
            health = client.cluster.health(wait_for_status="yellow")
            print(f"OpenSearch ready — status: {health['status']}")
            return
        except Exception as exc:
            print(f"  attempt {attempt + 1}/{retries}: {exc}")
            time.sleep(delay)
    print("ERROR: OpenSearch did not become ready in time.", file=sys.stderr)
    sys.exit(1)


def create_index_if_missing(client, index: str) -> None:
    if client.indices.exists(index=index):
        print(f"Index '{index}' already exists — skipping creation.")
        return
    client.indices.create(index=index, body=INDEX_MAPPING)
    print(f"Index '{index}' created.")


def load_and_deduplicate(min_count: int = 0) -> "pd.DataFrame":
    print("Loading jbrazzy/baby_names from HuggingFace...")
    from datasets import load_dataset

    data = load_dataset("jbrazzy/baby_names", split="train").to_pandas()
    print(f"  Raw rows: {len(data):,}")

    deduped = (
        data.groupby(["Names", "Sex"], as_index=False)
        .agg(count=("Count", "sum"))
        .rename(columns={"Names": "name", "Sex": "sex"})
    )
    print(f"  Unique name-sex pairs: {len(deduped):,}")
    if min_count:
        deduped = deduped[deduped["count"] >= min_count].reset_index(drop=True)
        print(f"  Kept {len(deduped):,} with at least {min_count:,} uses")
    return deduped


def seed(client, index: str, df: "pd.DataFrame", batch_size: int) -> int:
    from sentence_transformers import SentenceTransformer

    print("Loading sentence-transformers model (all-MiniLM-L6-v2)...")
    model = SentenceTransformer("all-MiniLM-L6-v2")

    total = len(df)
    indexed = 0

    for start in range(0, total, batch_size):
        batch = df.iloc[start : start + batch_size]
        names = batch["name"].tolist()

        embeddings = model.encode(names, show_progress_bar=False, convert_to_numpy=True)

        actions: list[dict] = []
        for row, emb in zip(batch.itertuples(index=False), embeddings):
            doc_id = f"{row.name}_{row.sex}"
            actions.append({"index": {"_index": index, "_id": doc_id}})
            actions.append({
                "name": row.name,
                "sex": row.sex,
                "count": int(row.count),
                "embedding": emb.tolist(),
            })

        resp = client.bulk(body=actions, refresh=False)
        if resp.get("errors"):
            failed = [i for i in resp["items"] if "error" in i.get("index", {})]
            print(f"  WARNING: {len(failed)} bulk errors in batch starting at {start}")

        indexed += len(batch)
        pct = indexed / total * 100
        print(f"  {indexed:,}/{total:,} ({pct:.1f}%)", end="\r", flush=True)

    print(f"\nDone. {indexed:,} documents indexed.")
    return indexed


def verify(client, index: str) -> None:
    from sentence_transformers import SentenceTransformer

    print("\nRunning verification query for 'Emma' (female)...")
    model = SentenceTransformer("all-MiniLM-L6-v2")
    vector = model.encode("Emma").tolist()

    resp = client.search(
        index=index,
        body={
            "size": 5,
            "query": {"knn": {"embedding": {"vector": vector, "k": 5}}},
            "post_filter": {"term": {"sex": "F"}},
            "_source": ["name", "sex", "count"],
        },
    )

    hits = resp["hits"]["hits"]
    if not hits:
        print("  WARNING: No results returned. Check that the index was seeded correctly.")
        return

    print("  Top 5 results:")
    for hit in hits:
        src = hit["_source"]
        print(f"    {src['name']} ({src['sex']})  score={hit['_score']:.4f}  count={src['count']:,}")


def main() -> None:
    args = parse_args()

    from opensearchpy import OpenSearch

    client = OpenSearch(
        hosts=[args.opensearch_url],
        http_compress=True,
        use_ssl=False,
        verify_certs=False,
    )

    wait_for_opensearch(client)
    create_index_if_missing(client, args.index)

    df = load_and_deduplicate(args.min_count)
    seed(client, args.index, df, args.batch_size)

    # Refresh index so documents are immediately searchable
    client.indices.refresh(index=args.index)

    if args.verify:
        verify(client, args.index)

    print("Seeding complete.")


if __name__ == "__main__":
    main()
