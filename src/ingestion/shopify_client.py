"""Shared Shopify Admin REST client utilities for credential resolution and rate limiting."""

import logging
import os
import time
from typing import Callable
import requests

logger = logging.getLogger(__name__)


def parse_rate_limit_header(header_val: str | None) -> tuple[int, int]:
    """Parse 'X-Shopify-Shop-Api-Call-Limit' ('current/max') into (current, max)."""
    if not header_val or "/" not in header_val:
        return 0, 40

    parts = header_val.split("/")
    try:
        return int(parts[0].strip()), int(parts[1].strip())
    except (ValueError, IndexError):
        return 0, 40


def resolve_shopify_context(
    shop_name: str | None = None,
    access_token: str | None = None,
    api_version: str | None = None,
) -> tuple[str, str, dict[str, str]]:
    """Resolve normalized Shopify shop handle, API version, and auth headers."""
    resolved_shop = (shop_name or os.getenv("SHOPIFY_SHOP_NAME", "")).strip()
    resolved_token = (access_token or os.getenv("SHOPIFY_ACCESS_TOKEN", "")).strip()
    resolved_version = (api_version or os.getenv("SHOPIFY_API_VERSION", "2024-07")).strip()

    if not resolved_shop or not resolved_token:
        raise ValueError(
            "Shopify credentials missing. Provide shop_name and access_token "
            "or set SHOPIFY_SHOP_NAME and SHOPIFY_ACCESS_TOKEN in environment."
        )

    clean_shop = (
        resolved_shop.replace("https://", "")
        .replace("http://", "")
        .replace(".myshopify.com", "")
        .strip("/")
    )
    headers = {
        "X-Shopify-Access-Token": resolved_token,
        "Content-Type": "application/json",
    }
    return clean_shop, resolved_version, headers


def execute_with_rate_limit(
    request_fn: Callable[[], requests.Response],
    max_retries: int = 5,
    base_sleep: float = 0.0,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> requests.Response | None:
    """Execute a Shopify REST request with HTTP 429 backoff and leaky-bucket throttling."""
    attempt = 0
    response = None
    while attempt < max_retries:
        response = request_fn()
        if response.status_code == 429:
            retry_after_str = response.headers.get("Retry-After", "2.0")
            try:
                retry_after = float(retry_after_str)
            except ValueError:
                retry_after = 2.0

            body_text = str(getattr(response, "text", "") or "").lower()
            if "minute" in body_text:
                backoff_sleep = max(15.0, retry_after) * (attempt + 1)
            else:
                backoff_sleep = retry_after * (2 ** attempt)

            logger.warning(
                "Rate limit exceeded (HTTP 429). Retrying after %.2f seconds (attempt %d/%d).",
                backoff_sleep,
                attempt + 1,
                max_retries,
            )
            sleep_fn(backoff_sleep)
            attempt += 1
            continue
        break

    if response is not None:
        limit_header = response.headers.get("X-Shopify-Shop-Api-Call-Limit")
        current_calls, max_limit = parse_rate_limit_header(limit_header)
        if current_calls > 32:
            drain_seconds = max(1.0, (current_calls - 30) / 2.0)
            logger.info(
                "Call limit at %d/%d. Throttling for %.2f seconds.",
                current_calls,
                max_limit,
                drain_seconds,
            )
            sleep_fn(drain_seconds)
        elif base_sleep > 0:
            sleep_fn(base_sleep)
    elif base_sleep > 0:
        sleep_fn(base_sleep)

    return response
