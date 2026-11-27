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


def push_orders_dry_run(
    orders: list[dict[str, Any]],
    filepath: str = "data/raw/simulated_orders.json",
) -> int:
    """Save order payloads locally to JSON without network execution.

    Args:
        orders: List of Shopify order payload dictionaries.
        filepath: Destination filesystem path.

    Returns:
        Count of written orders.
    """
    parent_dir = os.path.dirname(filepath)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(orders, f, indent=2)

    logger.info("Dry run complete: saved %d orders to %s", len(orders), filepath)
    return len(orders)


def push_orders_live(
    orders: list[dict[str, Any]],
    shop_name: str | None = None,
    access_token: str | None = None,
    api_version: str = "2024-07",
    max_orders: int | None = None,
    return_stats: bool = False,
) -> int | dict[str, int]:
    """Push order payloads to the Shopify Admin REST API with leaky bucket rate limiting.

    Inspects 'X-Shopify-Shop-Api-Call-Limit' after each request and throttles when
    bucket consumption exceeds 32 calls (80% of standard 40 capacity). Handles HTTP 429
    responses using 'Retry-After' headers with exponential backoff.

    Args:
        orders: List of Shopify order payloads to push.
        shop_name: Store domain or myshopify name. Defaults to SHOPIFY_SHOP_NAME env var.
        access_token: Admin API token. Defaults to SHOPIFY_ACCESS_TOKEN env var.
        api_version: Shopify API release version.
        max_orders: Maximum order count to push. None pushes all.
        return_stats: Whether to return detailed statistics dict instead of integer count.

    Returns:
        Integer count of successful orders, or summary dict if return_stats is True.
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
    url = f"https://{clean_shop}.myshopify.com/admin/api/{resolved_version}/orders.json"
    headers = {
        "X-Shopify-Access-Token": resolved_token,
        "Content-Type": "application/json",
    }

    to_push = orders[:max_orders] if max_orders is not None else orders
    success_count = 0
    failed_count = 0

    for i, order in enumerate(to_push):
        attempt = 0
        max_retries = 3
        response = None

        while attempt < max_retries:
            response = requests.post(url, headers=headers, json=order, timeout=15)

            if response.status_code == 429:
                retry_after_str = response.headers.get("Retry-After", "2.0")
                try:
                    retry_after = float(retry_after_str)
                except ValueError:
                    retry_after = 2.0

                backoff_sleep = retry_after * (2 ** attempt)
                logger.warning(
                    "Rate limit exceeded (HTTP 429). Retrying after %.2f seconds (attempt %d/%d).",
                    backoff_sleep,
                    attempt + 1,
                    max_retries,
                )
                time.sleep(backoff_sleep)
                attempt += 1
                continue

            break

        if response is not None and response.status_code == 201:
            success_count += 1
        else:
            failed_count += 1
            status = response.status_code if response is not None else "N/A"
            text = response.text if response is not None else "No response"
            logger.warning(
                "Order %d failed with status %s: %s",
                i + 1,
                status,
                text,
            )

        # Inspect leaky bucket call limit and throttle proactively
        if response is not None:
            limit_header = response.headers.get("X-Shopify-Shop-Api-Call-Limit")
            current_calls, max_limit = parse_rate_limit_header(limit_header)
            if current_calls > 32:
                # Calculate drain duration assuming 2 calls per second leak rate
                drain_seconds = max(1.0, (current_calls - 30) / 2.0)
                logger.info(
                    "Call limit at %d/%d. Throttling for %.2f seconds.",
                    current_calls,
                    max_limit,
                    drain_seconds,
                )
                time.sleep(drain_seconds)
            else:
                time.sleep(0.3)
        else:
            time.sleep(0.3)

    if return_stats:
        return {
            "success": success_count,
            "failed": failed_count,
            "total": len(to_push),
        }

    return success_count


def push_orders(
    orders: list[dict[str, Any]],
    shop_name: str | None = None,
    access_token: str | None = None,
    api_version: str = "2024-07",
    max_orders: int | None = None,
    dry_run: bool = False,
    filepath: str = "data/raw/simulated_orders.json",
) -> dict[str, int]:
    """Unified entrypoint for pushing simulated orders in dry-run or live mode.

    Args:
        orders: List of Shopify order payloads.
        shop_name: Store domain or myshopify name.
        access_token: Admin API token.
        api_version: Shopify API release version.
        max_orders: Maximum order count to push.
        dry_run: When True, writes to disk without sending HTTP requests.
        filepath: Destination path for dry-run export.

    Returns:
        Summary dict containing counts for success, failed, and total.
    """
    to_push = orders[:max_orders] if max_orders is not None else orders

    if dry_run:
        count = push_orders_dry_run(to_push, filepath=filepath)
        return {
            "success": count,
            "failed": 0,
            "total": count,
        }

    live_res = push_orders_live(
        orders=to_push,
        shop_name=shop_name,
        access_token=access_token,
        api_version=api_version,
        max_orders=max_orders,
        return_stats=True,
    )

    if isinstance(live_res, int):
        return {
            "success": live_res,
            "failed": len(to_push) - live_res,
            "total": len(to_push),
        }

    return live_res


def main() -> None:
    """CLI execution entrypoint."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    parser = argparse.ArgumentParser(description="Shopify Batch Order Pusher with Rate Limiting")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Export simulated orders locally to JSON without network requests",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        default=False,
        help="Execute live API calls against Shopify Admin REST API",
    )
    parser.add_argument(
        "--input",
        default="data/raw/simulated_orders.json",
        help="Path to JSON file containing simulated order payloads",
    )
    parser.add_argument(
        "--max-orders",
        type=int,
        default=None,
        help="Limit number of orders to push",
    )
    parser.add_argument(
        "--shop-name",
        default=None,
        help="Shopify store name or myshopify domain",
    )
    parser.add_argument(
        "--access-token",
        default=None,
        help="Shopify Admin API access token",
    )

    args = parser.parse_args()

    if not args.dry_run and not args.live:
        parser.error("Specify either --dry-run or --live mode.")

    if not os.path.exists(args.input):
        logger.error("Input file not found: %s", args.input)
        sys.exit(1)

    with open(args.input, "r", encoding="utf-8") as f:
        orders = json.load(f)

    if not isinstance(orders, list):
        logger.error("Input file must contain a JSON list of order objects.")
        sys.exit(1)

    result = push_orders(
        orders=orders,
        shop_name=args.shop_name,
        access_token=args.access_token,
        max_orders=args.max_orders,
        dry_run=args.dry_run,
        filepath=args.input,
    )

    logger.info(
        "Execution complete: Total=%d, Success=%d, Failed=%d",
        result["total"],
        result["success"],
        result["failed"],
    )


if __name__ == "__main__":
    main()
