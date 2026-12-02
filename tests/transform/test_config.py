import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.transform.config import AnalyticsConfig, load_analytics_config


def test_load_analytics_config_defaults(monkeypatch):
    for var in (
        "ANALYTICS_SLA_THRESHOLD_DAYS",
        "ANALYTICS_TRAILING_GROWTH_DAYS",
        "ANALYTICS_RFM_QUANTILES",
        "ANALYTICS_PARETO_FOCUS_PCT",
    ):
        monkeypatch.delenv(var, raising=False)

    cfg = load_analytics_config()
    assert cfg == AnalyticsConfig(
        sla_threshold_days=5,
        trailing_growth_days=30,
        rfm_quantiles=4,
        pareto_focus_pct=80,
    )


def test_load_analytics_config_env_overrides(monkeypatch):
    monkeypatch.setenv("ANALYTICS_SLA_THRESHOLD_DAYS", "4")
    monkeypatch.setenv("ANALYTICS_TRAILING_GROWTH_DAYS", "14")
    monkeypatch.setenv("ANALYTICS_RFM_QUANTILES", "5")
    monkeypatch.setenv("ANALYTICS_PARETO_FOCUS_PCT", "75")

    cfg = load_analytics_config()
    assert cfg.sla_threshold_days == 4
    assert cfg.trailing_growth_days == 14
    assert cfg.rfm_quantiles == 5
    assert cfg.pareto_focus_pct == 75


def test_analytics_config_rejects_invalid_bounds():
    with pytest.raises(ValueError):
        AnalyticsConfig(sla_threshold_days=0)
    with pytest.raises(ValueError):
        AnalyticsConfig(trailing_growth_days=0)
    with pytest.raises(ValueError):
        AnalyticsConfig(rfm_quantiles=1)
    with pytest.raises(ValueError):
        AnalyticsConfig(pareto_focus_pct=101)
