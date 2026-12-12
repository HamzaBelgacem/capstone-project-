from __future__ import annotations

from dataclasses import dataclass, asdict

from app.risk.metrics import AdvancedRiskMetrics


@dataclass(slots=True)
class CompositeRiskScore:
    composite_risk_score: float
    risk_level: int
    risk_label: str
    risk_flags: list[str]
    components: dict[str, float]

    def to_dict(self) -> dict:
        return asdict(self)


def _cap_0_100(value: float) -> float:
    return max(0.0, min(100.0, float(value)))


def score_advanced_risk(metrics: AdvancedRiskMetrics) -> CompositeRiskScore:
    """Weighted risk score using the capstone target formula.

    Risk Score =
      30% volatility + 20% max drawdown + 15% VaR + 15% sector concentration
      + 10% correlation risk + 10% beta exposure
    """
    volatility_score = _cap_0_100(metrics.annualised_volatility / 0.35 * 100)
    drawdown_score = _cap_0_100(abs(metrics.max_drawdown) / 0.50 * 100)
    var_score = _cap_0_100(abs(metrics.value_at_risk_95) / 0.05 * 100)
    sector_score = _cap_0_100(metrics.sector_hhi * 100)
    correlation_score = _cap_0_100(metrics.correlation_risk * 100)
    beta = abs(metrics.beta_vs_benchmark) if metrics.beta_vs_benchmark is not None else 1.0
    beta_score = _cap_0_100(beta / 2.0 * 100)

    components = {
        "volatility": round(volatility_score, 2),
        "max_drawdown": round(drawdown_score, 2),
        "value_at_risk": round(var_score, 2),
        "sector_concentration": round(sector_score, 2),
        "correlation_risk": round(correlation_score, 2),
        "beta_exposure": round(beta_score, 2),
    }

    composite = (
        0.30 * volatility_score
        + 0.20 * drawdown_score
        + 0.15 * var_score
        + 0.15 * sector_score
        + 0.10 * correlation_score
        + 0.10 * beta_score
    )
    composite = round(_cap_0_100(composite), 2)

    if composite < 20:
        level = 1
    elif composite < 40:
        level = 2
    elif composite < 60:
        level = 3
    elif composite < 80:
        level = 4
    else:
        level = 5

    labels = {1: "Low", 2: "Low–Medium", 3: "Medium", 4: "Medium–High", 5: "High"}
    flags = build_risk_flags(metrics, composite)

    return CompositeRiskScore(
        composite_risk_score=composite,
        risk_level=level,
        risk_label=labels[level],
        risk_flags=flags,
        components=components,
    )


def build_risk_flags(metrics: AdvancedRiskMetrics, composite_score: float) -> list[str]:
    flags: list[str] = []

    if metrics.annualised_volatility >= 0.25:
        flags.append(f"High annualised volatility: {metrics.annualised_volatility * 100:.1f}%")
    if metrics.max_drawdown <= -0.25:
        flags.append(f"Large historical drawdown: {metrics.max_drawdown * 100:.1f}%")
    if metrics.value_at_risk_95 <= -0.035:
        flags.append(f"Elevated 1-day VaR(95): {metrics.value_at_risk_95 * 100:.2f}%")
    if metrics.conditional_var_95 <= -0.05:
        flags.append(f"Elevated tail loss CVaR(95): {metrics.conditional_var_95 * 100:.2f}%")
    if metrics.sector_hhi >= 0.50:
        flags.append(f"High sector concentration: sector HHI {metrics.sector_hhi:.2f}")
    if metrics.position_hhi >= 0.50:
        flags.append(f"High position concentration: position HHI {metrics.position_hhi:.2f}")
    if metrics.correlation_risk >= 0.70:
        flags.append(f"High cross-asset correlation risk: {metrics.correlation_risk:.2f}")
    if metrics.beta_vs_benchmark is not None and metrics.beta_vs_benchmark >= 1.40:
        flags.append(f"High market beta vs benchmark: {metrics.beta_vs_benchmark:.2f}")
    if metrics.tracking_error is not None and metrics.tracking_error >= 0.18:
        flags.append(f"High tracking error vs benchmark: {metrics.tracking_error * 100:.1f}%")
    if composite_score >= 75:
        flags.append(f"Composite risk score is high: {composite_score:.1f}/100")

    return flags


def user_risk_limit(user_risk_level: int | None, inferred_level: int) -> float:
    """Map a 1-5 risk tolerance to the maximum acceptable composite risk score."""
    level = user_risk_level or inferred_level
    limits = {1: 25.0, 2: 40.0, 3: 55.0, 4: 70.0, 5: 85.0}
    return limits.get(level, 55.0)
