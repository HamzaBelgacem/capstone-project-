# Deploy TESTINI

The repository now contains two deployable apps:

1. FastAPI backend at the repository root.
2. Next.js frontend under `frontend/`.

For the least fragile capstone deployment, deploy them as two Vercel projects:

- Backend project root: repository root.
- Frontend project root: `frontend/`.

## Backend: FastAPI on Vercel

### 1. Push to GitHub

```bash
git init
git add .
git commit -m "Wire TESTINI external integrations"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git
git push -u origin main
```

Never commit `.env`.

### 2. Import backend project

In Vercel:

```text
New Project -> Import Git Repository
Root Directory: repository root
Framework Preset: Other
Build Command: leave empty
Output Directory: leave empty
```

The backend entrypoint is:

```text
api/index.py
```

### 3. Backend environment variables

Minimum production values:

```text
APP_ENV=production
DEBUG=false
AUTH_REQUIRED=true
JWT_SECRET_KEY=replace-with-a-long-random-secret
COOKIE_SECURE=true
COOKIE_SAMESITE=none
CORS_ORIGINS=https://YOUR_FRONTEND_DOMAIN.vercel.app
DATABASE_URL=postgresql+psycopg2://USER:PASSWORD@HOST:PORT/DBNAME?sslmode=require
ENABLE_PERSISTENCE=true
DEFAULT_BENCHMARK_TICKER=SPY
DEFAULT_RISK_FREE_RATE=0.04
MIN_PRICE_OBSERVATIONS=90
ENABLE_MARKET_CAP_PRIORS=true
```

Optional integrations:

```text
GROQ_API_KEY=gsk_...
LLM_REQUIRED=false
NEWSAPI_KEY=...
ALPHA_VANTAGE_KEY=...
FINNHUB_KEY=...
ENABLE_SENTIMENT=true
ENABLE_TRANSFORMER_SENTIMENT=false
```

For Vercel serverless, keep `ENABLE_TRANSFORMER_SENTIMENT=false` unless your plan and bundle size support PyTorch. The code is wired for FinBERT/DistilBERT, but transformer inference is usually better deployed on Render/Railway/Fly.io or a separate model endpoint.

### 4. Backend smoke test

```bash
curl https://YOUR_BACKEND_DOMAIN.vercel.app/api/health
```

## Frontend: Next.js on Vercel

### 1. Import frontend project

In Vercel:

```text
New Project -> Import same GitHub repository
Root Directory: frontend
Framework Preset: Next.js
```

### 2. Frontend environment variables

```text
NEXT_PUBLIC_API_BASE_URL=https://YOUR_BACKEND_DOMAIN.vercel.app
```

### 3. CORS and cookies

Because the frontend uses `credentials: include` and the backend stores JWTs in httpOnly cookies:

```text
Backend COOKIE_SECURE=true
Backend COOKIE_SAMESITE=none
Backend CORS_ORIGINS=https://YOUR_FRONTEND_DOMAIN.vercel.app
Frontend NEXT_PUBLIC_API_BASE_URL=https://YOUR_BACKEND_DOMAIN.vercel.app
```

## Database

Do not use SQLite for persistent Vercel production deployments.

Use an external PostgreSQL provider such as Neon, Supabase, Railway, Render Postgres, or Vercel Postgres-compatible PostgreSQL.

Example:

```text
DATABASE_URL=postgresql+psycopg2://USER:PASSWORD@HOST:PORT/DBNAME?sslmode=require
```

## Local full-stack run

Terminal 1:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Terminal 2:

```bash
cd frontend
cp .env.local.example .env.local
npm install
npm run dev
```

Open:

```text
http://localhost:3000
```

## Common fixes

- `ModuleNotFoundError: app`: backend Vercel root directory is wrong. Use the repository root.
- Browser login works but authenticated API calls fail: cookie/CORS mismatch. Check `COOKIE_SAMESITE`, `COOKIE_SECURE`, and `CORS_ORIGINS`.
- Database write errors: use external PostgreSQL, not SQLite.
- Transformer sentiment fails on Vercel: set `ENABLE_TRANSFORMER_SENTIMENT=false`, or deploy model inference to a heavier runtime.
- Black-Litterman fallback warning: one or more ticker market caps were unavailable. The optimizer degrades to forecast/historical mean-variance inputs by design.
- yfinance empty data: invalid ticker, temporary provider issue, market data unavailable, or rate limiting.
