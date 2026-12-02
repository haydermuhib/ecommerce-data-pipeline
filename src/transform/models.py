"""DuckDB analytical transformation models and dimensional marts."""

import os
from typing import Any
import duckdb

from src.transform.config import AnalyticsConfig, load_analytics_config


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
    WHEN s.customer_email IS NOT NULL AND position('@' IN s.customer_email) > 1 THEN
        substr(s.customer_email, 1, 1) || '***@' || split_part(s.customer_email, '@', 2)
    ELSE '***'
END
""".strip()


def build_analytical_marts(
    raw_json_path: str = "data/raw/shopify_orders.json",
    output_dir: str = "data/marts",
    config: AnalyticsConfig | None = None,
) -> dict[str, Any]:
    """Transform raw Shopify orders JSON into tiered Kimball Parquet marts.

    Exports three governance tiers under output_dir:
    - shared/: pre-aggregated commercial, cohort, product, SLA, and regional marts
    - analyst/: row-level fact and customer tables with masked emails
    - admin/: full unmasked fact and customer tables

    Args:
        raw_json_path: Path to the cached raw Shopify orders JSON file.
        output_dir: Root directory to save tiered Parquet subdirectories.
        config: Analytical thresholds and RFM parameters. Loaded from env if omitted.

    Returns:
        Summary metrics dictionary including total_orders count.
    """
    cfg = config or load_analytics_config()
    top_cutoff = max(2, cfg.rfm_quantiles - 1)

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
            CREATE OR REPLACE TEMPORARY TABLE raw_orders_staged AS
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
                ) AS raw_email,
                TRY_CAST(NULLIF(regexp_extract(COALESCE(tags, ''), 'transit_days_(\\d+)', 1), '') AS INTEGER) AS transit_days,
                COALESCE(NULLIF(trim(json_extract_string(shipping_address, '$.province')), ''), 'Unknown') AS province,
                COALESCE(NULLIF(trim(json_extract_string(shipping_address, '$.province_code')), ''), '--') AS province_code,
                COALESCE(line_items, []::JSON[]) AS line_items
            FROM read_json(
                '{raw_json_path}',
                columns={{
                    'id': 'BIGINT',
                    'created_at': 'VARCHAR',
                    'processed_at': 'VARCHAR',
                    'total_price': 'VARCHAR',
                    'financial_status': 'VARCHAR',
                    'email': 'VARCHAR',
                    'tags': 'VARCHAR',
                    'customer': 'JSON',
                    'shipping_address': 'JSON',
                    'line_items': 'JSON[]'
                }}
            )
            WHERE id IS NOT NULL;
        """)

        con.execute("""
            CREATE OR REPLACE TABLE stg_order_items AS
            WITH unnested_items AS (
                SELECT
                    order_id,
                    order_month,
                    financial_status,
                    UNNEST(line_items) AS item
                FROM raw_orders_staged
            )
            SELECT
                order_id,
                order_month,
                financial_status,
                COALESCE(
                    TRY_CAST(json_extract_string(item, '$.product_id') AS BIGINT),
                    TRY_CAST(json_extract_string(item, '$.id') AS BIGINT)
                ) AS product_id,
                COALESCE(NULLIF(trim(json_extract_string(item, '$.title')), ''), 'Unknown Product') AS product_title,
                COALESCE(TRY_CAST(json_extract_string(item, '$.price') AS DOUBLE), 0.0) AS unit_price,
                COALESCE(TRY_CAST(json_extract_string(item, '$.quantity') AS INTEGER), 1) AS quantity
            FROM unnested_items;
        """)

        con.execute("""
            CREATE OR REPLACE TABLE stg_orders AS
            WITH item_counts AS (
                SELECT
                    order_id,
                    CAST(COALESCE(SUM(quantity), 0) AS INTEGER) AS item_count
                FROM stg_order_items
                GROUP BY order_id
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
                END AS customer_email,
                o.transit_days,
                o.province,
                o.province_code,
                COALESCE(ic.item_count, 0) AS item_count
            FROM raw_orders_staged o
            CROSS JOIN name_lookup n
            LEFT JOIN item_counts ic ON o.order_id = ic.order_id;
        """)

        con.execute(f"""
            CREATE OR REPLACE TEMPORARY TABLE dim_customers_base AS
            WITH customer_agg AS (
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
            ),
            customer_rfm_base AS (
                SELECT
                    *,
                    DATE_DIFF('day', last_order_date, MAX(last_order_date) OVER ()) AS recency_days
                FROM customer_agg
            ),
            customer_scores AS (
                SELECT
                    *,
                    ({cfg.rfm_quantiles} + 1) - NTILE({cfg.rfm_quantiles}) OVER (
                        ORDER BY recency_days ASC, customer_id ASC
                    ) AS r_score,
                    NTILE({cfg.rfm_quantiles}) OVER (
                        ORDER BY lifetime_orders ASC, lifetime_spend ASC, customer_id ASC
                    ) AS f_score,
                    NTILE({cfg.rfm_quantiles}) OVER (
                        ORDER BY lifetime_spend ASC, lifetime_orders ASC, customer_id ASC
                    ) AS m_score
                FROM customer_rfm_base
            )
            SELECT
                customer_id,
                customer_email,
                first_order_date,
                acquisition_cohort,
                last_order_date,
                lifetime_orders,
                lifetime_spend,
                recency_days,
                r_score,
                f_score,
                m_score,
                CASE
                    WHEN lifetime_orders >= 2 AND r_score >= {top_cutoff} AND f_score >= {top_cutoff} AND m_score >= {top_cutoff} THEN 'Champions'
                    WHEN lifetime_orders >= 2 AND r_score >= 2 AND f_score >= 2 THEN 'Loyalists'
                    WHEN r_score >= {top_cutoff} THEN 'Potential'
                    WHEN r_score >= 2 OR (lifetime_orders >= 2 AND r_score = 1) THEN 'At-Risk'
                    ELSE 'Churned'
                END AS rfm_segment
            FROM customer_scores;
        """)

        # Admin and analyst tiers share query structure, differing only in email masking
        for tier_dir, email_expr in (
            (admin_dir, "s.customer_email"),
            (analyst_dir, f"{MASKED_EMAIL_SQL} AS customer_email"),
        ):
            con.execute(f"""
                COPY (
                    SELECT
                        s.order_id,
                        s.order_timestamp,
                        s.order_month,
                        s.customer_id,
                        {email_expr},
                        s.total_amount,
                        s.financial_status,
                        CASE WHEN s.financial_status = 'paid' THEN s.total_amount ELSE 0.0 END AS net_revenue,
                        s.transit_days,
                        s.province,
                        s.province_code,
                        s.item_count
                    FROM stg_orders s
                    ORDER BY s.order_timestamp, s.order_id
                ) TO '{tier_dir}/fct_orders.parquet' (FORMAT PARQUET);
            """)

            con.execute(f"""
                COPY (
                    SELECT
                        s.customer_id,
                        {email_expr},
                        s.first_order_date,
                        s.acquisition_cohort,
                        s.last_order_date,
                        s.lifetime_orders,
                        s.lifetime_spend,
                        s.recency_days,
                        s.r_score,
                        s.f_score,
                        s.m_score,
                        s.rfm_segment
                    FROM dim_customers_base s
                    ORDER BY s.customer_id
                ) TO '{tier_dir}/dim_customers.parquet' (FORMAT PARQUET);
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
                    SUM(CASE WHEN financial_status = 'partially_refunded' THEN 1 ELSE 0 END) AS partially_refunded_orders,
                    SUM(CASE WHEN financial_status = 'refunded' THEN 1 ELSE 0 END) AS refunded_orders,
                    ROUND(SUM(CASE WHEN financial_status = 'paid' THEN total_amount ELSE 0.0 END), 2) AS gross_revenue,
                    ROUND(AVG(CASE WHEN financial_status = 'paid' THEN total_amount ELSE NULL END), 2) AS average_order_value,
                    CAST({cfg.trailing_growth_days} AS INTEGER) AS trailing_window_days
                FROM stg_orders
                GROUP BY CAST(order_timestamp AS DATE)
                ORDER BY order_date
            ) TO '{shared_dir}/mart_commercial_overview.parquet' (FORMAT PARQUET);
        """)

        con.execute(f"""
            COPY (
                WITH product_agg AS (
                    SELECT
                        order_month,
                        product_id,
                        product_title,
                        CAST(SUM(quantity) AS BIGINT) AS units_sold,
                        COUNT(DISTINCT order_id) AS order_count,
                        ROUND(SUM(unit_price * quantity), 2) AS gross_revenue,
                        ROUND(SUM(unit_price * quantity) / NULLIF(SUM(quantity), 0), 2) AS avg_unit_price
                    FROM stg_order_items
                    WHERE financial_status = 'paid'
                    GROUP BY order_month, product_id, product_title
                )
                SELECT
                    order_month,
                    product_id,
                    product_title,
                    units_sold,
                    order_count,
                    gross_revenue,
                    avg_unit_price,
                    ROUND(100.0 * gross_revenue / NULLIF(SUM(gross_revenue) OVER (PARTITION BY order_month), 0), 2) AS revenue_share_pct,
                    ROUND(
                        100.0 * SUM(gross_revenue) OVER (
                            PARTITION BY order_month
                            ORDER BY gross_revenue DESC, units_sold DESC, product_id ASC, product_title ASC
                            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                        ) / NULLIF(SUM(gross_revenue) OVER (PARTITION BY order_month), 0),
                        2
                    ) AS cumulative_revenue_pct,
                    CAST({cfg.pareto_focus_pct} AS INTEGER) AS pareto_focus_pct
                FROM product_agg
                ORDER BY order_month ASC, gross_revenue DESC, units_sold DESC, product_id ASC, product_title ASC
            ) TO '{shared_dir}/mart_product_performance.parquet' (FORMAT PARQUET);
        """)

        con.execute(f"""
            COPY (
                SELECT
                    order_month,
                    transit_days,
                    COUNT(order_id) AS order_count,
                    ROUND(SUM(CASE WHEN financial_status = 'paid' THEN total_amount ELSE 0.0 END), 2) AS gross_revenue,
                    CAST({cfg.sla_threshold_days} AS INTEGER) AS sla_threshold_days,
                    (transit_days > {cfg.sla_threshold_days}) AS is_sla_breach
                FROM stg_orders
                WHERE transit_days IS NOT NULL
                GROUP BY order_month, transit_days
                ORDER BY order_month ASC, transit_days ASC
            ) TO '{shared_dir}/mart_fulfillment_sla.parquet' (FORMAT PARQUET);
        """)

        con.execute(f"""
            COPY (
                SELECT
                    order_month,
                    province,
                    province_code,
                    COUNT(order_id) AS total_orders,
                    COUNT(transit_days) AS tracked_orders,
                    COALESCE(SUM(transit_days), 0) AS transit_days_sum,
                    ROUND(SUM(CASE WHEN financial_status = 'paid' THEN total_amount ELSE 0.0 END), 2) AS gross_revenue,
                    ROUND(AVG(transit_days), 2) AS avg_transit_days,
                    SUM(CASE WHEN transit_days IS NOT NULL AND transit_days > {cfg.sla_threshold_days} THEN 1 ELSE 0 END) AS sla_breach_orders,
                    CAST({cfg.sla_threshold_days} AS INTEGER) AS sla_threshold_days
                FROM stg_orders
                GROUP BY order_month, province, province_code
                ORDER BY order_month ASC, gross_revenue DESC, total_orders DESC, province ASC, province_code ASC
            ) TO '{shared_dir}/mart_regional_sales.parquet' (FORMAT PARQUET);
        """)

        total_orders = con.execute("SELECT COUNT(*) FROM stg_orders").fetchone()[0]
    finally:
        con.close()

    return {"total_orders": total_orders}
