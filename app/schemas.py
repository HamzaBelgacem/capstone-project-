from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.security import validate_ticker_syntax

Action = Literal["BUY", "SELL", "HOLD"]
Confidence = Literal["HIGH", "MEDIUM", "LOW"]
PortfolioAction = Literal["REBALANCE", "HOLD", "REVIEW"]


class HoldingInput(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=15)
    weight: float = Field(..., gt=0, le=1, description="Portfolio weight as decimal, e.g. 0.25")
    sector: str = Field(default="Unknown", max_length=80)

    @field_validator("ticker")
    @classmethod
    def validate_ticker(cls, value: str) -> str:
        return validate_ticker_syntax(value)

    @field_validator("sector")
    @classmethod
    def normalize_sector(cls, value: str) -> str:
        value = (value or "Unknown").strip()
        return value or "Unknown"


class AnalyseRequest(BaseModel):
    portfolio: list[HoldingInput] = Field(..., min_length=1)
    portfolio_id: int | None = Field(default=None, description="Saved portfolio id to attach the analysis run to.")
    user_question: str = Field(default="Should I make any changes to my portfolio?", max_length=500)
    user_risk_level: int | None = Field(default=None, ge=1, le=5)
    period_days: int = Field(default=365, ge=120, le=1825)
    benchmark_ticker: str = Field(default="SPY", min_length=1, max_length=15)
    save_to_database: bool = True

    @field_validator("benchmark_ticker")
    @classmethod
    def validate_benchmark(cls, value: str) -> str:
        return validate_ticker_syntax(value)

    @model_validator(mode="after")
    def weights_must_sum_to_one(self) -> "AnalyseRequest":
        total = round(sum(holding.weight for holding in self.portfolio), 6)
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"Portfolio weights must sum to 1.0. Current sum is {total:.4f}.")
        tickers = [holding.ticker for holding in self.portfolio]
        if len(set(tickers)) != len(tickers):
            raise ValueError("Duplicate tickers are not allowed. Combine duplicate positions before analysis.")
        return self


class RiskComponentScore(BaseModel):
    volatility: float
    max_drawdown: float
    value_at_risk: float
    sector_concentration: float
    correlation_risk: float
    beta_exposure: float


class RiskResponse(BaseModel):
    annualised_return: float
    annualised_volatility: float
    sharpe_ratio: float
    sortino_ratio: float | None
    calmar_ratio: float | None
    max_drawdown: float
    value_at_risk_95: float
    conditional_var_95: float
    beta_vs_benchmark: float | None
    alpha_vs_benchmark: float | None
    tracking_error: float | None
    position_hhi: float
    sector_hhi: float
    correlation_risk: float
    composite_risk_score: float
    risk_level: int
    risk_label: str
    risk_flags: list[str]
    components: RiskComponentScore
    correlation_matrix: dict[str, dict[str, float]]


class ForecastResponse(BaseModel):
    ticker: str
    model_name: str
    expected_return_30d: float
    expected_volatility_30d: float
    model_confidence: float
    features: dict[str, float | str | None]


class OptimizerResponse(BaseModel):
    method: str
    current_weights: dict[str, float]
    optimal_weights: dict[str, float]
    recommended_changes: dict[str, float]
    expected_return_annual: float | None
    expected_volatility_annual: float | None
    expected_sharpe: float | None
    alternatives: dict[str, dict[str, float]] = Field(default_factory=dict)
    constraints: dict[str, float | str | int] = Field(default_factory=dict)


class SentimentResponse(BaseModel):
    ticker: str
    sentiment_score: float
    sentiment_label: Literal["positive", "neutral", "negative"]
    main_reason: str
    source: str = "neutral_default"


class RecommendationItem(BaseModel):
    ticker: str
    action: Action
    confidence: Confidence
    rationale: str
    suggested_weight_delta: float
    target_weight: float
    reason_codes: list[str]


class AuditMetadata(BaseModel):
    analysis_run_id: int | None = None
    persisted: bool = False
    generated_at: datetime
    benchmark_ticker: str
    deterministic_engine_version: str = "decision_engine_v1"
    llm_model: str | None = None
    llm_used: bool = False
    warnings: list[str] = Field(default_factory=list)


class AnalyseResponse(BaseModel):
    model_config = ConfigDict(json_schema_extra={"title": "TESTINI analysis response"})

    ok: bool = True
    risk: RiskResponse
    forecasts: list[ForecastResponse]
    optimizer: OptimizerResponse
    sentiment: list[SentimentResponse]
    recommendations: list[RecommendationItem]
    portfolio_action: PortfolioAction
    overall_rationale: str
    llm_explanation: str | None
    audit: AuditMetadata
    disclaimer: str = (
        "Academic prototype only. Outputs are decision-support signals, not licensed financial advice."
    )


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str


# Auth schemas
class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    display_name: str | None = Field(default=None, max_length=255)
    risk_level: int | None = Field(default=None, ge=1, le=5)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if "@" not in normalized or "." not in normalized.split("@")[-1]:
            raise ValueError("Use a valid email address.")
        return normalized


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserResponse(BaseModel):
    id: int
    email: str
    display_name: str | None
    risk_level: int | None
    created_at: datetime | None = None


class AuthResponse(BaseModel):
    ok: bool = True
    user: UserResponse
    access_token_expires_minutes: int


# Portfolio CRUD schemas
class PortfolioCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    risk_profile: int | None = Field(default=None, ge=1, le=5)
    holdings: list[HoldingInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_optional_holdings(self) -> "PortfolioCreateRequest":
        if self.holdings:
            total = round(sum(item.weight for item in self.holdings), 6)
            if abs(total - 1.0) > 0.01:
                raise ValueError(f"Holdings must sum to 1.0. Current sum is {total:.4f}.")
        return self


class PortfolioUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    risk_profile: int | None = Field(default=None, ge=1, le=5)
    holdings: list[HoldingInput] | None = None

    @model_validator(mode="after")
    def validate_holdings_if_present(self) -> "PortfolioUpdateRequest":
        if self.holdings is not None and self.holdings:
            total = round(sum(item.weight for item in self.holdings), 6)
            if abs(total - 1.0) > 0.01:
                raise ValueError(f"Holdings must sum to 1.0. Current sum is {total:.4f}.")
        return self


class HoldingAddRequest(HoldingInput):
    pass


class HoldingResponse(BaseModel):
    id: int
    ticker: str
    weight: float
    sector: str


class PortfolioResponse(BaseModel):
    id: int
    name: str
    risk_profile: int | None
    holdings: list[HoldingResponse]
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PortfolioListResponse(BaseModel):
    items: list[PortfolioResponse]


class DeleteResponse(BaseModel):
    ok: bool = True
    deleted_id: int


# History / audit schemas
class RecommendationSummary(BaseModel):
    BUY: int = 0
    SELL: int = 0
    HOLD: int = 0


class HistoryRunSummary(BaseModel):
    id: int
    portfolio_id: int
    portfolio_name: str
    created_at: datetime | None
    benchmark_ticker: str
    composite_risk_score: float | None
    risk_level: int | None
    portfolio_action: str
    recommendation_summary: RecommendationSummary


class HistoryRunsResponse(BaseModel):
    items: list[HistoryRunSummary]


class HistoryRunDetail(BaseModel):
    id: int
    portfolio_id: int
    portfolio_name: str
    created_at: datetime | None
    benchmark_ticker: str
    portfolio_snapshot: dict
    input_payload: dict
    risk: dict | None
    forecasts: list[dict]
    optimizer: dict
    sentiment: list[dict]
    recommendations: list[dict]
    portfolio_action: str
    overall_rationale: str
    audit_logs: list[dict]


class MetricDelta(BaseModel):
    metric: str
    run_a: float | int | str | None
    run_b: float | int | str | None
    delta: float | None


class HistoryCompareResponse(BaseModel):
    run_a: HistoryRunDetail
    run_b: HistoryRunDetail
    deltas: list[MetricDelta]
