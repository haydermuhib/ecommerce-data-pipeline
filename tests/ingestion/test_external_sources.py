"""Unit tests for deterministic external source generators (COGS, Ad Spend, Web Funnel)."""

import json
from src.ingestion.external_sources import (
    AD_CHANNELS,
    build_ad_spend_daily,
    build_product_cogs,
    build_web_funnel_daily,
    ensure_external_sources,
)


SAMPLE_ORDERS = [
    {
        "id": 1,
        "created_at": "2025-01-10T18:00:00Z",
        "total_price": "200.00",
        "financial_status": "paid",
        "line_items": [{"product_id": 501, "title": "Alpine Board", "price": "100.00", "quantity": 2}],
    },
    {
        "id": 2,
        "created_at": "2025-01-11T14:00:00Z",
        "total_price": "120.00",
        "financial_status": "paid",
        "line_items": [{"product_id": 502, "title": "Wax Kit", "price": "40.00", "quantity": 3}],
    },
]


def test_build_product_cogs_is_deterministic_and_bounded():
    first = build_product_cogs(SAMPLE_ORDERS)
    second = build_product_cogs(SAMPLE_ORDERS)
    assert first == second
    assert len(first) == 2
    for row in first:
        assert 0.34 <= row["cost_ratio"] <= 0.48
        assert row["unit_cost"] > 0


def test_build_ad_spend_daily_covers_every_order_date_and_channel():
    rows = build_ad_spend_daily(SAMPLE_ORDERS)
    assert len(rows) == 2 * len(AD_CHANNELS)
    dates = {r["date"] for r in rows}
    channels = {r["channel"] for r in rows}
    assert dates == {"2025-01-10", "2025-01-11"}
    assert channels == {c[0] for c in AD_CHANNELS}
    assert all(r["spend"] > 0 and r["impressions"] >= r["clicks"] >= 1 for r in rows)


def test_build_web_funnel_daily_maintains_monotonic_funnel_steps():
    rows = build_web_funnel_daily(SAMPLE_ORDERS)
    assert len(rows) == 2
    for row in rows:
        assert row["sessions"] >= row["product_views"] >= row["add_to_carts"] >= row["checkouts_initiated"] >= 1


def test_ensure_external_sources_creates_missing_files(tmp_path):
    orders_path = tmp_path / "shopify_orders.json"
    orders_path.write_text(json.dumps(SAMPLE_ORDERS), encoding="utf-8")

    paths = ensure_external_sources(str(orders_path))
    assert (tmp_path / "product_cogs.json").exists()
    assert (tmp_path / "ad_spend_daily.json").exists()
    assert (tmp_path / "web_funnel_daily.json").exists()
    assert paths["cogs_path"].endswith("product_cogs.json")


def test_external_sources_convert_offset_timestamps_to_utc_date():
    offset_orders = [
        {
            "id": 10,
            "created_at": "2026-09-14T22:15:00-04:00",
            "total_price": "100.00",
            "financial_status": "paid",
            "line_items": [],
        }
    ]
    ads = build_ad_spend_daily(offset_orders)
    funnel = build_web_funnel_daily(offset_orders)
    assert {r["date"] for r in ads} == {"2026-09-15"}
    assert [r["date"] for r in funnel] == ["2026-09-15"]
