import re
import tarfile
import tempfile
import uuid
import logging
import time
from pathlib import Path
from typing import BinaryIO, List, Tuple, Optional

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

CHUNK_SIZE = 1500
CHUNK_OVERLAP = 200
MAX_FILE_SIZE = 150_000
MAX_ARCHIVE_SIZE = 200_000_000
# Seconds. Stop before Vercel kills the function at 300 s, so the repo is marked failed
INDEX_TIME_LIMIT = 270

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

    # Qdrant needs payload indexes for the fields we filter on
    client.create_payload_index(
        collection_name=settings.qdrant_collection,
        field_name="repo_id",
        field_schema=PayloadSchemaType.INTEGER,
    )
    client.create_payload_index(
        collection_name=settings.qdrant_collection,
        field_name="file_path",
        field_schema=PayloadSchemaType.KEYWORD,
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
            language=lang, chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP
        )
    else:
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP
        )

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
            # The next chunk may start inside this one, up to CHUNK_OVERLAP back
            search_from = max(pos + 1, pos + len(chunk) - CHUNK_OVERLAP)
    return result


def _github_headers(token: str = "") -> dict:
    h = {"Accept": "application/vnd.github.v3+json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def parse_github_url(github_url: str) -> Tuple[str, str]:
    match = re.match(
        r"https?://(?:www\.)?github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", github_url.strip()
    )
    if not match:
        raise ValueError("Enter a repository URL like https://github.com/owner/repo")
    return match.group(1), match.group(2)


def check_github_repo(github_url: str, token: str = "") -> None:
    """Raise ValueError with a user-facing message if the repo can't be indexed."""
    owner, repo = parse_github_url(github_url)
    try:
        resp = requests.get(
            f"https://api.github.com/repos/{owner}/{repo}",
            headers=_github_headers(token), timeout=10,
        )
    except requests.RequestException:
        raise ValueError("Couldn't reach GitHub. Please try again.")
    if resp.status_code == 404:
        raise ValueError("Repository not found. Check the URL and that the repo is public.")
    if not resp.ok:
        raise ValueError("GitHub didn't accept the request. Please try again later.")


def extract_files(archive: BinaryIO) -> List[Tuple[str, str]]:
    """Read the indexable text files from a GitHub tarball, in memory."""
    files: List[Tuple[str, str]] = []
    with tarfile.open(fileobj=archive, mode="r:gz") as tar:
        for member in tar:
            # GitHub puts everything under one "owner-repo-sha/" directory
            path = member.name.partition("/")[2]
            if not member.isfile() or not path or member.size > MAX_FILE_SIZE:
                continue
            if any(p in SKIP_DIRS for p in Path(path).parts):
                continue
            if Path(path).suffix.lower() in SKIP_EXTENSIONS:
                continue
            raw = tar.extractfile(member).read()
            if b"\x00" in raw:  # binary
                continue
            files.append((path, raw.decode("utf-8", errors="ignore")))
    return files


def fetch_github_files(github_url: str, token: str = "") -> List[Tuple[str, str]]:
    owner, repo = parse_github_url(github_url)
    # One archive download instead of one API request per file
    with requests.get(
        f"https://api.github.com/repos/{owner}/{repo}/tarball",
        headers=_github_headers(token), timeout=30, stream=True,
    ) as resp, tempfile.TemporaryFile() as archive:
        resp.raise_for_status()
        for block in resp.iter_content(1 << 20):
            archive.write(block)
            if archive.tell() > MAX_ARCHIVE_SIZE:
                raise ValueError("Repository archive is too large")
        archive.seek(0)
        return extract_files(archive)


def ingest_repo(repo_id: int, github_url: str, db) -> None:
    from ..models.models import Repository

    deadline = time.monotonic() + INDEX_TIME_LIMIT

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
            if time.monotonic() > deadline:
                raise TimeoutError(f"Too large to index in time ({len(all_chunks)} chunks)")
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

    except Exception:
        logger.exception("Ingestion failed for repo %d", repo_id)
        db.rollback()
        db.query(Repository).filter(Repository.id == repo_id).update({"status": "failed"})
        db.commit()
        try:
            delete_repo_vectors(repo_id)  # don't leave a partial index behind
        except Exception:
            logger.exception("Could not clean up vectors for repo %d", repo_id)


def delete_repo_vectors(repo_id: int):
    client = get_qdrant()
    ensure_collection(client)  # guarantees index exists before filtering
    client.delete(
        collection_name=settings.qdrant_collection,
        points_selector=Filter(
            must=[FieldCondition(key="repo_id", match=MatchValue(value=repo_id))]
        ),
    )
