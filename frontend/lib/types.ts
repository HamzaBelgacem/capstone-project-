export type Holding = {
  id?: number;
  ticker: string;
  weight: number;
  sector: string;
};

export type Portfolio = {
  id: number;
  name: string;
  risk_profile: number | null;
  holdings: Holding[];
  created_at?: string;
  updated_at?: string;
};

export type User = {
  id: number;
  email: string;
  display_name?: string | null;
  risk_level?: number | null;
};

export type Forecast = {
  ticker: string;
  model_name: string;
  expected_return_30d: number;
  expected_volatility_30d: number;
  model_confidence: number;
  features: Record<string, number | string | null>;
};

export type Recommendation = {
  ticker: string;
  action: 'BUY' | 'SELL' | 'HOLD';
  confidence: 'HIGH' | 'MEDIUM' | 'LOW';
  rationale: string;
  suggested_weight_delta: number;
  target_weight: number;
  reason_codes: string[];
};

export type Sentiment = {
  ticker: string;
  sentiment_score: number;
  sentiment_label: 'positive' | 'neutral' | 'negative';
  main_reason: string;
  source: string;
};

export type Risk = {
  annualised_return: number;
  annualised_volatility: number;
  sharpe_ratio: number;
  sortino_ratio: number | null;
  calmar_ratio: number | null;
  max_drawdown: number;
  value_at_risk_95: number;
  conditional_var_95: number;
  beta_vs_benchmark: number | null;
  alpha_vs_benchmark: number | null;
  tracking_error: number | null;
  position_hhi: number;
  sector_hhi: number;
  correlation_risk: number;
  composite_risk_score: number;
  risk_level: number;
  risk_label: string;
  risk_flags: string[];
  correlation_matrix: Record<string, Record<string, number>>;
};

export type Optimizer = {
  method: string;
  current_weights: Record<string, number>;
  optimal_weights: Record<string, number>;
  recommended_changes: Record<string, number>;
  expected_return_annual: number | null;
  expected_volatility_annual: number | null;
  expected_sharpe: number | null;
  alternatives: Record<string, Record<string, number>>;
  constraints: Record<string, number | string>;
};

export type AnalyseResponse = {
  ok: boolean;
  risk: Risk;
  forecasts: Forecast[];
  optimizer: Optimizer;
  sentiment: Sentiment[];
  recommendations: Recommendation[];
  portfolio_action: 'REBALANCE' | 'HOLD' | 'REVIEW';
  overall_rationale: string;
  llm_explanation: string | null;
  audit: {
    analysis_run_id: number | null;
    persisted: boolean;
    generated_at: string;
    benchmark_ticker: string;
    llm_used: boolean;
    warnings: string[];
  };
  disclaimer: string;
};

export type HistoryRunSummary = {
  id: number;
  portfolio_id: number;
  portfolio_name: string;
  created_at: string;
  benchmark_ticker: string;
  composite_risk_score: number | null;
  risk_level: number | null;
  portfolio_action: string;
  recommendation_summary: { BUY: number; SELL: number; HOLD: number };
};
