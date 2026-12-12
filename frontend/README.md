# TESTINI Next.js Frontend

This is the full React/Next.js interface for the AI Portfolio Intelligence Platform.

## Run locally

```bash
cd frontend
cp .env.local.example .env.local
npm install
npm run dev
```

Backend default:

```text
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

## Pages

- `/dashboard` portfolio overview
- `/portfolio/new` portfolio builder
- `/portfolio/:id` portfolio detail
- `/portfolio/:id/risk` risk analysis
- `/portfolio/:id/recommendations` deterministic BUY/SELL/HOLD recommendations
- `/portfolio/:id/forecasts` forecasting outputs
- `/portfolio/:id/sentiment` news sentiment
- `/history` historical runs and comparison
- `/methodology` model explanations
- `/disclaimer` academic / not financial advice disclaimer

The app uses `credentials: include`, so the FastAPI backend must set the JWT in an httpOnly cookie and CORS must allow the frontend origin.
