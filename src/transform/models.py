"""DuckDB analytical transformation models and dimensional marts."""

import os
from typing import Any
import duckdb


PSEUDONYM_FIRST_NAMES = [
    "James", "Emma", "Liam", "Olivia", "Noah", "Ava", "William", "Sophia",
    "Lucas", "Mia", "Benjamin", "Amelia", "Henry", "Harper", "Alexander",
    "Evelyn", "Daniel", "Chloe", "Matthew", "Grace",
]

PSEUDONYM_LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Miller", "Davis",
    "Wilson", "Anderson", "Taylor", "Thomas", "Moore", "Jackson", "Martin",
    "Lee", "Harris", "Clark", "Lewis", "Robinson", "Walker",
]

PSEUDONYM_DOMAINS = ["gmail.com", "outlook.com", "yahoo.com", "icloud.com"]


MASKED_EMAIL_SQL = """
CASE
    WHEN customer_email IS NOT NULL AND position('@' IN customer_email) > 1 THEN
        substr(customer_email, 1, 1) || '***@' || split_part(customer_email, '@', 2)
    ELSE '***'
END
""".strip()


def build_analytical_marts(
    raw_json_path: str = "data/raw/shopify_orders.json",
    output_dir: str = "data/marts",
) -> dict[str, Any]:
    """Transform raw Shopify orders JSON into tiered Kimball Parquet marts.

    Exports three governance tiers under output_dir:
    - shared/: pre-aggregated commercial and cohort retention marts
    - analyst/: row-level fact and customer tables with masked emails
    - admin/: full unmasked fact and customer tables

    Args:
        raw_json_path: Path to the cached raw Shopify orders JSON file.
        output_dir: Root directory to save tiered Parquet subdirectories.

    Returns:
        Summary metrics dictionary including total_orders count.
    """
    shared_dir = os.path.join(output_dir, "shared")
    analyst_dir = os.path.join(output_dir, "analyst")
    admin_dir = os.path.join(output_dir, "admin")
    for tier_dir in (shared_dir, analyst_dir, admin_dir):
        os.makedirs(tier_dir, exist_ok=True)

    con = duckdb.connect(database=":memory:")

    try:
        con.execute(f"""
            CREATE OR REPLACE TEMPORARY TABLE name_lookup AS
            SELECT
                {PSEUDONYM_FIRST_NAMES} AS first_names,
                {PSEUDONYM_LAST_NAMES} AS last_names,
                {PSEUDONYM_DOMAINS} AS domains;
        """)

        con.execute(f"""
            CREATE OR REPLACE TABLE stg_orders AS
            WITH raw_orders AS (
                SELECT
                    id AS order_id,
                    CAST(COALESCE(processed_at, created_at) AS TIMESTAMPTZ) AS order_timestamp,
                    strftime(CAST(COALESCE(processed_at, created_at) AS TIMESTAMPTZ), '%Y-%m') AS order_month,
                    CAST(total_price AS DOUBLE) AS total_amount,
                    financial_status,
                    CAST(json_extract(customer, '$.id') AS BIGINT) AS customer_id,
                    COALESCE(
                        email,
                        json_extract_string(customer, '$.email')
                    ) AS raw_email
                FROM read_json(
                    '{raw_json_path}',
                    columns={{
                        'id': 'BIGINT',
                        'created_at': 'VARCHAR',
                        'processed_at': 'VARCHAR',
                        'total_price': 'VARCHAR',
                        'financial_status': 'VARCHAR',
                        'email': 'VARCHAR',
                        'customer': 'JSON'
                    }}
                )
                WHERE id IS NOT NULL
            )
            SELECT
                o.order_id,
                o.order_timestamp,
                o.order_month,
                o.total_amount,
                o.financial_status,
                o.customer_id,
                CASE
                    WHEN o.raw_email IS NOT NULL AND length(trim(o.raw_email)) > 0 THEN o.raw_email
                    WHEN o.customer_id IS NOT NULL THEN
                        lower(list_element(n.first_names, CAST(1 + abs(hash(o.customer_id)) % len(n.first_names) AS BIGINT))) || '.' ||
                        lower(list_element(n.last_names, CAST(1 + abs(hash(o.customer_id) // 100) % len(n.last_names) AS BIGINT))) ||
                        (10 + abs(hash(o.customer_id) // 10000) % 90)::VARCHAR || '@' ||
                        list_element(n.domains, CAST(1 + abs(hash(o.customer_id) // 1000) % len(n.domains) AS BIGINT))
                    ELSE 'guest.' || (1000 + abs(hash(o.order_id)) % 9000)::VARCHAR || '@gmail.com'
                END AS customer_email
            FROM raw_orders o
            CROSS JOIN name_lookup n;
        """)

        # Admin tier: full unmasked fct_orders and dim_customers
        con.execute(f"""
            COPY (
                SELECT
                    order_id,
                    order_timestamp,
                    order_month,
                    customer_id,
                    customer_email,
                    total_amount,
                    financial_status,
                    CASE WHEN financial_status = 'paid' THEN total_amount ELSE 0.0 END AS net_revenue
                FROM stg_orders
                ORDER BY order_timestamp
            ) TO '{admin_dir}/fct_orders.parquet' (FORMAT PARQUET);
        """)

        con.execute(f"""
            COPY (
                SELECT
                    customer_id,
                    customer_email,
                    MIN(order_timestamp) AS first_order_date,
                    strftime(MIN(order_timestamp), '%Y-%m') AS acquisition_cohort,
                    MAX(order_timestamp) AS last_order_date,
                    COUNT(order_id) AS lifetime_orders,
                    SUM(CASE WHEN financial_status = 'paid' THEN total_amount ELSE 0.0 END) AS lifetime_spend
                FROM stg_orders
                GROUP BY customer_id, customer_email
            ) TO '{admin_dir}/dim_customers.parquet' (FORMAT PARQUET);
        """)

        # Analyst tier: masked emails with stable customer_id keys
        con.execute(f"""
            COPY (
                SELECT
                    order_id,
                    order_timestamp,
                    order_month,
                    customer_id,
                    {MASKED_EMAIL_SQL} AS customer_email,
                    total_amount,
                    financial_status,
                    CASE WHEN financial_status = 'paid' THEN total_amount ELSE 0.0 END AS net_revenue
                FROM stg_orders
                ORDER BY order_timestamp
            ) TO '{analyst_dir}/fct_orders.parquet' (FORMAT PARQUET);
        """)

        con.execute(f"""
            COPY (
                SELECT
                    customer_id,
                    {MASKED_EMAIL_SQL} AS customer_email,
                    MIN(order_timestamp) AS first_order_date,
                    strftime(MIN(order_timestamp), '%Y-%m') AS acquisition_cohort,
                    MAX(order_timestamp) AS last_order_date,
                    COUNT(order_id) AS lifetime_orders,
                    SUM(CASE WHEN financial_status = 'paid' THEN total_amount ELSE 0.0 END) AS lifetime_spend
                FROM stg_orders
                GROUP BY customer_id, customer_email
            ) TO '{analyst_dir}/dim_customers.parquet' (FORMAT PARQUET);
        """)

        # Shared tier: aggregated marts accessible across viewer, analyst, and admin
        con.execute(f"""
            COPY (
                WITH customer_first_order AS (
                    SELECT
                        customer_id,
                        strftime(MIN(order_timestamp), '%Y-%m') AS cohort_month
                    FROM stg_orders
                    GROUP BY customer_id
                ),
                order_activities AS (
                    SELECT DISTINCT
                        o.customer_id,
                        c.cohort_month,
                        (DATE_DIFF('month', CAST(c.cohort_month || '-01' AS DATE), CAST(o.order_month || '-01' AS DATE))) AS month_number
                    FROM stg_orders o
                    JOIN customer_first_order c ON o.customer_id = c.customer_id
                    WHERE o.financial_status = 'paid'
                ),
                cohort_sizes AS (
                    SELECT cohort_month, COUNT(DISTINCT customer_id) AS cohort_size
                    FROM customer_first_order
                    GROUP BY cohort_month
                )
                SELECT
                    a.cohort_month,
                    s.cohort_size,
                    a.month_number,
                    COUNT(DISTINCT a.customer_id) AS active_customers,
                    ROUND(COUNT(DISTINCT a.customer_id)::DOUBLE / s.cohort_size, 4) AS retention_rate
                FROM order_activities a
                JOIN cohort_sizes s ON a.cohort_month = s.cohort_month
                GROUP BY a.cohort_month, s.cohort_size, a.month_number
                ORDER BY a.cohort_month, a.month_number
            ) TO '{shared_dir}/mart_cohort_retention.parquet' (FORMAT PARQUET);
        """)

        con.execute(f"""
            COPY (
                SELECT
                    CAST(order_timestamp AS DATE) AS order_date,
                    COUNT(order_id) AS total_orders,
                    SUM(CASE WHEN financial_status = 'paid' THEN 1 ELSE 0 END) AS paid_orders,
                    SUM(CASE WHEN financial_status = 'refunded' THEN 1 ELSE 0 END) AS refunded_orders,
                    ROUND(SUM(CASE WHEN financial_status = 'paid' THEN total_amount ELSE 0.0 END), 2) AS gross_revenue,
                    ROUND(AVG(CASE WHEN financial_status = 'paid' THEN total_amount ELSE NULL END), 2) AS average_order_value
                FROM stg_orders
                GROUP BY CAST(order_timestamp AS DATE)
                ORDER BY order_date
            ) TO '{shared_dir}/mart_commercial_overview.parquet' (FORMAT PARQUET);
        """)

        total_orders = con.execute("SELECT COUNT(*) FROM stg_orders").fetchone()[0]
    finally:
        con.close()

    return {"total_orders": total_orders}
