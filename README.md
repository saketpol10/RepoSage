# RepoSage

AI-powered codebase onboarding assistant. Index any public GitHub repo and ask natural language questions — every answer is cited with the exact file and line numbers. Access the app at https://reposage-app.vercel.app/

## Stack

| Layer | Tech |
|---|---|
| Backend | FastAPI · Python 3.13 · SQLAlchemy · JWT auth |
| Vector DB | Qdrant Cloud (free tier) |
| LLM | Groq (llama-3.3-70b-versatile) — streaming |
| Embeddings | all-MiniLM-L6-v2 (sentence-transformers) |
| Frontend | Next.js 15 · TypeScript · Tailwind CSS |
| Database | PostgreSQL (Railway) |
| Deploy | Railway (backend) + Vercel (frontend) |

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

### 2. Railway (backend + Postgres)
1. Push this repo to GitHub
2. Create a new Railway project → **Deploy from GitHub repo**
3. Add a **PostgreSQL** plugin — Railway injects `DATABASE_URL` automatically
4. Set environment variables (Settings → Variables):
   ```
   GROQ_API_KEY=...
   QDRANT_URL=...
   QDRANT_API_KEY=...
   SECRET_KEY=<openssl rand -hex 32>
   CORS_ORIGINS=https://your-app.vercel.app
   ```
5. Railway will build from `railway.json` and deploy

### 3. Vercel (frontend)
1. Import the repo in [vercel.com](https://vercel.com) → set **Root Directory** to `frontend`
2. Add environment variable:
   ```
   NEXT_PUBLIC_API_URL=https://your-railway-backend.up.railway.app
   ```
3. Deploy

### 4. CI/CD (GitHub Actions)
Add these secrets to your GitHub repo:
- `RAILWAY_TOKEN` — from Railway dashboard → Account → Tokens
- `VERCEL_TOKEN` — from Vercel → Settings → Tokens
- `VERCEL_ORG_ID` — from `.vercel/project.json` after first `vercel` deploy
- `VERCEL_PROJECT_ID` — same file

Every push to `main` will auto-deploy both services.

---

## How it works

1. **Index** — paste a public GitHub repo URL; the backend fetches every code file via the GitHub API, chunks it with language-aware splitters, embeds with `all-MiniLM-L6-v2`, and stores in Qdrant
2. **Retrieve** — your question is embedded and the top-5 most relevant code chunks are pulled from Qdrant with a repo-scoped filter
3. **Generate** — chunks + conversation history are sent to Groq (llama-3.3-70b) which streams a markdown answer with file citations back to the browser via SSE
