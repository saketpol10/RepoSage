# Vercel entrypoint: expose the FastAPI app from the app package.
import os

# Vercel functions can only write under /tmp. The Hugging Face hub client (used
# by fastembed to download the embedding model) reads these at import time.
os.environ.setdefault("HF_HOME", "/tmp/huggingface")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("FASTEMBED_CACHE_PATH", "/tmp/fastembed")

from app.main import app  # noqa: E402,F401
