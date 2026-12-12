import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SECRET_KEY"] = "test-secret-key-that-is-long-enough-for-hs256"
os.environ["CORS_ORIGINS"] = "http://localhost:3000"

import numpy as np
import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import repos
from app.core.database import Base, get_db
from app.main import app
from app.services import generation, ingestion, retrieval


def fake_embed(texts):
    """Deterministic bag-of-words vectors, so no model download is needed."""
    out = np.zeros((len(texts), ingestion.VECTOR_SIZE), dtype=np.float32)
    for i, text in enumerate(texts):
        for word in text.lower().split():
            out[i, sum(map(ord, word)) % ingestion.VECTOR_SIZE] += 1
    return out / np.clip(np.linalg.norm(out, axis=1, keepdims=True), 1e-12, None)


FILES = [
    ("README.md", "# Widget\n\nWidget turns sprockets into gears.\n"),
    ("src/auth.py", "def login(user):\n    return check_password(user)\n"),
]


@pytest.fixture
def qdrant(monkeypatch):
    client = QdrantClient(":memory:")
    for module in (ingestion, retrieval):
        monkeypatch.setattr(module, "get_qdrant", lambda: client)
        monkeypatch.setattr(module, "embed", fake_embed)
    return client


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


@pytest.fixture
def client(qdrant, db_session, monkeypatch):
    def override():
        db = db_session()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(repos, "check_github_repo", lambda url, token="": None)
    monkeypatch.setattr(ingestion, "fetch_github_files", lambda url, token="": FILES)
    app.dependency_overrides[get_db] = override
    yield TestClient(app)
    app.dependency_overrides.clear()


class FakeLLM:
    """Stands in for the Groq client and records the prompts it receives."""

    def __init__(self):
        self.calls = []
        self.error = None
        self.chat = self
        self.completions = self

    def create(self, messages, **_):
        self.calls.append(messages)
        if self.error:
            raise self.error
        from types import SimpleNamespace as NS

        return iter(
            NS(choices=[NS(delta=NS(content=t))]) for t in (f"answer {len(self.calls)}", "!")
        )


@pytest.fixture
def llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(generation, "get_client", lambda: fake)
    return fake


@pytest.fixture
def signup(client):
    def _signup(name="ada"):
        r = client.post(
            "/api/auth/register",
            json={"email": f"{name}@example.com", "username": name, "password": "password123"},
        )
        assert r.status_code == 201
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return _signup
