"""DuckDB analytical transformation models and dimensional marts."""

import os
from typing import Any
import duckdb

from src.ingestion.external_sources import ensure_external_sources
from src.transform.config import AnalyticsConfig, load_analytics_config


def _sql_quote(value: str) -> str:
    """Escape single quotes for safe DuckDB SQL string literals."""
    return value.replace("'", "''")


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
    cogs_path: str | None = None,
    ad_spend_path: str | None = None,
    funnel_path: str | None = None,
) -> dict[str, Any]:
    """Transform raw Shopify orders and external sources into tiered Kimball Parquet marts.

    Exports three governance tiers under output_dir:
    - shared/: pre-aggregated commercial, cohort, product, SLA, regional, and marketing marts
    - analyst/: row-level fact and customer tables with masked emails
    - admin/: full unmasked fact and customer tables

    Args:
        raw_json_path: Path to the cached raw Shopify orders JSON file.
        output_dir: Root directory to save tiered Parquet subdirectories.
        config: Analytical thresholds and RFM parameters. Loaded from env if omitted.
        cogs_path: Optional path to product_cogs.json (auto-generated if absent).
        ad_spend_path: Optional path to ad_spend_daily.json (auto-generated if absent).
        funnel_path: Optional path to web_funnel_daily.json (auto-generated if absent).

    Returns:
        Summary metrics dictionary including total_orders count.
    """
    cfg = config or load_analytics_config()
    top_cutoff = max(2, cfg.rfm_quantiles - 1)
    ext_paths = ensure_external_sources(
        raw_orders_path=raw_json_path,
        cogs_path=cogs_path,
        ad_spend_path=ad_spend_path,
        funnel_path=funnel_path,
    )

    shared_dir = os.path.join(output_dir, "shared")
    analyst_dir = os.path.join(output_dir, "analyst")
    admin_dir = os.path.join(output_dir, "admin")
    for tier_dir in (shared_dir, analyst_dir, admin_dir):
        os.makedirs(tier_dir, exist_ok=True)

    q_orders_path = _sql_quote(raw_json_path)
    q_cogs_path = _sql_quote(ext_paths["cogs_path"])
    q_ads_path = _sql_quote(ext_paths["ad_spend_path"])
    q_funnel_path = _sql_quote(ext_paths["funnel_path"])
    q_shared_dir = _sql_quote(shared_dir)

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
                '{q_orders_path}',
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
            CREATE OR REPLACE TEMPORARY TABLE stg_order_items AS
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
            CREATE OR REPLACE TEMPORARY TABLE stg_orders AS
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
            CREATE OR REPLACE TEMPORARY TABLE stg_product_cogs AS
            SELECT
                CAST(product_id AS BIGINT) AS product_id,
                CAST(unit_cost AS DOUBLE) AS unit_cost
            FROM read_json(
                '{q_cogs_path}',
                columns={{'product_id': 'BIGINT', 'unit_cost': 'DOUBLE'}}
            );
        """)

        con.execute(f"""
            CREATE OR REPLACE TEMPORARY TABLE stg_ad_spend_daily AS
            SELECT
                CAST(date AS DATE) AS spend_date,
                channel,
                CAST(spend AS DOUBLE) AS spend,
                CAST(impressions AS BIGINT) AS impressions,
                CAST(clicks AS BIGINT) AS clicks
            FROM read_json(
                '{q_ads_path}',
                columns={{
                    'date': 'VARCHAR',
                    'channel': 'VARCHAR',
                    'spend': 'DOUBLE',
                    'impressions': 'BIGINT',
                    'clicks': 'BIGINT'
                }}
            );
        """)

        con.execute(f"""
            CREATE OR REPLACE TEMPORARY TABLE stg_web_funnel_daily AS
            SELECT
                CAST(date AS DATE) AS funnel_date,
                CAST(sessions AS BIGINT) AS sessions,
                CAST(product_views AS BIGINT) AS product_views,
                CAST(add_to_carts AS BIGINT) AS add_to_carts,
                CAST(checkouts_initiated AS BIGINT) AS checkouts_initiated
            FROM read_json(
                '{q_funnel_path}',
                columns={{
                    'date': 'VARCHAR',
                    'sessions': 'BIGINT',
                    'product_views': 'BIGINT',
                    'add_to_carts': 'BIGINT',
                    'checkouts_initiated': 'BIGINT'
                }}
            );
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
                WHERE customer_id IS NOT NULL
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
            q_tier_dir = _sql_quote(tier_dir)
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
                ) TO '{q_tier_dir}/fct_orders.parquet' (FORMAT PARQUET);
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
                ) TO '{q_tier_dir}/dim_customers.parquet' (FORMAT PARQUET);
            """)

        # Shared tier: aggregated marts accessible across viewer, analyst, and admin
        con.execute(f"""
            COPY (
                WITH customer_first_order AS (
                    SELECT
                        customer_id,
                        strftime(MIN(order_timestamp), '%Y-%m') AS cohort_month
                    FROM stg_orders
                    WHERE customer_id IS NOT NULL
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
            ) TO '{q_shared_dir}/mart_cohort_retention.parquet' (FORMAT PARQUET);
        """)

        con.execute(f"""
            COPY (
                WITH daily_orders AS (
                    SELECT
                        CAST(order_timestamp AS DATE) AS order_date,
                        COUNT(order_id) AS total_orders,
                        SUM(CASE WHEN financial_status = 'paid' THEN 1 ELSE 0 END) AS paid_orders,
                        SUM(CASE WHEN financial_status = 'partially_refunded' THEN 1 ELSE 0 END) AS partially_refunded_orders,
                        SUM(CASE WHEN financial_status = 'refunded' THEN 1 ELSE 0 END) AS refunded_orders,
                        ROUND(SUM(CASE WHEN financial_status = 'paid' THEN total_amount ELSE 0.0 END), 2) AS gross_revenue,
                        ROUND(AVG(CASE WHEN financial_status = 'paid' THEN total_amount ELSE NULL END), 2) AS average_order_value
                    FROM stg_orders
                    GROUP BY CAST(order_timestamp AS DATE)
                ),
                daily_cogs AS (
                    SELECT
                        CAST(o.order_timestamp AS DATE) AS order_date,
                        ROUND(SUM(COALESCE(c.unit_cost, i.unit_price * 0.40) * i.quantity), 2) AS total_cogs
                    FROM stg_order_items i
                    JOIN stg_orders o ON i.order_id = o.order_id
                    LEFT JOIN stg_product_cogs c ON i.product_id = c.product_id
                    WHERE i.financial_status = 'paid'
                    GROUP BY CAST(o.order_timestamp AS DATE)
                ),
                daily_new_customers AS (
                    SELECT
                        CAST(first_order_date AS DATE) AS order_date,
                        COUNT(DISTINCT customer_id) AS new_customers
                    FROM dim_customers_base
                    GROUP BY CAST(first_order_date AS DATE)
                ),
                daily_ad_spend AS (
                    SELECT
                        spend_date AS order_date,
                        ROUND(SUM(spend), 2) AS ad_spend
                    FROM stg_ad_spend_daily
                    GROUP BY spend_date
                ),
                all_dates AS (
                    SELECT order_date FROM daily_orders
                    UNION
                    SELECT order_date FROM daily_ad_spend
                    UNION
                    SELECT funnel_date AS order_date FROM stg_web_funnel_daily
                )
                SELECT
                    dt.order_date,
                    COALESCE(d.total_orders, 0) AS total_orders,
                    COALESCE(d.paid_orders, 0) AS paid_orders,
                    COALESCE(d.partially_refunded_orders, 0) AS partially_refunded_orders,
                    COALESCE(d.refunded_orders, 0) AS refunded_orders,
                    COALESCE(d.gross_revenue, 0.0) AS gross_revenue,
                    d.average_order_value,
                    CAST({cfg.trailing_growth_days} AS INTEGER) AS trailing_window_days,
                    COALESCE(cg.total_cogs, 0.0) AS total_cogs,
                    ROUND(COALESCE(d.gross_revenue, 0.0) - COALESCE(cg.total_cogs, 0.0), 2) AS gross_profit,
                    ROUND(100.0 * (COALESCE(d.gross_revenue, 0.0) - COALESCE(cg.total_cogs, 0.0)) / NULLIF(COALESCE(d.gross_revenue, 0.0), 0), 2) AS gross_margin_pct,
                    COALESCE(ad.ad_spend, 0.0) AS ad_spend,
                    ROUND(COALESCE(d.gross_revenue, 0.0) / NULLIF(ad.ad_spend, 0), 2) AS roas,
                    COALESCE(nc.new_customers, 0) AS new_customers,
                    ROUND(ad.ad_spend / NULLIF(nc.new_customers, 0), 2) AS cac,
                    COALESCE(fn.sessions, 0) AS sessions,
                    COALESCE(fn.product_views, 0) AS product_views,
                    COALESCE(fn.add_to_carts, 0) AS add_to_carts,
                    COALESCE(fn.checkouts_initiated, 0) AS checkouts_initiated,
                    ROUND(100.0 * COALESCE(d.total_orders, 0) / NULLIF(fn.sessions, 0), 2) AS conversion_rate_pct,
                    ROUND(100.0 * fn.add_to_carts / NULLIF(fn.sessions, 0), 2) AS add_to_cart_rate_pct,
                    ROUND(100.0 * GREATEST(0, fn.add_to_carts - COALESCE(d.total_orders, 0)) / NULLIF(fn.add_to_carts, 0), 2) AS cart_abandonment_pct
                FROM all_dates dt
                LEFT JOIN daily_orders d ON dt.order_date = d.order_date
                LEFT JOIN daily_cogs cg ON dt.order_date = cg.order_date
                LEFT JOIN daily_new_customers nc ON dt.order_date = nc.order_date
                LEFT JOIN daily_ad_spend ad ON dt.order_date = ad.order_date
                LEFT JOIN stg_web_funnel_daily fn ON dt.order_date = fn.funnel_date
                ORDER BY dt.order_date
            ) TO '{q_shared_dir}/mart_commercial_overview.parquet' (FORMAT PARQUET);
        """)

        con.execute(f"""
            COPY (
                WITH product_agg AS (
                    SELECT
                        i.order_month,
                        i.product_id,
                        i.product_title,
                        CAST(SUM(i.quantity) AS BIGINT) AS units_sold,
                        COUNT(DISTINCT i.order_id) AS order_count,
                        ROUND(SUM(i.unit_price * i.quantity), 2) AS gross_revenue,
                        ROUND(SUM(i.unit_price * i.quantity) / NULLIF(SUM(i.quantity), 0), 2) AS avg_unit_price,
                        ROUND(COALESCE(MAX(c.unit_cost), AVG(i.unit_price) * 0.40), 2) AS unit_cost,
                        ROUND(SUM(COALESCE(c.unit_cost, i.unit_price * 0.40) * i.quantity), 2) AS total_cogs
                    FROM stg_order_items i
                    LEFT JOIN stg_product_cogs c ON i.product_id = c.product_id
                    WHERE i.financial_status = 'paid'
                    GROUP BY i.order_month, i.product_id, i.product_title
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
                    CAST({cfg.pareto_focus_pct} AS INTEGER) AS pareto_focus_pct,
                    unit_cost,
                    total_cogs,
                    ROUND(gross_revenue - total_cogs, 2) AS gross_profit,
                    ROUND(100.0 * (gross_revenue - total_cogs) / NULLIF(gross_revenue, 0), 2) AS gross_margin_pct
                FROM product_agg
                ORDER BY order_month ASC, gross_revenue DESC, units_sold DESC, product_id ASC, product_title ASC
            ) TO '{q_shared_dir}/mart_product_performance.parquet' (FORMAT PARQUET);
        """)

        con.execute(f"""
            COPY (
                SELECT
                    spend_date,
                    strftime(spend_date, '%Y-%m') AS spend_month,
                    channel,
                    ROUND(spend, 2) AS spend,
                    impressions,
                    clicks,
                    ROUND(spend / NULLIF(clicks, 0), 2) AS cpc,
                    ROUND(100.0 * clicks / NULLIF(impressions, 0), 2) AS ctr_pct
                FROM stg_ad_spend_daily
                ORDER BY spend_date ASC, channel ASC
            ) TO '{q_shared_dir}/mart_marketing_channels.parquet' (FORMAT PARQUET);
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
            ) TO '{q_shared_dir}/mart_fulfillment_sla.parquet' (FORMAT PARQUET);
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
            ) TO '{q_shared_dir}/mart_regional_sales.parquet' (FORMAT PARQUET);
        """)

        total_orders = con.execute("SELECT COUNT(*) FROM stg_orders").fetchone()[0]
    finally:
        con.close()

    return {"total_orders": total_orders}
