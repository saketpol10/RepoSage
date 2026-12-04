import re
import uuid
import base64
import logging
import time
from pathlib import Path
from typing import List, Tuple, Optional

import requests
from langchain_text_splitters import RecursiveCharacterTextSplitter, Language
import os

import numpy as np
from fastembed import TextEmbedding
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue

from ..core.config import settings

logger = logging.getLogger(__name__)

_model: Optional[TextEmbedding] = None

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
VECTOR_SIZE = 384  # all-MiniLM-L6-v2

# Cache the downloaded model under /tmp on Vercel too
MODEL_CACHE_DIR = os.getenv("FASTEMBED_CACHE_PATH") or (
    "/tmp/fastembed" if os.getenv("VERCEL") else None
)


def get_model() -> TextEmbedding:
    global _model
    if _model is None:
        logger.info("Loading embedding model...")
        _model = TextEmbedding(EMBEDDING_MODEL, cache_dir=MODEL_CACHE_DIR)
    return _model


def embed(texts: List[str]) -> np.ndarray:
    """Embed texts as unit-length vectors (cosine similarity == dot product)."""
    vectors = np.array(list(get_model().embed(texts)), dtype=np.float32)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.clip(norms, 1e-12, None)


def get_qdrant() -> QdrantClient:
    if settings.qdrant_api_key:
        return QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)
    return QdrantClient(url=settings.qdrant_url)


def ensure_collection(client: QdrantClient):
    from qdrant_client.models import PayloadSchemaType

    existing = {c.name for c in client.get_collections().collections}
    if settings.qdrant_collection not in existing:
        client.create_collection(
            collection_name=settings.qdrant_collection,
            vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
        )

    # Create integer index on repo_id so filter-based deletes and searches work
    client.create_payload_index(
        collection_name=settings.qdrant_collection,
        field_name="repo_id",
        field_schema=PayloadSchemaType.INTEGER,
    )


# Directories to skip during repo traversal
SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", "dist", "build", ".next",
    "venv", ".venv", "env", "vendor", "target", ".gradle",
    "coverage", ".nyc_output", "out", ".turbo",
    "tests", "test", "__tests__", "spec", "specs", "e2e",
}

# File extensions to skip
SKIP_EXTENSIONS = {
    ".lock", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico",
    ".woff", ".woff2", ".ttf", ".eot", ".pyc", ".pyo", ".class",
    ".jar", ".war", ".zip", ".tar", ".gz", ".pdf", ".exe",
    ".dll", ".so", ".dylib", ".bin", ".dat", ".map",
}

# LangChain language splitter map
LANG_SPLITTER_MAP = {
    ".py": Language.PYTHON,
    ".js": Language.JS,
    ".jsx": Language.JS,
    ".ts": Language.JS,
    ".tsx": Language.JS,
    ".go": Language.GO,
    ".java": Language.JAVA,
    ".cpp": Language.CPP,
    ".c": Language.C,
    ".rs": Language.RUST,
    ".rb": Language.RUBY,
    ".md": Language.MARKDOWN,
}

EXT_TO_LANG_NAME = {
    ".py": "python", ".js": "javascript", ".jsx": "jsx",
    ".ts": "typescript", ".tsx": "tsx", ".go": "go",
    ".java": "java", ".cpp": "cpp", ".c": "c", ".rs": "rust",
    ".rb": "ruby", ".md": "markdown", ".sh": "bash", ".bash": "bash",
    ".yaml": "yaml", ".yml": "yaml", ".json": "json", ".toml": "toml",
    ".sql": "sql", ".html": "html", ".css": "css", ".scss": "scss",
    ".php": "php", ".swift": "swift", ".kt": "kotlin", ".scala": "scala",
}


def chunk_file(content: str, ext: str, file_path: str) -> List[dict]:
    lang = LANG_SPLITTER_MAP.get(ext)
    if lang:
        splitter = RecursiveCharacterTextSplitter.from_language(
            language=lang, chunk_size=1500, chunk_overlap=200
        )
    else:
        splitter = RecursiveCharacterTextSplitter(chunk_size=1500, chunk_overlap=200)

    raw_chunks = splitter.split_text(content)
    lang_name = EXT_TO_LANG_NAME.get(ext, "text")

    result = []
    search_from = 0
    for chunk in raw_chunks:
        pos = content.find(chunk, search_from)
        start_line = content[:pos].count("\n") + 1 if pos >= 0 else 1
        end_line = start_line + chunk.count("\n")
        result.append({
            "content": chunk,
            "language": lang_name,
            "file_path": file_path,
            "start_line": start_line,
            "end_line": end_line,
        })
        if pos >= 0:
            search_from = pos + len(chunk)
    return result


def _github_headers(token: str = "") -> dict:
    h = {"Accept": "application/vnd.github.v3+json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def fetch_github_files(github_url: str, token: str = "") -> List[Tuple[str, str]]:
    match = re.match(r"https?://github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$", github_url.strip())
    if not match:
        raise ValueError(f"Invalid GitHub URL: {github_url}")

    owner, repo = match.group(1), match.group(2)
    headers = _github_headers(token)

    repo_meta = requests.get(
        f"https://api.github.com/repos/{owner}/{repo}", headers=headers, timeout=10
    )
    repo_meta.raise_for_status()
    default_branch = repo_meta.json().get("default_branch", "main")

    tree_resp = requests.get(
        f"https://api.github.com/repos/{owner}/{repo}/git/trees/{default_branch}?recursive=1",
        headers=headers, timeout=15,
    )
    tree_resp.raise_for_status()

    files: List[Tuple[str, str]] = []
    for item in tree_resp.json().get("tree", []):
        if item["type"] != "blob":
            continue

        path = item["path"]
        ext = Path(path).suffix.lower()
        parts = Path(path).parts

        if any(p in SKIP_DIRS for p in parts):
            continue
        if ext in SKIP_EXTENSIONS:
            continue
        if item.get("size", 0) > 150_000:
            continue

        try:
            for attempt in range(3):
                content_resp = requests.get(
                    f"https://api.github.com/repos/{owner}/{repo}/contents/{path}?ref={default_branch}",
                    headers=headers, timeout=10,
                )
                if content_resp.status_code == 429 or content_resp.status_code == 403:
                    retry_after = int(content_resp.headers.get("Retry-After", 10))
                    logger.warning("Rate limited, waiting %ds...", retry_after)
                    time.sleep(retry_after)
                    continue
                content_resp.raise_for_status()
                break
            data = content_resp.json()
            if data.get("encoding") == "base64":
                raw = base64.b64decode(data["content"]).decode("utf-8", errors="ignore")
                files.append((path, raw))
        except Exception as e:
            logger.warning("Skipping %s: %s", path, e)

    return files


def ingest_repo(repo_id: int, github_url: str, db) -> Tuple[int, int]:
    from ..models.models import Repository

    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if repo:
        repo.status = "indexing"
        db.commit()

    try:
        # Inside the try so a Qdrant failure marks the repo "failed", not stuck "pending"
        client = get_qdrant()
        ensure_collection(client)

        files = fetch_github_files(github_url, token=settings.github_token)

        all_chunks: List[dict] = []
        for file_path, content in files:
            ext = Path(file_path).suffix.lower()
            all_chunks.extend(chunk_file(content, ext, file_path))

        batch_size = 64
        for i in range(0, len(all_chunks), batch_size):
            batch = all_chunks[i : i + batch_size]
            embeddings = embed([c["content"] for c in batch])
            points = [
                PointStruct(
                    id=str(uuid.uuid4()),
                    vector=emb.tolist(),
                    payload={
                        "repo_id": repo_id,
                        "file_path": c["file_path"],
                        "language": c["language"],
                        "content": c["content"],
                        "start_line": c["start_line"],
                        "end_line": c["end_line"],
                    },
                )
                for emb, c in zip(embeddings, batch)
            ]
            client.upsert(collection_name=settings.qdrant_collection, points=points)

        if repo:
            repo.status = "indexed"
            repo.file_count = len(files)
            repo.chunk_count = len(all_chunks)
            db.commit()

        return len(files), len(all_chunks)

    except Exception as e:
        logger.error("Ingestion failed for repo %d: %s", repo_id, e)
        if repo:
            repo.status = "failed"
            db.commit()
        raise


def delete_repo_vectors(repo_id: int):
    client = get_qdrant()
    ensure_collection(client)  # guarantees index exists before filtering
    client.delete(
        collection_name=settings.qdrant_collection,
        points_selector=Filter(
            must=[FieldCondition(key="repo_id", match=MatchValue(value=repo_id))]
        ),
    )
