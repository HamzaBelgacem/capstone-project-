from __future__ import annotations

import numpy as np
import pandas as pd

from app.risk.metrics import annualised_volatility, herfindahl_hirschman_index, max_drawdown, value_at_risk


def test_annualised_volatility_zero_for_constant_returns():
    returns = pd.Series([0.001] * 252)
    assert annualised_volatility(returns) == 0.0


def test_hhi_equal_weight_diversified_is_zero_normalized():
    assert herfindahl_hirschman_index(np.array([0.25, 0.25, 0.25, 0.25])) == 0.0


def test_max_drawdown_known_case():
    returns = pd.Series([0.0, -0.20, 0.125])
    assert abs(max_drawdown(returns) + 0.20) < 1e-6


def test_var_is_negative_for_loss_tail():
    returns = pd.Series([-0.05, -0.01, 0.0, 0.01, 0.02])
    assert value_at_risk(returns, 0.95) < 0
