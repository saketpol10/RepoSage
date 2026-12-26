# RepoSage

AI-powered codebase onboarding assistant. Index any public GitHub repo and ask natural language questions — every answer is cited with the exact file and line numbers. Access the app at https://reposage-app.vercel.app/

## Stack

| Layer | Tech |
|---|---|
| Backend | FastAPI · Python 3.13 · SQLAlchemy · JWT auth |
| Vector DB | Qdrant Cloud (free tier) |
| LLM | Groq (openai/gpt-oss-120b) — streaming |
| Embeddings | all-MiniLM-L6-v2 (FastEmbed / ONNX Runtime, no PyTorch) |
| Frontend | Next.js 16 · TypeScript · Tailwind CSS |
| Database | Neon PostgreSQL (SQLite fallback for local dev) |
| Deploy | Vercel: frontend via GitHub Actions, backend as a Python (FastAPI) function |

---

## Local Development

### Prerequisites
- Python 3.13
- Node.js 20+
- Docker & Docker Compose (for full stack)

### Backend

```bash
cd backend
python3.13 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# Fill in GROQ_API_KEY, QDRANT_URL, QDRANT_API_KEY in .env

uvicorn app.main:app --reload
# API docs at http://localhost:8000/api/docs
```

### Frontend

```bash
cd frontend
npm install
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local
npm run dev
# App at http://localhost:3000
```

### Tests

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest
```

### Full stack with Docker Compose

```bash
cp backend/.env.example backend/.env
# Fill in GROQ_API_KEY, QDRANT_URL, QDRANT_API_KEY

docker compose up --build
```

---

## Deployment

### 1. Qdrant Cloud (free)
1. Create a cluster at [cloud.qdrant.io](https://cloud.qdrant.io)
2. Copy the cluster URL and API key

### 2. Backend (Vercel) + Postgres (Neon)
The backend runs on Vercel as a Python function (entry point `backend/index.py`, config in `backend/vercel.json`). Live at https://reposage-backend.vercel.app (health check: `/health`, API docs: `/api/docs`).

1. Create a Vercel project with **Root Directory** `backend` and connect it to this repo. Pushes that change `backend/` deploy it; other pushes are skipped.
2. Add Neon from the Vercel Marketplace (Storage → Neon) with the env prefix `DATABASE`, which provides `DATABASE_URL`.
3. Add these environment variables (as secrets):
```
GROQ_API_KEY=...
QDRANT_URL=...
QDRANT_API_KEY=...
GITHUB_TOKEN=...            # read-only, public repos; raises the GitHub API limit
SECRET_KEY=<openssl rand -hex 32>
CORS_ORIGINS=https://your-app.vercel.app
EXAMPLE_REPO_ID=...         # optional: id of an indexed repo that every user can chat with
```

The embedding model (~90 MB) is downloaded to `/tmp` on a cold start, so the first request after idle takes a few seconds longer. Indexing must finish within Vercel's 5-minute function limit, which covers typical small and medium repos.

A daily Vercel schedule (`backend/vercel.json`) calls `/health/search`, which runs a small Qdrant search, because Qdrant suspends free clusters after a week without use.

`backend/Dockerfile` builds the same backend as a container for any other host.

### 3. Vercel (frontend)
1. Import the repo in [vercel.com](https://vercel.com) → set **Root Directory** to `frontend`
2. Add environment variable:
   ```
   NEXT_PUBLIC_API_URL=https://your-backend-url
   ```
3. Deploy

### 4. CI/CD (GitHub Actions)
Add these secrets to your GitHub repo:
- `VERCEL_TOKEN` — from Vercel → Settings → Tokens
- `VERCEL_ORG_ID` — from `.vercel/project.json` after first `vercel` deploy
- `VERCEL_PROJECT_ID` — same file

Every push to `main` that changes `frontend/` deploys the frontend.

---

## How it works

1. **Index** — paste a public GitHub repo URL; the backend downloads the repo archive from GitHub, chunks each file with language-aware splitters, embeds with `all-MiniLM-L6-v2`, and stores in Qdrant
2. **Retrieve** — your question is embedded and the top-5 most relevant code chunks are pulled from Qdrant with a repo-scoped filter, along with the repo's file list
3. **Generate** — chunks + conversation history are sent to Groq (gpt-oss-120b) which streams a markdown answer with file citations back to the browser via SSE
