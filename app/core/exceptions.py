from __future__ import annotations


class TestiniError(Exception):
    """Base application exception."""


class MarketDataError(TestiniError, ValueError):
    """Raised when market data cannot be downloaded or validated."""


class ModelPipelineError(TestiniError):
    """Raised when forecasting, optimization, or recommendations fail."""


class PersistenceError(TestiniError):
    """Raised when an analysis cannot be persisted."""
