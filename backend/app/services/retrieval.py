from typing import List

from qdrant_client.models import Filter, FieldCondition, MatchValue

from .ingestion import get_model, get_qdrant
from ..core.config import settings

# Files that give high-level repo context — always try to surface one
README_PATTERNS = ("readme", "contributing", "architecture", "overview", "design", "docs/")
SCORE_THRESHOLD = 0.30


def _is_doc_file(path: str) -> bool:
    lower = path.lower()
    return any(p in lower for p in README_PATTERNS)


def retrieve_chunks(query: str, repo_id: int, k: int = 8) -> List[dict]:
    model = get_model()
    client = get_qdrant()

    repo_filter = Filter(
        must=[FieldCondition(key="repo_id", match=MatchValue(value=repo_id))]
    )
    query_vector = model.encode(
        [query], convert_to_numpy=True, normalize_embeddings=True
    )[0].tolist()

    # Primary semantic search — fetch extra candidates to filter from
    raw = client.search(
        collection_name=settings.qdrant_collection,
        query_vector=query_vector,
        query_filter=repo_filter,
        limit=k + 6,
        with_payload=True,
    )

    # Drop low-quality chunks, but always keep at least 3 results so broad
    # questions ("what is this repo about?") still get context.
    results = [r for r in raw if r.score >= SCORE_THRESHOLD]
    if not results and raw:
        results = list(raw[:3])

    # Always pull in the best README/docs chunk if not already present
    top_paths = {r.payload["file_path"] for r in results}
    has_doc = any(_is_doc_file(p) for p in top_paths)

    if not has_doc:
        doc_hits = client.search(
            collection_name=settings.qdrant_collection,
            query_vector=query_vector,
            query_filter=repo_filter,
            limit=3,
            with_payload=True,
        )
        for hit in doc_hits:
            if _is_doc_file(hit.payload["file_path"]) and hit.payload["file_path"] not in top_paths:
                results.append(hit)
                break

    # Sort by score descending, cap at k
    results.sort(key=lambda r: r.score, reverse=True)
    results = results[:k]

    return [
        {
            "content": r.payload["content"],
            "file_path": r.payload["file_path"],
            "language": r.payload.get("language", "text"),
            "start_line": r.payload.get("start_line", 0),
            "end_line": r.payload.get("end_line", 0),
            "score": round(r.score, 4),
            "is_doc": _is_doc_file(r.payload["file_path"]),
        }
        for r in results
    ]
