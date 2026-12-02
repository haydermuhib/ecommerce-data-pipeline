"""Unified command-line interface for the e-commerce data pipeline.

Orchestrates seeding, ingestion, transformation, and storage export
operations across the data lifecycle.
"""

import argparse
import json
import logging
import os
import sys
from typing import Any, Sequence
from dotenv import load_dotenv

from src.seeding.catalog import fetch_catalog
from src.seeding.simulator import simulate_order_stream, simulate_daily_orders
from src.seeding.pusher import delete_orders_live, push_orders_dry_run, push_orders_live
from src.ingestion.external_sources import generate_external_sources
from src.ingestion.fetch_shopify import fetch_shopify_orders
from src.transform.models import build_analytical_marts
from src.export.r2_sync import upload_marts_to_r2

logger = logging.getLogger(__name__)


def load_simulated_orders(filepath: str = "data/raw/simulated_orders.json") -> list[dict[str, Any]]:
    """Load cached simulated order payloads from local JSON."""
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def build_parser() -> argparse.ArgumentParser:
    """Construct command-line argument parser with pipeline subcommands."""
    parser = argparse.ArgumentParser(description="E-Commerce Analytics Pipeline CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    seed_parser = subparsers.add_parser("seed", help="Generate and push synthetic orders")
    seed_parser.add_argument("--orders", type=int, default=100, help="Number of orders to generate")
    seed_parser.add_argument("--days", type=int, default=None, help="History window in days for stream simulation")
    seed_parser.add_argument("--daily", action="store_true", help="Generate a single-day order batch (3-8 orders)")
    seed_parser.add_argument("--resume", action="store_true", help="Resume from data/raw/simulated_orders.json skipping existing orders in Shopify")
    seed_parser.add_argument("--replace", action="store_true", help="Delete existing Shopify store orders before pushing fresh simulated orders")
    seed_parser.add_argument("--dry-run", action="store_true", help="Save locally without sending to API")
    seed_parser.add_argument("--live", action="store_true", help="Push directly to live Shopify store")

    subparsers.add_parser("ingest", help="Extract raw orders from Shopify API")
    subparsers.add_parser("transform", help="Build DuckDB marts and export Parquet")
    subparsers.add_parser("export", help="Upload Parquet marts to Cloudflare R2")

    run_all_parser = subparsers.add_parser("run-all", help="Execute complete pipeline: ingest -> transform -> export")
    run_all_parser.add_argument("--seed-daily", action="store_true", help="Generate daily orders before ingestion")
    run_all_parser.add_argument("--live", action="store_true", help="Push daily seed live to Shopify store")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Execute pipeline subcommands based on CLI arguments."""
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    parser = build_parser()
    args = parser.parse_args(argv)

    shop = os.getenv("SHOPIFY_SHOP_NAME", "")
    token = os.getenv("SHOPIFY_ACCESS_TOKEN", "")
    version = os.getenv("SHOPIFY_API_VERSION", "2024-07")

    if args.command == "seed":
        if args.resume:
            simulated_file = "data/raw/simulated_orders.json"
            if not os.path.exists(simulated_file):
                raise FileNotFoundError(f"{simulated_file} not found. Generate orders first.")
            saved_orders = load_simulated_orders(simulated_file)
            print(f"Checking existing live orders in {shop}...")
            existing_orders = fetch_shopify_orders(shop, token, version)
            offset = len(existing_orders)
            print(f"Found {offset} orders already in Shopify. Resuming remaining {len(saved_orders) - offset} orders...")
            orders = saved_orders[offset:]
        else:
            print(f"Fetching catalog from shop: {shop}...")
            catalog = fetch_catalog(shop, token, version)
            if args.daily:
                print(f"Found {len(catalog)} variants. Simulating daily order increment...")
                orders = simulate_daily_orders(catalog, num_orders=args.orders if args.orders != 100 else None, seed=None)
            else:
                print(f"Found {len(catalog)} variants. Simulating order stream...")
                sim_kwargs: dict[str, Any] = {"target_orders": args.orders, "seed": 42}
                if args.days is not None:
                    sim_kwargs["days_history"] = args.days
                orders = simulate_order_stream(catalog, **sim_kwargs)

        if args.dry_run or not args.live:
            count = push_orders_dry_run(orders)
            print(f"Dry-run complete: {count} orders saved to data/raw/simulated_orders.json")
        else:
            if getattr(args, "replace", False):
                existing = fetch_shopify_orders(shop, token, version)
                existing_ids = [o["id"] for o in existing if o.get("id") is not None]
                print(f"Deleting {len(existing_ids)} existing orders from Shopify store...")
                deleted = delete_orders_live(existing_ids, shop, token, version)
                print(f"Deleted {deleted} existing orders.")
            print(f"Pushing {len(orders)} orders to live Shopify store...")
            count = push_orders_live(orders, shop, token, version)
            print(f"Live seed complete: {count} orders created in Shopify.")

    elif args.command == "ingest":
        print(f"Ingesting orders from {shop}...")
        orders = fetch_shopify_orders(shop, token, version)
        if os.path.exists("data/raw/shopify_orders.json"):
            generate_external_sources("data/raw/shopify_orders.json")
        print(f"Ingestion complete: {len(orders)} orders saved to data/raw/shopify_orders.json")

    elif args.command == "transform":
        print("Transforming raw data into DuckDB dimensional marts...")
        metrics = build_analytical_marts()
        print(f"Transform complete: {metrics['total_orders']} orders processed into data/marts/")

    elif args.command == "export":
        print("Uploading Parquet marts to Cloudflare R2...")
        uploaded = upload_marts_to_r2()
        print(f"Export complete: Uploaded {len(uploaded)} files: {uploaded}")

    elif args.command == "run-all":
        if getattr(args, "seed_daily", False):
            print(f"Fetching catalog from shop: {shop}...")
            catalog = fetch_catalog(shop, token, version)
            orders = simulate_daily_orders(catalog, seed=None)
            if getattr(args, "live", False):
                print(f"Pushing {len(orders)} daily orders to live Shopify store...")
                count = push_orders_live(orders, shop, token, version)
                print(f"Pushed {count} orders.")
            else:
                push_orders_dry_run(orders)

        print("Starting full pipeline run...")
        orders = fetch_shopify_orders(shop, token, version)
        if os.path.exists("data/raw/shopify_orders.json"):
            generate_external_sources("data/raw/shopify_orders.json")
        print(f"Ingested {len(orders)} orders.")
        metrics = build_analytical_marts()
        print(f"Transformed {metrics['total_orders']} orders.")
        uploaded = upload_marts_to_r2()
        print(f"Uploaded {len(uploaded)} files to Cloudflare R2.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
