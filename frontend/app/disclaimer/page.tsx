export default function DisclaimerPage() {
  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">Disclaimer</h1>
      <section className="card space-y-3 text-sm leading-6">
        <p>TESTINI is an academic capstone prototype. It is not a licensed investment adviser, broker, or trading system.</p>
        <p>Outputs are decision-support signals generated from historical data, statistical models, deterministic rules, and optional LLM explanations. They are not personalized financial advice and must not be treated as instructions to buy, sell, or hold securities.</p>
        <p>Market data, news data, model forecasts, and third-party APIs can be delayed, incomplete, unavailable, or inaccurate. Users remain responsible for all financial decisions.</p>
      </section>
    </div>
  );
}
