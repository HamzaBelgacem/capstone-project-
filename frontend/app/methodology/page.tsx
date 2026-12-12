export default function MethodologyPage() {
  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">Methodology</h1>
      <section className="card space-y-3 text-sm leading-6">
        <p><strong>Data pipeline:</strong> the backend pulls validated historical close prices and benchmark data, then computes returns, volatility, drawdown, beta, alpha, VaR, CVaR, tracking error, Sortino, Calmar, position concentration, sector concentration, and correlation risk.</p>
        <p><strong>Forecasting:</strong> each ticker receives baseline return signals from moving average, exponential moving average, and linear regression. These are intentionally simple, auditable models before adding heavier sequence models.</p>
        <p><strong>Optimization:</strong> the optimizer supports maximum Sharpe, minimum volatility, mean-variance, inverse-volatility risk parity, and Black-Litterman posterior returns using market-cap priors where available. If market-cap data is missing, the system degrades to mean-variance style fallback logic.</p>
        <p><strong>Sentiment:</strong> live news flows from NewsAPI, Alpha Vantage, or Finnhub into FinBERT/DistilBERT when transformer dependencies are installed. If no model is available, the backend falls back to provider sentiment scores or lexicon scoring.</p>
        <p><strong>Recommendations:</strong> BUY, SELL, and HOLD are deterministic outputs from the rule engine. The LLM receives only final decisions and reason codes and writes a plain-language explanation.</p>
      </section>
    </div>
  );
}
