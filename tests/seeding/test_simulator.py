import datetime
import sys
from pathlib import Path
import pytest

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.seeding.simulator import (
    RETAIL_TZ,
    generate_customer_profiles,
    simulate_daily_orders,
    simulate_order_stream,
)


@pytest.fixture
def sample_variants():
    return [
        {"product_id": 1, "variant_id": 101, "product_title": "T-Shirt", "variant_title": "M", "price": 25.0},
        {"product_id": 2, "variant_id": 102, "product_title": "Hoodie", "variant_title": "L", "price": 65.0},
        {"product_id": 3, "variant_id": 103, "product_title": "Cap", "variant_title": "OneSize", "price": 20.0},
        {"product_id": 4, "variant_id": 104, "product_title": "Socks", "variant_title": "Pack", "price": 12.0},
    ]


def test_generate_customer_profiles_produces_distinct_segments():
    customers = generate_customer_profiles(num_customers=50, seed=42)
    assert len(customers) == 50
    segments = {c["segment"] for c in customers}
    assert "vip" in segments
    assert "regular" in segments
    assert "one_time" in segments
    assert all("email" in c and "shipping_address" in c for c in customers)


def test_simulate_order_stream_generates_valid_shopify_payloads(sample_variants):
    orders = simulate_order_stream(
        variants=sample_variants,
        num_customers=20,
        target_orders=40,
        days_history=90,
        seed=42,
    )
    assert len(orders) >= 30
    first_order = orders[0]
    assert "order" in first_order
    payload = first_order["order"]
    assert "line_items" in payload
    assert len(payload["line_items"]) >= 1
    assert "customer" in payload
    assert "billing_address" in payload
    assert "shipping_address" in payload
    assert payload["financial_status"] in ("paid", "refunded", "partially_refunded")


def test_simulate_order_stream_sorted_chronologically(sample_variants):
    orders = simulate_order_stream(
        variants=sample_variants,
        num_customers=15,
        target_orders=30,
        days_history=60,
        seed=42,
    )
    dates = [o["order"]["created_at"] for o in orders]
    assert dates == sorted(dates)


def test_simulate_order_stream_reproducible_with_seed(sample_variants):
    fixed_now = datetime.datetime(2026, 11, 28, 0, 0, 0, tzinfo=datetime.timezone.utc)
    orders_1 = simulate_order_stream(
        variants=sample_variants,
        num_customers=10,
        target_orders=20,
        days_history=30,
        seed=123,
        reference_now=fixed_now,
    )
    orders_2 = simulate_order_stream(
        variants=sample_variants,
        num_customers=10,
        target_orders=20,
        days_history=30,
        seed=123,
        reference_now=fixed_now,
    )
    assert len(orders_1) == len(orders_2)
    assert orders_1[0]["order"]["created_at"] == orders_2[0]["order"]["created_at"]
    assert orders_1[0]["order"]["line_items"] == orders_2[0]["order"]["line_items"]
    assert orders_1[0]["order"]["transactions"] == orders_2[0]["order"]["transactions"]


def test_simulate_order_stream_empty_variants():
    orders = simulate_order_stream(
        variants=[],
        num_customers=10,
        target_orders=20,
        days_history=30,
        seed=42,
    )
    assert orders == []


def test_simulate_daily_orders_generates_bounded_orders(sample_variants):
    orders = simulate_daily_orders(sample_variants, num_orders=5, seed=42)
    assert len(orders) == 5
    for o in orders:
        payload = o["order"]
        assert "line_items" in payload
        assert "customer" in payload
        assert "transactions" in payload
        assert payload["tags"].startswith("daily_increment, transit_days_")
        assert len(payload["shipping_address"]["province_code"]) == 2


def test_simulate_daily_orders_poisson_fallback(sample_variants):
    orders = simulate_daily_orders(sample_variants, num_orders=None, seed=42)
    assert 1 <= len(orders) <= 8


def test_simulate_daily_orders_empty_variants():
    assert simulate_daily_orders([]) == []


def test_simulator_weights_snow_states_winter_and_retail_hours(sample_variants):
    fixed_now = datetime.datetime(2026, 12, 2, 18, 0, 0, tzinfo=datetime.timezone.utc)
    orders = simulate_order_stream(
        variants=sample_variants,
        num_customers=150,
        target_orders=300,
        days_history=365,
        seed=42,
        reference_now=fixed_now,
    )
    assert len(orders) >= 200

    snow_codes = {"CO", "UT", "CA", "WA", "NY", "OR", "VT", "MT", "WY", "ID", "MI", "MN", "NH", "ME", "NV", "AK"}
    snow_count = sum(
        1 for o in orders if o["order"]["shipping_address"].get("province_code") in snow_codes
    )
    assert snow_count / len(orders) > 0.55

    winter_months = {11, 12, 1, 2, 3}
    summer_months = {5, 6, 7, 8}
    winter_orders = 0
    summer_orders = 0
    afternoon_evening = 0
    overnight = 0

    for o in orders:
        dt = datetime.datetime.fromisoformat(o["order"]["created_at"]).astimezone(RETAIL_TZ)
        if dt.month in winter_months:
            winter_orders += 1
        elif dt.month in summer_months:
            summer_orders += 1
        if 12 <= dt.hour <= 23:
            afternoon_evening += 1
        elif 0 <= dt.hour <= 5:
            overnight += 1

    assert (winter_orders / 5) > (summer_orders / 4)
    assert afternoon_evening > overnight * 3


def test_simulate_daily_orders_at_0600_utc_spans_trailing_24h():
    variants = [{"variant_id": 1, "price": "50.00"}]
    ref = datetime.datetime(2025, 1, 15, 6, 0, 0, tzinfo=datetime.timezone.utc)
    orders = simulate_daily_orders(variants, num_orders=40, seed=7, reference_now=ref)
    hours = {datetime.datetime.fromisoformat(o["order"]["created_at"]).hour for o in orders}
    assert len(hours) >= 8
    for o in orders:
        ts = datetime.datetime.fromisoformat(o["order"]["created_at"])
        assert (ref - datetime.timedelta(hours=24)) <= ts <= ref

