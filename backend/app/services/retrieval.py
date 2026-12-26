import logging
from collections import Counter
from typing import List

from qdrant_client.models import FieldCondition, Filter, MatchAny, MatchValue

from .ingestion import VECTOR_SIZE, embed, get_qdrant
from ..core.config import settings

# Files that give high-level repo context — always try to surface one
README_PATTERNS = ("readme", "contributing", "architecture", "overview", "design", "docs/")
SCORE_THRESHOLD = 0.30
# Below this, the question is probably broad ("what is this repo about?"), and no
# single chunk matches it well: the README introduction is the best context
BROAD_QUESTION_SCORE = 0.50
README_NAMES = [
    "README.md", "readme.md", "Readme.md", "README.rst", "README.txt", "README", "README.markdown",
]

# Keeps the prompt within Groq's free-tier tokens-per-minute limit
MAX_FILE_LIST_CHARS = 3000
MAX_FILES_LISTED = 5000

logger = logging.getLogger(__name__)


def ping_qdrant() -> None:
    """Search with a constant vector, so the embedding model isn't loaded."""
    get_qdrant().search(
        collection_name=settings.qdrant_collection,
        query_vector=[1.0] * VECTOR_SIZE,
        limit=1,
    )


def _format_file_list(paths: List[str]) -> str:
    """List every path or, if that's too long, folders with file counts."""
    text = "\n".join(sorted(paths))
    # Try the deepest folder level first, then shallower ones until it fits
    for depth in (3, 2, 1):
        if len(text) <= MAX_FILE_LIST_CHARS:
            return text
        groups = Counter()
        for path in paths:
            *folders, name = path.split("/")
            groups["/".join(folders[:depth]) + "/" if folders else name] += 1
        text = "\n".join(
            f"{g} ({n} files)" if g.endswith("/") else g for g, n in sorted(groups.items())
        )
    if len(text) <= MAX_FILE_LIST_CHARS:
        return text
    return text[:MAX_FILE_LIST_CHARS].rsplit("\n", 1)[0] + "\n... (list shortened)"


def list_files(repo_id: int) -> str:
    """The repo's indexed files as text, or "" if they can't be listed."""
    try:
        hits = get_qdrant().facet(
            collection_name=settings.qdrant_collection,
            key="file_path",
            facet_filter=Filter(
                must=[FieldCondition(key="repo_id", match=MatchValue(value=repo_id))]
            ),
            limit=MAX_FILES_LISTED,
        ).hits
    except Exception:  # answers still work without it
        logger.exception("Listing files failed")
        return ""
    return _format_file_list([h.value for h in hits])


def _is_doc_file(path: str) -> bool:
    lower = path.lower()
    return any(p in lower for p in README_PATTERNS)


def _readme_intro(client, repo_id: int, query_vector: List[float]) -> list:
    try:
        hits = client.search(
            collection_name=settings.qdrant_collection,
            query_vector=query_vector,
            query_filter=Filter(must=[
                FieldCondition(key="repo_id", match=MatchValue(value=repo_id)),
                FieldCondition(key="file_path", match=MatchAny(any=README_NAMES)),
            ]),
            limit=100,
            with_payload=True,
        )
    except Exception:  # e.g. the file_path index doesn't exist yet
        logger.exception("README lookup failed")
        return []
    return sorted(hits, key=lambda h: h.payload["start_line"])[:2]


def retrieve_chunks(query: str, repo_id: int, k: int = 8) -> List[dict]:
    client = get_qdrant()

    repo_filter = Filter(
        must=[FieldCondition(key="repo_id", match=MatchValue(value=repo_id))]
    )
    query_vector = embed([query])[0].tolist()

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

    results.sort(key=lambda r: r.score, reverse=True)
    if not results or results[0].score < BROAD_QUESTION_SCORE:
        intro = _readme_intro(client, repo_id, query_vector)
        intro_ids = {h.id for h in intro}
        results = intro + [r for r in results if r.id not in intro_ids]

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
