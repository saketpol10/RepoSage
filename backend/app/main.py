import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .core.config import settings
from .core.database import Base, engine
from .api import auth, repos, chat
from .services.retrieval import ping_qdrant

logger = logging.getLogger(__name__)

# Create all tables on startup
Base.metadata.create_all(bind=engine)

app = FastAPI(title="RepoSage API", version="1.0.0", docs_url="/api/docs")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Without this, browsers hide the header and follow-up questions lose their session
    expose_headers=["X-Session-Id"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(repos.router, prefix="/api")
app.include_router(chat.router, prefix="/api")


@app.get("/health")
def health():
    return {"status": "ok", "service": "RepoSage"}


@app.get("/health/search")
def health_search():
    """Run a real vector search.

    A daily schedule (vercel.json) calls this: Qdrant suspends free clusters after
    a week without use and deletes them after four. Public because it is read-only.
    """
    try:
        ping_qdrant()
    except Exception:
        logger.exception("Qdrant is not responding")
        raise HTTPException(status_code=503, detail="Search is unavailable")
    return {"status": "ok"}
