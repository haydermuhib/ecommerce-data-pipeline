import datetime
from typing import Any
from faker import Faker
import numpy as np

EMAIL_DOMAINS = [
    "gmail.com",
    "yahoo.com",
    "outlook.com",
    "icloud.com",
    "proton.me",
    "hotmail.com",
]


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
        state = fake.state()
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
                "country": "United States",
                "zip": postcode,
            },
        })
    return customers


def simulate_order_stream(
    variants: list[dict[str, Any]],
    num_customers: int = 100,
    target_orders: int = 400,
    days_history: int = 180,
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
    start_date = now - datetime.timedelta(days=days_history)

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

        # Initial purchase date
        initial_day_offset = float(rng.uniform(0, days_history * 0.7))
        current_order_date = start_date + datetime.timedelta(days=initial_day_offset)

        for _ in range(order_count):
            if current_order_date > now:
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
            transit_days = int(np.clip(rng.gamma(shape=3.0, scale=1.2), 2, 12))
            is_fulfilled = (now - current_order_date).days > transit_days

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
            repurchase_gap_days = float(rng.exponential(scale=gap_scale))
            current_order_date += datetime.timedelta(days=repurchase_gap_days)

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
        # Time distributed over past 24 hours
        hour_offset = float(rng.uniform(0.1, 23.9))
        order_time = now - datetime.timedelta(hours=hour_offset)

        # Demographics
        fn = fake.first_name()
        ln = fake.last_name()
        domain = str(rng.choice(EMAIL_DOMAINS))
        clean_fn = "".join(c for c in fn if c.isalnum()).lower()
        clean_ln = "".join(c for c in ln if c.isalnum()).lower()
        email = f"{clean_fn}.{clean_ln}{rng.integers(10, 999)}@{domain}"

        street = fake.street_address()
        city = fake.city()
        state = fake.state()
        postcode = fake.postcode()
        address = {
            "first_name": fn,
            "last_name": ln,
            "address1": street,
            "city": city,
            "province": state,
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
                "tags": "daily_increment",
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
