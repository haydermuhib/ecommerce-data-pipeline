"""Extract historical orders from the Shopify Admin REST API.

Provides cursor-based pagination, rate limit tracking, and disk caching
for raw ingestion workloads.
"""

import argparse
import json
import logging
import os
import sys
import time
from typing import Any
import requests

logger = logging.getLogger(__name__)


def parse_rate_limit_header(header_val: str | None) -> tuple[int, int]:
    """Parse the Shopify API call limit response header.

    Shopify returns 'X-Shopify-Shop-Api-Call-Limit' formatted as 'current/max'
    (e.g., '32/40').

    Args:
        header_val: Raw header string value or None.

    Returns:
        Tuple of (current_calls, max_limit). Defaults to (0, 40) if missing or malformed.
    """
    if not header_val or "/" not in header_val:
        return 0, 40

    parts = header_val.split("/")
    try:
        return int(parts[0].strip()), int(parts[1].strip())
    except (ValueError, IndexError):
        return 0, 40


def parse_link_header(link_header: str | None) -> str | None:
    """Extract next page URL from RFC 5988 Link header.

    Args:
        link_header: Header value containing relation links.

    Returns:
        Next page target URL if rel="next" is present, otherwise None.
    """
    if not link_header or 'rel="next"' not in link_header:
        return None

    for part in link_header.split(","):
        if 'rel="next"' in part:
            segments = part.split(";")
            return segments[0].strip().strip("<> ")

    return None


def extract_orders_from_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flatten order records across API response pages.

    Args:
        pages: List of JSON payloads returned by Shopify API.

    Returns:
        Combined list of individual order dictionaries.
    """
    orders: list[dict[str, Any]] = []
    for page in pages:
        orders.extend(page.get("orders", []))
    return orders


def fetch_shopify_orders(
    shop_name: str | None = None,
    access_token: str | None = None,
    api_version: str = "2024-07",
    output_path: str = "data/raw/shopify_orders.json",
    limit: int = 250,
) -> list[dict[str, Any]]:
    """Extract all orders from Shopify Admin REST API using cursor pagination.

    Iterates through paginated pages via RFC 5988 Link headers, applies rate-limit
    throttling when leaky bucket usage exceeds 32 calls, backs off on HTTP 429,
    and caches raw JSON records to disk.

    Args:
        shop_name: Store domain or handle. Defaults to SHOPIFY_SHOP_NAME env var.
        access_token: Admin API token. Defaults to SHOPIFY_ACCESS_TOKEN env var.
        api_version: Shopify API release version.
        output_path: Target filesystem path for persisted raw JSON.
        limit: Order count per page (maximum allowed by Shopify REST API is 250).

    Returns:
        List of all extracted order dictionaries.

    Raises:
        ValueError: If store credentials cannot be resolved.
        requests.HTTPError: If an unhandled non-2xx status code occurs.
    """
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
    base_url = f"https://{clean_shop}.myshopify.com/admin/api/{resolved_version}/orders.json"
    headers = {
        "X-Shopify-Access-Token": resolved_token,
        "Content-Type": "application/json",
    }

    url: str | None = f"{base_url}?status=any&limit={limit}"
    all_orders: list[dict[str, Any]] = []
    page_count = 0

    while url:
        attempt = 0
        max_retries = 3
        response: requests.Response | None = None

        while attempt < max_retries:
            response = requests.get(url, headers=headers, timeout=20)
            if response.status_code == 429:
                retry_after_str = response.headers.get("Retry-After", "2.0")
                try:
                    retry_after = float(retry_after_str)
                except ValueError:
                    retry_after = 2.0

                backoff = retry_after * (2 ** attempt)
                logger.warning(
                    "Rate limit reached (HTTP 429). Retrying in %.2f seconds (attempt %d/%d).",
                    backoff,
                    attempt + 1,
                    max_retries,
                )
                time.sleep(backoff)
                attempt += 1
                continue

            response.raise_for_status()
            break

        if response is None or response.status_code != 200:
            if response is not None:
                response.raise_for_status()
            raise RuntimeError(f"Failed to fetch Shopify orders from {url}")

        page_count += 1
        data = response.json()
        orders = data.get("orders", [])
        all_orders.extend(orders)
        logger.info("Page %d retrieved: %d orders (total so far: %d)", page_count, len(orders), len(all_orders))

        # Check leaky bucket usage and throttle proactively if usage exceeds 32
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
            time.sleep(drain_seconds)

        link_header = response.headers.get("Link")
        url = parse_link_header(link_header)

    parent_dir = os.path.dirname(output_path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(all_orders, f, indent=2)

    logger.info("Ingestion complete: %d orders saved to %s", len(all_orders), output_path)
    return all_orders


def extract_all_orders(
    shop_name: str | None = None,
    access_token: str | None = None,
    api_version: str = "2024-07",
    output_path: str = "data/raw/shopify_orders.json",
) -> list[dict[str, Any]]:
    """Extract all historical orders from Shopify.

    Convenience wrapper around fetch_shopify_orders.
    """
    return fetch_shopify_orders(
        shop_name=shop_name,
        access_token=access_token,
        api_version=api_version,
        output_path=output_path,
    )


def main() -> None:
    """CLI entry point for running order ingestion."""
    parser = argparse.ArgumentParser(description="Ingest historical orders from Shopify REST API.")
    parser.add_argument("--shop-name", default=None, help="Shopify store handle or domain")
    parser.add_argument("--access-token", default=None, help="Shopify Admin API token")
    parser.add_argument("--api-version", default="2024-07", help="Shopify API release version")
    parser.add_argument("--output", default="data/raw/shopify_orders.json", help="Destination file path")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    try:
        orders = fetch_shopify_orders(
            shop_name=args.shop_name,
            access_token=args.access_token,
            api_version=args.api_version,
            output_path=args.output,
        )
        print(f"Successfully extracted and saved {len(orders)} orders.")
    except Exception as exc:
        logger.error("Ingestion failed: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
