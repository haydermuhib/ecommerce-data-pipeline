"""Unit tests for the shared Shopify Admin REST client utilities."""

from unittest.mock import MagicMock
import pytest

from src.ingestion.shopify_client import (
    execute_with_rate_limit,
    parse_rate_limit_header,
    resolve_shopify_context,
)


def test_parse_rate_limit_header_variants():
    assert parse_rate_limit_header("32/40") == (32, 40)
    assert parse_rate_limit_header(" 5 / 80 ") == (5, 80)
    assert parse_rate_limit_header(None) == (0, 40)
    assert parse_rate_limit_header("invalid") == (0, 40)
    assert parse_rate_limit_header("a/b") == (0, 40)


def test_resolve_shopify_context_normalizes_shop_domain():
    shop, version, headers = resolve_shopify_context(
        "https://snow-demo.myshopify.com/",
        "shpat_abc",
        "2024-10",
    )
    assert shop == "snow-demo"
    assert version == "2024-10"
    assert headers["X-Shopify-Access-Token"] == "shpat_abc"
    assert headers["Content-Type"] == "application/json"


def test_resolve_shopify_context_from_env(monkeypatch):
    monkeypatch.setenv("SHOPIFY_SHOP_NAME", "env-shop")
    monkeypatch.setenv("SHOPIFY_ACCESS_TOKEN", "shpat_env")
    monkeypatch.setenv("SHOPIFY_API_VERSION", "2024-07")

    shop, version, headers = resolve_shopify_context()
    assert shop == "env-shop"
    assert version == "2024-07"
    assert headers["X-Shopify-Access-Token"] == "shpat_env"


def test_resolve_shopify_context_missing_credentials_raises(monkeypatch):
    monkeypatch.delenv("SHOPIFY_SHOP_NAME", raising=False)
    monkeypatch.delenv("SHOPIFY_ACCESS_TOKEN", raising=False)

    with pytest.raises(ValueError, match="Shopify credentials missing"):
        resolve_shopify_context()


def test_execute_with_rate_limit_retries_429_and_throttles_bucket():
    sleeps: list[float] = []

    resp_429 = MagicMock(status_code=429, headers={"Retry-After": "1.5"}, text="Too Many Requests")
    resp_ok = MagicMock(status_code=200, headers={"X-Shopify-Shop-Api-Call-Limit": "36/40"})
    calls = iter([resp_429, resp_ok])

    result = execute_with_rate_limit(lambda: next(calls), max_retries=3, sleep_fn=sleeps.append)
    assert result is resp_ok
    assert sleeps == [1.5, 3.0]


def test_execute_with_rate_limit_minute_cap_uses_extended_backoff_and_base_sleep():
    sleeps: list[float] = []

    resp_429 = MagicMock(status_code=429, headers={"Retry-After": "2.0"}, text="Exceeded 5 calls per minute")
    resp_ok = MagicMock(status_code=201, headers={"X-Shopify-Shop-Api-Call-Limit": "10/40"})
    calls = iter([resp_429, resp_ok])

    result = execute_with_rate_limit(
        lambda: next(calls),
        max_retries=3,
        base_sleep=0.3,
        sleep_fn=sleeps.append,
    )
    assert result is resp_ok
    assert sleeps == [15.0, 0.3]
