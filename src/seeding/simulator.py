import datetime
from typing import Any
from zoneinfo import ZoneInfo
from faker import Faker
import numpy as np

RETAIL_TZ = ZoneInfo("America/New_York")

EMAIL_DOMAINS = [
    "gmail.com",
    "yahoo.com",
    "outlook.com",
    "icloud.com",
    "proton.me",
    "hotmail.com",
]

# Weighted US state distribution for a US snowboard store:
# Mountain and snow-belt states account for ~72% of demand; other states represent destination buyers.
US_STATE_WEIGHTS: list[tuple[str, str, float]] = [
    ("Colorado", "CO", 12.0),
    ("Utah", "UT", 9.0),
    ("California", "CA", 8.5),
    ("Washington", "WA", 7.5),
    ("New York", "NY", 6.5),
    ("Oregon", "OR", 4.5),
    ("Vermont", "VT", 4.0),
    ("Montana", "MT", 3.5),
    ("Wyoming", "WY", 3.0),
    ("Idaho", "ID", 3.0),
    ("Michigan", "MI", 3.0),
    ("Minnesota", "MN", 2.8),
    ("New Hampshire", "NH", 2.5),
    ("Maine", "ME", 2.0),
    ("Nevada", "NV", 2.0),
    ("Alaska", "AK", 1.5),
    ("Massachusetts", "MA", 2.2),
    ("Pennsylvania", "PA", 2.2),
    ("Wisconsin", "WI", 2.0),
    ("New Jersey", "NJ", 1.8),
    ("Illinois", "IL", 1.8),
    ("Texas", "TX", 1.6),
    ("Virginia", "VA", 1.2),
    ("Connecticut", "CT", 1.1),
    ("North Carolina", "NC", 1.0),
    ("Arizona", "AZ", 1.0),
    ("Florida", "FL", 0.9),
    ("Ohio", "OH", 0.9),
    ("Georgia", "GA", 0.7),
    ("Maryland", "MD", 0.7),
    ("Indiana", "IN", 0.6),
    ("Missouri", "MO", 0.6),
    ("Tennessee", "TN", 0.6),
    ("New Mexico", "NM", 0.8),
    ("Iowa", "IA", 0.4),
    ("Kansas", "KS", 0.3),
    ("Kentucky", "KY", 0.3),
    ("Nebraska", "NE", 0.3),
    ("North Dakota", "ND", 0.4),
    ("South Dakota", "SD", 0.4),
    ("Rhode Island", "RI", 0.4),
    ("Delaware", "DE", 0.3),
    ("West Virginia", "WV", 0.4),
    ("South Carolina", "SC", 0.3),
    ("Alabama", "AL", 0.2),
    ("Arkansas", "AR", 0.2),
    ("Louisiana", "LA", 0.2),
    ("Mississippi", "MS", 0.2),
    ("Oklahoma", "OK", 0.2),
    ("Hawaii", "HI", 0.1),
]

MONTH_SEASONALITY_WEIGHTS: dict[int, float] = {
    1: 2.0,
    2: 1.7,
    3: 1.3,
    4: 0.7,
    5: 0.35,
    6: 0.25,
    7: 0.25,
    8: 0.40,
    9: 0.65,
    10: 1.05,
    11: 1.65,
    12: 2.25,
}

# Mon=0 .. Sun=6: stronger late-week and weekend conversion
DAY_OF_WEEK_WEIGHTS = np.array([0.85, 0.85, 0.95, 1.05, 1.25, 1.45, 1.35], dtype=float)

# 24-hour US Eastern retail weights: quiet overnight, steady afternoon, peak evening (18:00-21:59)
HOUR_OF_DAY_WEIGHTS = np.array(
    [
        0.20, 0.15, 0.12, 0.10, 0.12, 0.18,  # 00-05 (Night)
        0.30, 0.45, 0.65, 0.85, 0.95, 1.05,  # 06-11 (Morning)
        1.15, 1.20, 1.25, 1.30, 1.35, 1.45,  # 12-17 (Afternoon)
        1.65, 1.85, 1.95, 1.75, 1.25, 0.70,  # 18-23 (Evening)
    ],
    dtype=float,
)
HOUR_PROBS = HOUR_OF_DAY_WEIGHTS / HOUR_OF_DAY_WEIGHTS.sum()

_STATE_NAMES = [s[0] for s in US_STATE_WEIGHTS]
_STATE_CODES = [s[1] for s in US_STATE_WEIGHTS]
_STATE_PROBS = np.array([s[2] for s in US_STATE_WEIGHTS], dtype=float)
_STATE_PROBS = _STATE_PROBS / _STATE_PROBS.sum()


def _sample_weighted_state(rng: np.random.Generator) -> tuple[str, str]:
    idx = int(rng.choice(len(US_STATE_WEIGHTS), p=_STATE_PROBS))
    return _STATE_NAMES[idx], _STATE_CODES[idx]


def _sample_transit_days(rng: np.random.Generator) -> int:
    return int(np.clip(rng.gamma(shape=3.0, scale=1.2), 2, 12))


def _sample_order_timestamp_for_day(
    rng: np.random.Generator,
    local_day: datetime.date,
    min_dt: datetime.datetime | None = None,
    max_dt: datetime.datetime | None = None,
) -> datetime.datetime:
    hour = int(rng.choice(24, p=HOUR_PROBS))
    minute = int(rng.integers(0, 60))
    second = int(rng.integers(0, 60))
    dt = datetime.datetime(
        local_day.year,
        local_day.month,
        local_day.day,
        hour,
        minute,
        second,
        tzinfo=RETAIL_TZ,
    )
    if min_dt is not None and dt < min_dt:
        dt = min_dt
    if max_dt is not None and dt > max_dt:
        dt = max_dt
    return dt


def _sample_seasonal_datetime(
    rng: np.random.Generator,
    start_dt: datetime.datetime,
    end_dt: datetime.datetime,
) -> datetime.datetime:
    start_local = start_dt.astimezone(RETAIL_TZ)
    end_local = end_dt.astimezone(RETAIL_TZ)
    total_days = max(1, (end_local.date() - start_local.date()).days + 1)
    day_candidates = [start_local.date() + datetime.timedelta(days=offset) for offset in range(total_days)]
    weights = np.array(
        [
            MONTH_SEASONALITY_WEIGHTS[d.month] * DAY_OF_WEEK_WEIGHTS[d.weekday()]
            for d in day_candidates
        ],
        dtype=float,
    )
    probs = weights / weights.sum()
    chosen_idx = int(rng.choice(len(day_candidates), p=probs))
    return _sample_order_timestamp_for_day(
        rng,
        day_candidates[chosen_idx],
        min_dt=start_local,
        max_dt=end_local,
    )


def generate_customer_profiles(num_customers: int = 100, seed: int = 42) -> list[dict[str, Any]]:
    """
    Generate synthetic customer profiles with realistic demographics and behavioral segments.
    """
    rng = np.random.default_rng(seed)
    fake = Faker("en_US")
    Faker.seed(seed)
    customers = []

    # Segment weights: 10% VIP, 30% Regular, 60% One-Time
    segment_choices = rng.choice(
        ["vip", "regular", "one_time"],
        size=num_customers,
        p=[0.10, 0.30, 0.60],
    )

    for i in range(num_customers):
        fn = fake.first_name()
        ln = fake.last_name()
        domain = str(rng.choice(EMAIL_DOMAINS))
        cust_id = 1000 + i
        clean_fn = "".join(c for c in fn if c.isalnum()).lower()
        clean_ln = "".join(c for c in ln if c.isalnum()).lower()
        email = f"{clean_fn}.{clean_ln}{rng.integers(10, 999)}@{domain}"

        street = fake.street_address()
        city = fake.city()
        state, state_code = _sample_weighted_state(rng)
        postcode = fake.postcode()

        customers.append({
            "customer_id": cust_id,
            "first_name": fn,
            "last_name": ln,
            "email": email,
            "segment": str(segment_choices[i]),
            "shipping_address": {
                "first_name": fn,
                "last_name": ln,
                "address1": street,
                "city": city,
                "province": state,
                "province_code": state_code,
                "country": "United States",
                "zip": postcode,
            },
        })
    return customers


def simulate_order_stream(
    variants: list[dict[str, Any]],
    num_customers: int = 100,
    target_orders: int = 400,
    days_history: int = 365,
    seed: int = 42,
    reference_now: datetime.datetime | None = None,
) -> list[dict[str, Any]]:
    """
    Simulate an e-commerce order stream using probabilistic distributions.

    Statistical distributions applied:
    - Customer segments: Discrete categorical (10% VIP, 30% Regular, 60% One-Time)
    - Product popularity: Zipfian distribution (s=1.3)
    - Basket size: Zero-truncated Poisson distribution (lam=1.2, min 1, max 4)
    - Repurchase interval: Segmented exponential distribution (14d VIP, 28d Regular)
    - Fulfillment transit time: Gamma distribution (shape=3.0, scale=1.2, min 2, max 12 days)
    - Financial status: Bernoulli trials (8% refunded, 4% partially refunded, 88% paid)
    """
    if not variants:
        return []

    rng = np.random.default_rng(seed)
    customers = generate_customer_profiles(num_customers, seed=seed)

    # Zipfian product popularity distribution
    num_variants = len(variants)
    ranks = np.arange(1, num_variants + 1)
    zipf_weights = 1.0 / (ranks ** 1.3)
    product_probs = zipf_weights / zipf_weights.sum()

    now = reference_now if reference_now is not None else datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    now_local = now.astimezone(RETAIL_TZ)
    start_local = now_local - datetime.timedelta(days=days_history)

    orders = []

    # Assign order frequencies based on segment
    for cust in customers:
        segment = cust["segment"]
        if segment == "vip":
            order_count = int(rng.integers(4, 9))
        elif segment == "regular":
            order_count = int(rng.integers(2, 4))
        else:
            order_count = 1

        # Initial purchase date weighted by snowboard winter seasonality & day of week
        current_order_date = _sample_seasonal_datetime(rng, start_local, now_local)

        for _ in range(order_count):
            if current_order_date > now_local:
                break

            # Basket size: zero-truncated poisson (min 1, max 4)
            basket_size = int(np.clip(rng.poisson(lam=1.2) + 1, 1, 4))
            chosen_indices = rng.choice(num_variants, size=basket_size, p=product_probs)

            line_items = []
            order_subtotal = 0.0
            for idx in chosen_indices:
                variant = variants[int(idx)]
                qty = int(rng.choice([1, 2, 3], p=[0.75, 0.20, 0.05]))
                item_price = float(variant["price"])
                order_subtotal += item_price * qty
                line_items.append({
                    "variant_id": variant["variant_id"],
                    "quantity": qty,
                    "price": str(item_price),
                })

            # Financial and refund statuses
            refund_roll = float(rng.random())
            if refund_roll < 0.08:
                financial_status = "refunded"
            elif refund_roll < 0.12:
                financial_status = "partially_refunded"
            else:
                financial_status = "paid"

            # Shipping and fulfillment latency
            transit_days = _sample_transit_days(rng)
            is_fulfilled = (now_local - current_order_date).days > transit_days

            order_payload = {
                "order": {
                    "email": cust["email"],
                    "created_at": current_order_date.isoformat(),
                    "processed_at": current_order_date.isoformat(),
                    "financial_status": financial_status,
                    "fulfillment_status": "fulfilled" if is_fulfilled else None,
                    "customer": {
                        "first_name": cust["first_name"],
                        "last_name": cust["last_name"],
                        "email": cust["email"],
                    },
                    "billing_address": cust["shipping_address"],
                    "shipping_address": cust["shipping_address"],
                    "line_items": line_items,
                    "tags": f"segment_{segment}, transit_days_{transit_days}",
                    "test": True,
                    "transactions": [
                        {
                            "kind": "sale",
                            "status": "success",
                            "amount": str(round(order_subtotal, 2)),
                        }
                    ],
                }
            }
            orders.append(order_payload)

            # Next repurchase interval: exponential distribution
            # VIP customers demonstrate higher purchase velocity (scale=14.0d vs 28.0d)
            gap_scale = 14.0 if segment == "vip" else 28.0
            repurchase_gap_days = max(1, int(round(float(rng.exponential(scale=gap_scale)))))
            next_day = (current_order_date + datetime.timedelta(days=repurchase_gap_days)).date()
            current_order_date = _sample_order_timestamp_for_day(
                rng,
                next_day,
                max_dt=now_local,
            )

    # Sort orders chronologically
    orders.sort(key=lambda o: o["order"]["created_at"])
    return orders


def simulate_daily_orders(
    variants: list[dict[str, Any]],
    num_orders: int | None = None,
    seed: int | None = None,
    reference_now: datetime.datetime | None = None,
) -> list[dict[str, Any]]:
    """
    Simulate an incremental batch of e-commerce orders for a single day.

    Models a daily arrival process using a Poisson distribution (lambda=4 orders/day).
    Generates realistic basket sizes, Zipfian catalog selection, and timestamps distributed
    over the current 24-hour cycle.
    """
    if not variants:
        return []

    rng = np.random.default_rng(seed)
    now = reference_now if reference_now is not None else datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    now_local = now.astimezone(RETAIL_TZ)
    window_start_local = now_local - datetime.timedelta(hours=24)

    if num_orders is None:
        num_orders = int(np.clip(rng.poisson(lam=4), 1, 8))

    fake = Faker("en_US")
    if seed is not None:
        Faker.seed(seed)

    # Product popularity
    num_variants = len(variants)
    ranks = np.arange(1, num_variants + 1)
    zipf_weights = 1.0 / (ranks ** 1.3)
    product_probs = zipf_weights / zipf_weights.sum()

    orders = []
    for _ in range(num_orders):
        # Time distributed over past 24 hours weighted toward US afternoon/evening shopping hours
        order_time = _sample_order_timestamp_for_day(
            rng,
            now_local.date(),
            min_dt=window_start_local,
            max_dt=now_local,
        )

        # Demographics
        fn = fake.first_name()
        ln = fake.last_name()
        domain = str(rng.choice(EMAIL_DOMAINS))
        clean_fn = "".join(c for c in fn if c.isalnum()).lower()
        clean_ln = "".join(c for c in ln if c.isalnum()).lower()
        email = f"{clean_fn}.{clean_ln}{rng.integers(10, 999)}@{domain}"

        street = fake.street_address()
        city = fake.city()
        state, state_code = _sample_weighted_state(rng)
        postcode = fake.postcode()
        address = {
            "first_name": fn,
            "last_name": ln,
            "address1": street,
            "city": city,
            "province": state,
            "province_code": state_code,
            "country": "United States",
            "zip": postcode,
        }

        # Basket size: zero-truncated poisson
        basket_size = int(np.clip(rng.poisson(lam=1.2) + 1, 1, 4))
        chosen_indices = rng.choice(num_variants, size=basket_size, p=product_probs)

        line_items = []
        order_subtotal = 0.0
        for idx in chosen_indices:
            variant = variants[int(idx)]
            qty = int(rng.choice([1, 2, 3], p=[0.75, 0.20, 0.05]))
            item_price = float(variant["price"])
            order_subtotal += item_price * qty
            line_items.append({
                "variant_id": variant["variant_id"],
                "quantity": qty,
                "price": str(item_price),
            })

        refund_roll = float(rng.random())
        if refund_roll < 0.08:
            financial_status = "refunded"
        elif refund_roll < 0.12:
            financial_status = "partially_refunded"
        else:
            financial_status = "paid"

        transit_days = _sample_transit_days(rng)

        orders.append({
            "order": {
                "email": email,
                "created_at": order_time.isoformat(),
                "processed_at": order_time.isoformat(),
                "financial_status": financial_status,
                "fulfillment_status": "fulfilled",
                "customer": {
                    "first_name": fn,
                    "last_name": ln,
                    "email": email,
                },
                "billing_address": address,
                "shipping_address": address,
                "line_items": line_items,
                "tags": f"daily_increment, transit_days_{transit_days}",
                "test": True,
                "transactions": [
                    {
                        "kind": "sale",
                        "status": "success",
                        "amount": str(round(order_subtotal, 2)),
                    }
                ],
            }
        })

    orders.sort(key=lambda o: o["order"]["created_at"])
    return orders
