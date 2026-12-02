"""Deterministic upstream generators for COGS, Ad Spend, and Web Funnel telemetry.

Produces external source JSON files alongside Shopify orders so DuckDB marts
can join unit costs, paid media spend, and storefront funnel traffic without
modifying Shopify order payloads.
"""

from collections import defaultdict
import datetime
import hashlib
import json
import os
from typing import Any
import numpy as np


AD_CHANNELS: list[tuple[str, float, float, float]] = [
    # (channel, spend_share, cpm_usd, ctr_pct)
    ("Meta Ads", 0.40, 14.5, 1.45),
    ("Google Search", 0.25, 28.0, 3.80),
    ("Google Shopping", 0.20, 18.5, 2.15),
    ("TikTok Ads", 0.15, 9.5, 1.15),
]


def _stable_seed(*parts: Any) -> int:
    digest = hashlib.sha256(":".join(str(p) for p in parts).encode("utf-8")).hexdigest()
    return int(digest[:16], 16)


def _extract_order_date(order: dict[str, Any]) -> str | None:
    """Extract the UTC calendar date (YYYY-MM-DD) matching DuckDB TIMESTAMPTZ->DATE."""
    raw_ts = order.get("processed_at") or order.get("created_at")
    if not raw_ts:
        return None
    text = str(raw_ts).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.datetime.fromisoformat(text)
    except ValueError:
        return text[:10]
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc).date().isoformat()


def _write_json(path: str, payload: list[dict[str, Any]]) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)


def build_product_cogs(orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Derive deterministic per-product unit costs (COGS) from observed line items."""
    price_samples: dict[int, list[float]] = defaultdict(list)
    titles: dict[int, str] = {}

    for order in orders:
        for item in order.get("line_items") or []:
            pid = item.get("product_id") or item.get("id")
            if pid is None:
                continue
            try:
                pid_int = int(pid)
                price = float(item.get("price") or 0.0)
            except (TypeError, ValueError):
                continue
            if price > 0:
                price_samples[pid_int].append(price)
            title = (item.get("title") or "").strip()
            if title and pid_int not in titles:
                titles[pid_int] = title

    records: list[dict[str, Any]] = []
    for pid_int in sorted(price_samples.keys()):
        avg_price = float(np.mean(price_samples[pid_int]))
        rng = np.random.default_rng(_stable_seed("cogs", pid_int))
        # Apparel and winter hardware typical COGS ratio: 34% to 48% of retail price
        cost_ratio = round(float(rng.uniform(0.34, 0.48)), 4)
        unit_cost = round(avg_price * cost_ratio, 2)
        records.append({
            "product_id": pid_int,
            "product_title": titles.get(pid_int, "Unknown Product"),
            "unit_cost": unit_cost,
            "cost_ratio": cost_ratio,
            "currency": "USD",
        })
    return records


def build_ad_spend_daily(orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Generate daily paid marketing spend by channel aligned to order dates."""
    daily_revenue: dict[str, float] = defaultdict(float)
    all_dates: set[str] = set()

    for order in orders:
        day = _extract_order_date(order)
        if not day:
            continue
        all_dates.add(day)
        if order.get("financial_status") == "paid":
            try:
                daily_revenue[day] += float(order.get("total_price") or 0.0)
            except (TypeError, ValueError):
                pass

    records: list[dict[str, Any]] = []
    for day in sorted(all_dates):
        rng = np.random.default_rng(_stable_seed("ad_spend", day))
        rev = daily_revenue.get(day, 0.0)
        # Blended target ROAS ~ 3.2x - 4.8x on revenue days; baseline floor on $0 days
        target_roas = float(rng.uniform(3.2, 4.8))
        total_spend = max(25.0, rev / target_roas) if rev > 0 else float(rng.uniform(25.0, 55.0))

        # Slight daily channel mix jitter normalized back to 1.0
        raw_shares = np.array([c[1] * float(rng.uniform(0.88, 1.12)) for c in AD_CHANNELS])
        shares = raw_shares / raw_shares.sum()

        for (channel, _, base_cpm, base_ctr), share in zip(AD_CHANNELS, shares):
            spend = round(total_spend * float(share), 2)
            cpm = base_cpm * float(rng.uniform(0.90, 1.12))
            ctr_pct = base_ctr * float(rng.uniform(0.88, 1.14))
            impressions = max(100, int(round((spend / cpm) * 1000.0)))
            clicks = max(1, int(round(impressions * (ctr_pct / 100.0))))
            records.append({
                "date": day,
                "channel": channel,
                "spend": spend,
                "impressions": impressions,
                "clicks": clicks,
            })
    return records


def build_web_funnel_daily(orders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Generate daily storefront funnel telemetry (sessions -> views -> ATC -> checkouts)."""
    daily_orders: dict[str, int] = defaultdict(int)
    for order in orders:
        day = _extract_order_date(order)
        if day:
            daily_orders[day] += 1

    records: list[dict[str, Any]] = []
    for day in sorted(daily_orders.keys()):
        order_cnt = daily_orders[day]
        rng = np.random.default_rng(_stable_seed("funnel", day))

        checkout_to_order = float(rng.uniform(0.56, 0.72))
        atc_to_checkout = float(rng.uniform(0.44, 0.58))
        view_to_atc = float(rng.uniform(0.16, 0.24))
        session_to_view = float(rng.uniform(0.48, 0.64))

        checkouts = max(order_cnt, int(round(order_cnt / checkout_to_order)))
        add_to_carts = max(checkouts, int(round(checkouts / atc_to_checkout)))
        product_views = max(add_to_carts, int(round(add_to_carts / view_to_atc)))
        sessions = max(product_views, int(round(product_views / session_to_view)))

        records.append({
            "date": day,
            "sessions": sessions,
            "product_views": product_views,
            "add_to_carts": add_to_carts,
            "checkouts_initiated": checkouts,
        })
    return records


def generate_external_sources(
    raw_orders_path: str = "data/raw/shopify_orders.json",
    cogs_path: str | None = None,
    ad_spend_path: str | None = None,
    funnel_path: str | None = None,
) -> dict[str, str]:
    """Generate COGS, daily ad spend, and web funnel JSON files alongside raw Shopify orders."""
    raw_dir = os.path.dirname(raw_orders_path) or "."
    resolved_cogs = cogs_path or os.path.join(raw_dir, "product_cogs.json")
    resolved_ads = ad_spend_path or os.path.join(raw_dir, "ad_spend_daily.json")
    resolved_funnel = funnel_path or os.path.join(raw_dir, "web_funnel_daily.json")

    with open(raw_orders_path, "r", encoding="utf-8") as f:
        orders = json.load(f)

    _write_json(resolved_cogs, build_product_cogs(orders))
    _write_json(resolved_ads, build_ad_spend_daily(orders))
    _write_json(resolved_funnel, build_web_funnel_daily(orders))

    return {
        "cogs_path": resolved_cogs,
        "ad_spend_path": resolved_ads,
        "funnel_path": resolved_funnel,
    }


def ensure_external_sources(
    raw_orders_path: str = "data/raw/shopify_orders.json",
    cogs_path: str | None = None,
    ad_spend_path: str | None = None,
    funnel_path: str | None = None,
) -> dict[str, str]:
    """Ensure external source JSON files exist on disk, generating any missing ones."""
    raw_dir = os.path.dirname(raw_orders_path) or "."
    resolved_cogs = cogs_path or os.path.join(raw_dir, "product_cogs.json")
    resolved_ads = ad_spend_path or os.path.join(raw_dir, "ad_spend_daily.json")
    resolved_funnel = funnel_path or os.path.join(raw_dir, "web_funnel_daily.json")

    if not (
        os.path.exists(resolved_cogs)
        and os.path.exists(resolved_ads)
        and os.path.exists(resolved_funnel)
    ):
        return generate_external_sources(
            raw_orders_path=raw_orders_path,
            cogs_path=resolved_cogs,
            ad_spend_path=resolved_ads,
            funnel_path=resolved_funnel,
        )

    return {
        "cogs_path": resolved_cogs,
        "ad_spend_path": resolved_ads,
        "funnel_path": resolved_funnel,
    }
