"""Centralized analytical thresholds and scoring configuration for DuckDB marts."""

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class AnalyticsConfig:
    """Validated analytical parameters consumed across DuckDB transformation models."""

    sla_threshold_days: int = 5
    trailing_growth_days: int = 30
    rfm_quantiles: int = 4
    pareto_focus_pct: int = 80

    def __post_init__(self) -> None:
        if self.sla_threshold_days < 1:
            raise ValueError("sla_threshold_days must be >= 1.")
        if self.trailing_growth_days < 1:
            raise ValueError("trailing_growth_days must be >= 1.")
        if self.rfm_quantiles < 2:
            raise ValueError("rfm_quantiles must be >= 2.")
        if not 1 <= self.pareto_focus_pct <= 100:
            raise ValueError("pareto_focus_pct must be between 1 and 100.")


def load_analytics_config() -> AnalyticsConfig:
    """Load analytical thresholds from environment variables with validated defaults."""
    return AnalyticsConfig(
        sla_threshold_days=int(os.getenv("ANALYTICS_SLA_THRESHOLD_DAYS", "5")),
        trailing_growth_days=int(os.getenv("ANALYTICS_TRAILING_GROWTH_DAYS", "30")),
        rfm_quantiles=int(os.getenv("ANALYTICS_RFM_QUANTILES", "4")),
        pareto_focus_pct=int(os.getenv("ANALYTICS_PARETO_FOCUS_PCT", "80")),
    )
