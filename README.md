# TESTINI — AI Portfolio Intelligence Platform

TESTINI is a capstone-ready AI portfolio intelligence platform. It moves the original FastAPI + Groq prompt demo into a modular system where data pipelines, forecasting models, risk analytics, optimization, and deterministic rules make the decision; the LLM only explains the decision.

## Current status

Implemented in this phase:

- FastAPI backend with modular routes for analysis, auth, portfolio CRUD, and history comparison.
- httpOnly-cookie JWT authentication: register, login, logout, refresh, and `/api/auth/me`.
- Protected portfolio CRUD endpoints.
- Protected analysis endpoint when `AUTH_REQUIRED=true`.
- Live news ingestion adapters for NewsAPI, Alpha Vantage, and Finnhub.
- 4-hour in-memory news cache to reduce provider rate-limit pressure.
- FinBERT sentiment inference with DistilBERT fallback when `transformers`/`torch` are installed.
- Graceful sentiment fallback to provider sentiment scores or lexicon scoring when ML dependencies are unavailable.
- Sentiment is wired into the deterministic recommendation engine, not directly into the LLM.
- Full Black-Litterman posterior-return optimizer using market-cap priors from yfinance metadata.
- Mean-variance fallback when market-cap priors are incomplete or unavailable.
- Historical analysis endpoints for run listing, run detail, and side-by-side comparison.
- Next.js frontend scaffold with dashboard, portfolio builder, portfolio detail, risk, recommendations, forecasts, sentiment, history, methodology, and disclaimer pages.

Existing core pipeline still works:

- Real market data through yfinance close prices.
- Baseline return forecasting: moving average, EMA, and linear-regression ensemble.
- Expanded risk engine: beta, alpha, VaR, CVaR, Sortino, Calmar, tracking error, correlation matrix, sector/position concentration, drawdown, Sharpe.
- Weighted composite risk score:
  - 30% volatility
  - 20% max drawdown
  - 15% VaR
  - 15% sector concentration
  - 10% correlation risk
  - 10% beta exposure
- Portfolio optimizer with maximum Sharpe, minimum volatility, mean-variance, inverse-volatility risk-parity, and Black-Litterman alternatives.
- Deterministic BUY / SELL / HOLD rules in `app/recommendations/decision_engine.py`.
- Optional Groq explanation layer in `app/recommendations/llm_explainer.py`.
- SQLAlchemy persistence layer with users, portfolios, holdings, analysis runs, risk scores, forecasts, recommendations, sentiment, and audit logs.

## Backend local run

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Open:

```text
http://localhost:8000/api/health
```

## Enable live FinBERT / DistilBERT sentiment

The backend is wired for transformer sentiment, but the heavy ML dependencies are separated so the core app stays deployable in lighter environments.

```bash
pip install -r requirements-ml.txt
```

Then set:

```text
ENABLE_SENTIMENT=true
ENABLE_TRANSFORMER_SENTIMENT=true
FINBERT_MODEL_NAME=ProsusAI/finbert
DISTILBERT_MODEL_NAME=distilbert-base-uncased-finetuned-sst-2-english
```

If FinBERT is unavailable, the app attempts DistilBERT. If transformer inference is unavailable, it falls back to Alpha Vantage provider sentiment scores or lexicon scoring.

## External API keys

Add keys to `.env` only:

```text
NEWSAPI_KEY=your_key
ALPHA_VANTAGE_KEY=your_key
FINNHUB_KEY=your_key
GROQ_API_KEY=your_key
```

Provider priority for company news:

```text
NewsAPI -> Alpha Vantage -> Finnhub
```

## Authentication

Required endpoints:

```http
POST /api/auth/register
POST /api/auth/login
POST /api/auth/logout
POST /api/auth/refresh
GET  /api/auth/me
```

Authentication uses signed access and refresh JWTs stored in httpOnly cookies. The frontend uses `credentials: include`, retries once through `/api/auth/refresh`, and does not store tokens in `localStorage`.

## Portfolio CRUD

```http
POST   /api/portfolio/create
GET    /api/portfolio/all
GET    /api/portfolio/{id}
PUT    /api/portfolio/{id}/update
DELETE /api/portfolio/{id}/delete
POST   /api/portfolio/{id}/holding/add
DELETE /api/portfolio/{id}/holding/{ticker}/remove
```

All portfolio operations require authentication.

## Analysis

```http
POST /api/analyse
```

Example:

```json
{
  "portfolio_id": 1,
  "portfolio": [
    {"ticker": "AAPL", "weight": 0.40, "sector": "Technology"},
    {"ticker": "MSFT", "weight": 0.30, "sector": "Technology"},
    {"ticker": "BND", "weight": 0.30, "sector": "Fixed Income"}
  ],
  "user_question": "Should I rebalance?",
  "user_risk_level": 3,
  "period_days": 365,
  "benchmark_ticker": "SPY",
  "save_to_database": true
}
```

Pipeline:

```text
Raw market data
  -> feature engineering
  -> forecasting models
  -> advanced risk engine
  -> Black-Litterman / optimizer
  -> deterministic recommendation rules
  -> optional LLM explanation
  -> database audit trail
```

## History / audit API

```http
GET /api/history/runs
GET /api/history/runs/{run_id}
GET /api/history/compare?run_a=1&run_b=2
```

The history interface supports risk score trends, individual run detail, and side-by-side comparison of risk score, risk level, volatility, Sharpe, VaR, and drawdown.

## Next.js frontend

```bash
cd frontend
cp .env.local.example .env.local
npm install
npm run dev
```

Set:

```text
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

Frontend pages:

- `/dashboard`
- `/portfolio/new`
- `/portfolio/:id`
- `/portfolio/:id/risk`
- `/portfolio/:id/recommendations`
- `/portfolio/:id/forecasts`
- `/portfolio/:id/sentiment`
- `/history`
- `/methodology`
- `/disclaimer`

## Tests

```bash
pytest -q
```

Current suite: core analysis, invalid ticker rejection, market-data error handling, Groq fallback, risk metrics, and deterministic decision rules.

## Architecture

```text
app/
  main.py
  api/
    analyse.py
    auth.py
    portfolio.py
    history.py
  core/
    config.py
    security.py
    exceptions.py
  data/
    market_data.py
    news_data.py
    macro_data.py
  models/
    forecasting.py
    sentiment.py
    optimization.py
  risk/
    metrics.py
    scoring.py
  recommendations/
    decision_engine.py
    llm_explainer.py
  database/
    models.py
    repository.py
    session.py
frontend/
  app/
  components/
  lib/
tests/
```

## Capstone disclaimer

This application is an academic prototype and is not financial advice. It does not execute trades or guarantee outcomes.
