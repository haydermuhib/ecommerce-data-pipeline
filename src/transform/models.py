"""DuckDB analytical transformation models and dimensional marts."""

import os
from typing import Any
import duckdb


def build_analytical_marts(
    raw_json_path: str = "data/raw/shopify_orders.json",
    output_dir: str = "data/marts",
) -> dict[str, Any]:
    """Transform raw Shopify orders JSON into Kimball dimensional Parquet marts.

    Args:
        raw_json_path: Path to the cached raw Shopify orders JSON file.
        output_dir: Directory to save exported Parquet files.

    Returns:
        Summary metrics dictionary including total_orders count.
    """
    os.makedirs(output_dir, exist_ok=True)
    con = duckdb.connect(database=":memory:")

    try:
        # 1. Staging table using DuckDB JSON reader with explicit schema
        con.execute(f"""
            CREATE OR REPLACE TABLE stg_orders AS
            SELECT
                id AS order_id,
                CAST(created_at AS TIMESTAMPTZ) AS order_timestamp,
                strftime(CAST(created_at AS TIMESTAMPTZ), '%Y-%m') AS order_month,
                CAST(total_price AS DOUBLE) AS total_amount,
                financial_status,
                CAST(json_extract(customer, '$.id') AS BIGINT) AS customer_id,
                COALESCE(
                    json_extract_string(customer, '$.email'),
                    'customer_' || CAST(json_extract(customer, '$.id') AS VARCHAR) || '@example.com'
                ) AS customer_email
            FROM read_json(
                '{raw_json_path}',
                columns={{'id': 'BIGINT', 'created_at': 'VARCHAR', 'total_price': 'VARCHAR', 'financial_status': 'VARCHAR', 'customer': 'JSON'}}
            )
            WHERE id IS NOT NULL;
        """)

        # 2. Fact table: fct_orders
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
            ) TO '{output_dir}/fct_orders.parquet' (FORMAT PARQUET);
        """)

        # 3. Dimension table: dim_customers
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
            ) TO '{output_dir}/dim_customers.parquet' (FORMAT PARQUET);
        """)

        # 4. Mart: Customer Cohort Retention Matrix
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
            ) TO '{output_dir}/mart_cohort_retention.parquet' (FORMAT PARQUET);
        """)

        # 5. Mart: Daily Commercial Overview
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
            ) TO '{output_dir}/mart_commercial_overview.parquet' (FORMAT PARQUET);
        """)

        total_orders = con.execute("SELECT COUNT(*) FROM stg_orders").fetchone()[0]
    finally:
        con.close()

    return {"total_orders": total_orders}
