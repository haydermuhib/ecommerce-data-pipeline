import json
import sys
from pathlib import Path
import pytest
import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.transform.config import AnalyticsConfig
from src.transform.models import build_analytical_marts


@pytest.fixture
def sample_orders_json(tmp_path):
    orders = [
        {
            "id": 101,
            "created_at": "2024-01-15T12:00:00Z",
            "total_price": "200.00",
            "financial_status": "paid",
            "tags": "segment_vip, transit_days_2",
            "customer": {"id": 1, "email": "customer1@example.com"},
            "shipping_address": {"province": "California", "province_code": "CA"},
            "line_items": [
                {"id": 11, "product_id": 1001, "title": "Pro Snowboard", "price": "100.00", "quantity": 2}
            ],
        },
        {
            "id": 102,
            "created_at": "2024-02-10T14:30:00Z",
            "total_price": "150.00",
            "financial_status": "paid",
            "tags": "transit_days_5",
            "customer": {"id": 1, "email": "customer1@example.com"},
            "shipping_address": {"province": "California", "province_code": "CA"},
            "line_items": [
                {"id": 12, "product_id": 1001, "title": "Pro Snowboard", "price": "100.00", "quantity": 1},
                {"id": 13, "product_id": 1002, "title": "Wax Kit", "price": "50.00", "quantity": 1},
            ],
        },
        {
            "id": 103,
            "created_at": "2024-02-12T10:00:00Z",
            "total_price": "75.00",
            "financial_status": "refunded",
            "tags": "transit_days_6",
            "customer": {"id": 2, "email": "customer2@example.com"},
            "shipping_address": {"province": "New York", "province_code": "NY"},
            "line_items": [
                {"id": 14, "product_id": 1002, "title": "Wax Kit", "price": "75.00", "quantity": 1}
            ],
        },
        {
            "id": 104,
            "created_at": "2024-02-14T09:00:00Z",
            "total_price": "60.00",
            "financial_status": "partially_refunded",
            "tags": "transit_days_3",
            "customer": {"id": 3, "email": "customer3@example.com"},
            "shipping_address": {"province": "Texas", "province_code": "TX"},
            "line_items": [
                {"id": 15, "product_id": 1003, "title": "Bindings", "price": "60.00", "quantity": 1}
            ],
        },
        {
            "id": 105,
            "created_at": "2024-02-15T11:00:00Z",
            "total_price": "100.00",
            "financial_status": "paid",
            "tags": "transit_days_4",
            "customer": {"id": 4, "email": "customer4@example.com"},
            "shipping_address": {"province": "New York", "province_code": "NY"},
            "line_items": [
                {"id": 16, "product_id": 1002, "title": "Wax Kit", "price": "50.00", "quantity": 2}
            ],
        },
    ]
    file_path = tmp_path / "orders.json"
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(orders, f)
    return str(file_path)


def test_build_analytical_marts_creates_expected_parquet_files(sample_orders_json, tmp_path):
    output_dir = tmp_path / "marts"
    metrics = build_analytical_marts(raw_json_path=sample_orders_json, output_dir=str(output_dir))

    assert (output_dir / "shared" / "mart_cohort_retention.parquet").exists()
    assert (output_dir / "shared" / "mart_commercial_overview.parquet").exists()
    assert (output_dir / "shared" / "mart_product_performance.parquet").exists()
    assert (output_dir / "shared" / "mart_fulfillment_sla.parquet").exists()
    assert (output_dir / "shared" / "mart_regional_sales.parquet").exists()
    assert (output_dir / "analyst" / "fct_orders.parquet").exists()
    assert (output_dir / "analyst" / "dim_customers.parquet").exists()
    assert (output_dir / "admin" / "fct_orders.parquet").exists()
    assert (output_dir / "admin" / "dim_customers.parquet").exists()
    assert not (output_dir / "fct_orders.parquet").exists()
    assert metrics["total_orders"] == 5


def test_fct_orders_schema_and_values(sample_orders_json, tmp_path):
    output_dir = tmp_path / "marts"
    build_analytical_marts(raw_json_path=sample_orders_json, output_dir=str(output_dir))

    con = duckdb.connect()
    admin_path = output_dir / "admin" / "fct_orders.parquet"
    analyst_path = output_dir / "analyst" / "fct_orders.parquet"

    res = con.execute(f"SELECT * FROM read_parquet('{admin_path}') ORDER BY order_id").fetchall()
    analyst_res = con.execute(f"SELECT order_id, customer_email FROM read_parquet('{analyst_path}') ORDER BY order_id").fetchall()
    columns = [col[0] for col in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{admin_path}')").fetchall()]

    expected_columns = [
        "order_id",
        "order_timestamp",
        "order_month",
        "customer_id",
        "customer_email",
        "total_amount",
        "financial_status",
        "net_revenue",
        "transit_days",
        "province",
        "province_code",
        "item_count",
    ]
    assert columns == expected_columns
    assert len(res) == 5

    by_id = {row[0]: row for row in res}
    assert by_id[101][7] == 200.0
    assert by_id[101][8:] == (2, "California", "CA", 2)
    assert by_id[102][8:] == (5, "California", "CA", 2)
    assert by_id[103][7] == 0.0
    assert by_id[103][8:] == (6, "New York", "NY", 1)
    assert by_id[104][7] == 0.0
    assert by_id[104][8:] == (3, "Texas", "TX", 1)
    assert by_id[105][7] == 100.0
    assert by_id[105][8:] == (4, "New York", "NY", 2)

    assert by_id[101][4] == "customer1@example.com"
    assert analyst_res[0] == (101, "c***@example.com")
    assert analyst_res[2] == (103, "c***@example.com")
    con.close()


def test_dim_customers_aggregations_and_rfm(sample_orders_json, tmp_path):
    output_dir = tmp_path / "marts"
    build_analytical_marts(raw_json_path=sample_orders_json, output_dir=str(output_dir))

    con = duckdb.connect()
    admin_path = output_dir / "admin" / "dim_customers.parquet"
    analyst_path = output_dir / "analyst" / "dim_customers.parquet"

    res = con.execute(
        f"SELECT customer_id, customer_email, acquisition_cohort, lifetime_orders, lifetime_spend, "
        f"recency_days, r_score, f_score, m_score, rfm_segment "
        f"FROM read_parquet('{admin_path}') ORDER BY customer_id"
    ).fetchall()
    analyst_res = con.execute(
        f"SELECT customer_id, customer_email, recency_days, r_score, f_score, m_score, rfm_segment "
        f"FROM read_parquet('{analyst_path}') ORDER BY customer_id"
    ).fetchall()

    assert len(res) == 4
    # Customer 1: 2 paid orders ($350), last order 2024-02-10 vs max 2024-02-15 -> recency 5 -> r=1, f=4, m=4 -> At-Risk
    assert res[0] == (1, "customer1@example.com", "2024-01", 2, 350.0, 5, 1, 4, 4, "At-Risk")
    # Customer 2: 1 refunded order ($0), recency 3 -> r=2, f=1, m=1 -> At-Risk
    assert res[1] == (2, "customer2@example.com", "2024-02", 1, 0.0, 3, 2, 1, 1, "At-Risk")
    # Customer 3: 1 partially_refunded order ($0), recency 1 -> r=3, f=2, m=2 -> Potential
    assert res[2] == (3, "customer3@example.com", "2024-02", 1, 0.0, 1, 3, 2, 2, "Potential")
    # Customer 4: 1 paid order ($100), recency 0 -> r=4, f=3, m=3 -> guarded against Champions/Loyalists -> Potential
    assert res[3] == (4, "customer4@example.com", "2024-02", 1, 100.0, 0, 4, 3, 3, "Potential")

    assert analyst_res[0] == (1, "c***@example.com", 5, 1, 4, 4, "At-Risk")
    assert analyst_res[3] == (4, "c***@example.com", 0, 4, 3, 3, "Potential")
    con.close()


def test_dim_customers_rfm_all_segments(tmp_path):
    raw_file = tmp_path / "rfm_orders.json"
    orders = [
        # Customer 1 (Champion): 3 paid orders, $600, recency 0
        {"id": 1, "created_at": "2024-01-01T00:00:00Z", "total_price": "200.00", "financial_status": "paid", "customer": {"id": 1, "email": "c1@example.com"}, "line_items": []},
        {"id": 2, "created_at": "2024-02-01T00:00:00Z", "total_price": "200.00", "financial_status": "paid", "customer": {"id": 1, "email": "c1@example.com"}, "line_items": []},
        {"id": 3, "created_at": "2024-03-10T00:00:00Z", "total_price": "200.00", "financial_status": "paid", "customer": {"id": 1, "email": "c1@example.com"}, "line_items": []},
        # Customer 2 (Loyalist): 2 paid orders, $250, recency 10
        {"id": 4, "created_at": "2024-01-10T00:00:00Z", "total_price": "125.00", "financial_status": "paid", "customer": {"id": 2, "email": "c2@example.com"}, "line_items": []},
        {"id": 5, "created_at": "2024-02-29T00:00:00Z", "total_price": "125.00", "financial_status": "paid", "customer": {"id": 2, "email": "c2@example.com"}, "line_items": []},
        # Customer 3 (Potential): 1 paid order, $50, recency 1
        {"id": 6, "created_at": "2024-03-09T00:00:00Z", "total_price": "50.00", "financial_status": "paid", "customer": {"id": 3, "email": "c3@example.com"}, "line_items": []},
        # Customer 4 (Churned): 1 paid order, $20, recency 40
        {"id": 7, "created_at": "2024-01-30T00:00:00Z", "total_price": "20.00", "financial_status": "paid", "customer": {"id": 4, "email": "c4@example.com"}, "line_items": []},
    ]
    with open(raw_file, "w", encoding="utf-8") as f:
        json.dump(orders, f)

    output_dir = tmp_path / "marts"
    build_analytical_marts(raw_json_path=str(raw_file), output_dir=str(output_dir))

    con = duckdb.connect()
    rows = con.execute(
        f"SELECT customer_id, rfm_segment FROM read_parquet('{output_dir / 'admin' / 'dim_customers.parquet'}') ORDER BY customer_id"
    ).fetchall()
    con.close()

    segments = dict(rows)
    assert segments[1] == "Champions"
    assert segments[2] == "Loyalists"
    assert segments[3] == "Potential"
    assert segments[4] == "Churned"


def test_mart_cohort_retention_metrics(sample_orders_json, tmp_path):
    output_dir = tmp_path / "marts"
    build_analytical_marts(raw_json_path=sample_orders_json, output_dir=str(output_dir))

    con = duckdb.connect()
    parquet_path = output_dir / "shared" / "mart_cohort_retention.parquet"
    res = con.execute(
        f"SELECT cohort_month, cohort_size, month_number, active_customers, retention_rate "
        f"FROM read_parquet('{parquet_path}') ORDER BY cohort_month, month_number"
    ).fetchall()

    assert ("2024-01", 1, 0, 1, 1.0) in res
    assert ("2024-01", 1, 1, 1, 1.0) in res
    assert ("2024-02", 3, 0, 1, 0.3333) in res
    con.close()


def test_mart_commercial_overview_metrics(sample_orders_json, tmp_path):
    output_dir = tmp_path / "marts"
    cfg = AnalyticsConfig(trailing_growth_days=14)
    build_analytical_marts(raw_json_path=sample_orders_json, output_dir=str(output_dir), config=cfg)

    con = duckdb.connect()
    parquet_path = output_dir / "shared" / "mart_commercial_overview.parquet"
    res = con.execute(
        f"SELECT CAST(order_date AS VARCHAR), total_orders, paid_orders, partially_refunded_orders, "
        f"refunded_orders, gross_revenue, average_order_value, trailing_window_days "
        f"FROM read_parquet('{parquet_path}') ORDER BY order_date"
    ).fetchall()

    assert len(res) == 5
    assert res[0] == ("2024-01-15", 1, 1.0, 0.0, 0.0, 200.0, 200.0, 14)
    assert res[1] == ("2024-02-10", 1, 1.0, 0.0, 0.0, 150.0, 150.0, 14)
    assert res[2] == ("2024-02-12", 1, 0.0, 0.0, 1.0, 0.0, None, 14)
    assert res[3] == ("2024-02-14", 1, 0.0, 1.0, 0.0, 0.0, None, 14)
    assert res[4] == ("2024-02-15", 1, 1.0, 0.0, 0.0, 100.0, 100.0, 14)
    con.close()


def test_mart_product_performance_metrics(sample_orders_json, tmp_path):
    output_dir = tmp_path / "marts"
    cfg = AnalyticsConfig(pareto_focus_pct=75)
    build_analytical_marts(raw_json_path=sample_orders_json, output_dir=str(output_dir), config=cfg)

    con = duckdb.connect()
    parquet_path = output_dir / "shared" / "mart_product_performance.parquet"
    res = con.execute(
        f"SELECT order_month, product_id, product_title, units_sold, order_count, gross_revenue, "
        f"avg_unit_price, revenue_share_pct, cumulative_revenue_pct, pareto_focus_pct "
        f"FROM read_parquet('{parquet_path}') ORDER BY order_month, gross_revenue DESC"
    ).fetchall()
    con.close()

    # Paid orders in 2024-01 (order 101: Pro Snowboard $200) and 2024-02 (102: Wax Kit $150, 105: Pro Snowboard $100)
    assert len(res) == 3
    assert res[0] == ("2024-01", 1001, "Pro Snowboard", 2, 1, 200.0, 100.0, 100.0, 100.0, 75)
    assert res[1] == ("2024-02", 1002, "Wax Kit", 3, 2, 150.0, 50.0, 60.0, 60.0, 75)
    assert res[2] == ("2024-02", 1001, "Pro Snowboard", 1, 1, 100.0, 100.0, 40.0, 100.0, 75)


def test_mart_fulfillment_sla_metrics(sample_orders_json, tmp_path):
    output_dir = tmp_path / "marts"
    cfg = AnalyticsConfig(sla_threshold_days=4)
    build_analytical_marts(raw_json_path=sample_orders_json, output_dir=str(output_dir), config=cfg)

    con = duckdb.connect()
    parquet_path = output_dir / "shared" / "mart_fulfillment_sla.parquet"
    res = con.execute(
        f"SELECT order_month, transit_days, order_count, gross_revenue, sla_threshold_days, is_sla_breach "
        f"FROM read_parquet('{parquet_path}') ORDER BY order_month, transit_days"
    ).fetchall()
    con.close()

    assert res == [
        ("2024-01", 2, 1, 200.0, 4, False),
        ("2024-02", 3, 1, 0.0, 4, False),
        ("2024-02", 4, 1, 100.0, 4, False),
        ("2024-02", 5, 1, 150.0, 4, True),
        ("2024-02", 6, 1, 0.0, 4, True),
    ]


def test_mart_regional_sales_metrics(sample_orders_json, tmp_path):
    output_dir = tmp_path / "marts"
    cfg = AnalyticsConfig(sla_threshold_days=4)
    build_analytical_marts(raw_json_path=sample_orders_json, output_dir=str(output_dir), config=cfg)

    con = duckdb.connect()
    parquet_path = output_dir / "shared" / "mart_regional_sales.parquet"
    res = con.execute(
        f"SELECT province, province_code, SUM(total_orders), ROUND(SUM(gross_revenue), 2), "
        f"ROUND(SUM(transit_days_sum)::DOUBLE / NULLIF(SUM(tracked_orders), 0), 2), "
        f"SUM(sla_breach_orders), MAX(sla_threshold_days) "
        f"FROM read_parquet('{parquet_path}') "
        f"GROUP BY province, province_code "
        f"ORDER BY SUM(gross_revenue) DESC, province ASC"
    ).fetchall()
    con.close()

    assert res == [
        ("California", "CA", 2, 350.0, 3.5, 1, 4),
        ("New York", "NY", 2, 100.0, 5.0, 1, 4),
        ("Texas", "TX", 1, 0.0, 3.0, 0, 4),
    ]


def test_mart_regional_sales_tracked_orders_mixed_transit_tags(tmp_path):
    raw_file = tmp_path / "regional_mixed_orders.json"
    orders = [
        {
            "id": 501,
            "created_at": "2024-03-01T10:00:00Z",
            "total_price": "100.00",
            "financial_status": "paid",
            "tags": "transit_days_2",
            "customer": {"id": 51, "email": "c51@example.com"},
            "shipping_address": {"province": "California", "province_code": "CA"},
            "line_items": [],
        },
        {
            "id": 502,
            "created_at": "2024-03-02T10:00:00Z",
            "total_price": "150.00",
            "financial_status": "paid",
            "tags": "transit_days_6",
            "customer": {"id": 52, "email": "c52@example.com"},
            "shipping_address": {"province": "California", "province_code": "CA"},
            "line_items": [],
        },
        {
            "id": 503,
            "created_at": "2024-03-03T10:00:00Z",
            "total_price": "50.00",
            "financial_status": "paid",
            "tags": "vip_customer",
            "customer": {"id": 53, "email": "c53@example.com"},
            "shipping_address": {"province": "California", "province_code": "CA"},
            "line_items": [],
        },
        {
            "id": 504,
            "created_at": "2024-03-04T10:00:00Z",
            "total_price": "80.00",
            "financial_status": "paid",
            "tags": None,
            "customer": {"id": 54, "email": "c54@example.com"},
            "shipping_address": {"province": "Oregon", "province_code": "OR"},
            "line_items": [],
        },
    ]
    with open(raw_file, "w", encoding="utf-8") as f:
        json.dump(orders, f)

    output_dir = tmp_path / "marts"
    cfg = AnalyticsConfig(sla_threshold_days=4)
    build_analytical_marts(raw_json_path=str(raw_file), output_dir=str(output_dir), config=cfg)

    con = duckdb.connect()
    rows = con.execute(
        f"SELECT province, province_code, total_orders, tracked_orders, gross_revenue, avg_transit_days, sla_breach_orders "
        f"FROM read_parquet('{output_dir / 'shared' / 'mart_regional_sales.parquet'}')"
    ).fetchall()
    con.close()

    assert rows == [
        ("California", "CA", 3, 2, 300.0, 4.0, 1),
        ("Oregon", "OR", 1, 0, 80.0, None, 0),
    ]


def test_mart_product_performance_pareto_tie_breaker_monotonicity(tmp_path):
    raw_file = tmp_path / "pareto_tie_orders.json"
    orders = [
        {
            "id": 601,
            "created_at": "2024-03-01T10:00:00Z",
            "total_price": "200.00",
            "financial_status": "paid",
            "customer": {"id": 61, "email": "c61@example.com"},
            "line_items": [
                {"id": 6001, "product_id": 1001, "title": "Alpha Widget", "price": "50.00", "quantity": 2},
                {"id": 6002, "product_id": 1002, "title": "Beta Widget", "price": "20.00", "quantity": 5},
            ],
        }
    ]
    with open(raw_file, "w", encoding="utf-8") as f:
        json.dump(orders, f)

    output_dir = tmp_path / "marts"
    build_analytical_marts(raw_json_path=str(raw_file), output_dir=str(output_dir))

    con = duckdb.connect()
    rows = con.execute(
        f"SELECT product_id, product_title, units_sold, gross_revenue, cumulative_revenue_pct "
        f"FROM read_parquet('{output_dir / 'shared' / 'mart_product_performance.parquet'}')"
    ).fetchall()
    con.close()

    assert rows == [
        (1002, "Beta Widget", 5, 100.0, 50.0),
        (1001, "Alpha Widget", 2, 100.0, 100.0),
    ]
    assert all(rows[i][4] <= rows[i + 1][4] for i in range(len(rows) - 1))


def test_dim_customers_rfm_five_quantiles_r_score_3_maps_to_at_risk(tmp_path):
    raw_file = tmp_path / "rfm_5_quantiles.json"
    orders = [
        {"id": 701, "created_at": "2024-03-05T00:00:00Z", "total_price": "50.00", "financial_status": "paid", "customer": {"id": 1, "email": "c1@example.com"}, "line_items": []},
        {"id": 702, "created_at": "2024-03-04T00:00:00Z", "total_price": "40.00", "financial_status": "paid", "customer": {"id": 2, "email": "c2@example.com"}, "line_items": []},
        {"id": 703, "created_at": "2024-03-03T00:00:00Z", "total_price": "10.00", "financial_status": "paid", "customer": {"id": 3, "email": "c3@example.com"}, "line_items": []},
        {"id": 704, "created_at": "2024-03-02T00:00:00Z", "total_price": "30.00", "financial_status": "paid", "customer": {"id": 4, "email": "c4@example.com"}, "line_items": []},
        {"id": 705, "created_at": "2024-03-01T00:00:00Z", "total_price": "20.00", "financial_status": "paid", "customer": {"id": 5, "email": "c5@example.com"}, "line_items": []},
    ]
    with open(raw_file, "w", encoding="utf-8") as f:
        json.dump(orders, f)

    output_dir = tmp_path / "marts"
    cfg = AnalyticsConfig(rfm_quantiles=5)
    build_analytical_marts(raw_json_path=str(raw_file), output_dir=str(output_dir), config=cfg)

    con = duckdb.connect()
    row = con.execute(
        f"SELECT r_score, f_score, m_score, rfm_segment "
        f"FROM read_parquet('{output_dir / 'admin' / 'dim_customers.parquet'}') "
        f"WHERE customer_id = 3"
    ).fetchone()
    con.close()

    assert row == (3, 1, 1, "At-Risk")


def test_missing_optional_fields_and_empty_line_items_do_not_crash(tmp_path):
    raw_file = tmp_path / "minimal_orders.json"
    orders = [
        {
            "id": 401,
            "created_at": "2024-03-01T08:00:00Z",
            "total_price": "25.00",
            "financial_status": "paid",
            "customer": {"id": 20, "email": "user20@example.com"},
            "line_items": [],
        },
        {
            "id": 402,
            "created_at": "2024-03-02T08:00:00Z",
            "total_price": "30.00",
            "financial_status": "partially_refunded",
            "tags": None,
            "shipping_address": None,
            "customer": {"id": 21, "email": "user21@example.com"},
            "line_items": [],
        },
    ]
    with open(raw_file, "w", encoding="utf-8") as f:
        json.dump(orders, f)

    output_dir = tmp_path / "marts"
    metrics = build_analytical_marts(raw_json_path=str(raw_file), output_dir=str(output_dir))
    assert metrics["total_orders"] == 2

    con = duckdb.connect()
    fct_rows = con.execute(
        f"SELECT order_id, transit_days, province, province_code, item_count "
        f"FROM read_parquet('{output_dir / 'admin' / 'fct_orders.parquet'}') ORDER BY order_id"
    ).fetchall()
    regional_rows = con.execute(
        f"SELECT province, province_code, total_orders, avg_transit_days, sla_breach_orders "
        f"FROM read_parquet('{output_dir / 'shared' / 'mart_regional_sales.parquet'}')"
    ).fetchall()
    product_rows = con.execute(
        f"SELECT * FROM read_parquet('{output_dir / 'shared' / 'mart_product_performance.parquet'}')"
    ).fetchall()
    sla_rows = con.execute(
        f"SELECT * FROM read_parquet('{output_dir / 'shared' / 'mart_fulfillment_sla.parquet'}')"
    ).fetchall()
    con.close()

    assert fct_rows == [
        (401, None, "Unknown", "--", 0),
        (402, None, "Unknown", "--", 0),
    ]
    assert regional_rows == [("Unknown", "--", 2, None, 0)]
    assert product_rows == []
    assert sla_rows == []


def test_build_analytical_marts_default_parameters(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    raw_dir = tmp_path / "data" / "raw"
    raw_dir.mkdir(parents=True)
    raw_file = raw_dir / "shopify_orders.json"
    orders = [
        {
            "id": 201,
            "created_at": "2024-03-01T08:00:00Z",
            "total_price": "20.00",
            "financial_status": "paid",
            "customer": {"id": 10, "email": "user10@example.com"},
            "line_items": [],
        }
    ]
    with open(raw_file, "w", encoding="utf-8") as f:
        json.dump(orders, f)

    metrics = build_analytical_marts()
    assert metrics["total_orders"] == 1
    assert (tmp_path / "data" / "marts" / "shared" / "mart_cohort_retention.parquet").exists()
    assert (tmp_path / "data" / "marts" / "shared" / "mart_commercial_overview.parquet").exists()
    assert (tmp_path / "data" / "marts" / "shared" / "mart_product_performance.parquet").exists()
    assert (tmp_path / "data" / "marts" / "shared" / "mart_fulfillment_sla.parquet").exists()
    assert (tmp_path / "data" / "marts" / "shared" / "mart_regional_sales.parquet").exists()
    assert (tmp_path / "data" / "marts" / "analyst" / "fct_orders.parquet").exists()
    assert (tmp_path / "data" / "marts" / "analyst" / "dim_customers.parquet").exists()
    assert (tmp_path / "data" / "marts" / "admin" / "fct_orders.parquet").exists()
    assert (tmp_path / "data" / "marts" / "admin" / "dim_customers.parquet").exists()


def test_analyst_email_masking_fallback_for_invalid_emails(tmp_path):
    raw_file = tmp_path / "orders.json"
    orders = [
        {
            "id": 301,
            "created_at": "2024-03-01T08:00:00Z",
            "total_price": "10.00",
            "financial_status": "paid",
            "customer": {"id": 11, "email": "no-at-sign"},
            "line_items": [],
        },
        {
            "id": 302,
            "created_at": "2024-03-02T08:00:00Z",
            "total_price": "20.00",
            "financial_status": "paid",
            "customer": {"id": 12, "email": "@example.com"},
            "line_items": [],
        },
    ]
    with open(raw_file, "w", encoding="utf-8") as f:
        json.dump(orders, f)

    output_dir = tmp_path / "marts"
    build_analytical_marts(raw_json_path=str(raw_file), output_dir=str(output_dir))

    con = duckdb.connect()
    analyst_orders = con.execute(
        f"SELECT order_id, customer_email FROM read_parquet('{output_dir / 'analyst' / 'fct_orders.parquet'}') ORDER BY order_id"
    ).fetchall()
    analyst_customers = con.execute(
        f"SELECT customer_id, customer_email FROM read_parquet('{output_dir / 'analyst' / 'dim_customers.parquet'}') ORDER BY customer_id"
    ).fetchall()
    admin_orders = con.execute(
        f"SELECT order_id, customer_email FROM read_parquet('{output_dir / 'admin' / 'fct_orders.parquet'}') ORDER BY order_id"
    ).fetchall()
    con.close()

    assert analyst_orders == [(301, "***"), (302, "***")]
    assert analyst_customers == [(11, "***"), (12, "***")]
    assert admin_orders == [(301, "no-at-sign"), (302, "@example.com")]


def test_multi_source_margin_roas_funnel_and_null_customer_grain(sample_orders_json, tmp_path):
    output_dir = tmp_path / "marts"
    build_analytical_marts(raw_json_path=sample_orders_json, output_dir=str(output_dir))

    con = duckdb.connect()
    overview = con.execute(
        f"SELECT gross_revenue, total_cogs, gross_profit, gross_margin_pct, ad_spend, roas, sessions, conversion_rate_pct "
        f"FROM read_parquet('{output_dir / 'shared' / 'mart_commercial_overview.parquet'}') "
        f"WHERE gross_revenue > 0"
    ).fetchall()
    products = con.execute(
        f"SELECT gross_revenue, unit_cost, total_cogs, gross_profit, gross_margin_pct "
        f"FROM read_parquet('{output_dir / 'shared' / 'mart_product_performance.parquet'}')"
    ).fetchall()
    channels = con.execute(
        f"SELECT DISTINCT channel FROM read_parquet('{output_dir / 'shared' / 'mart_marketing_channels.parquet'}') ORDER BY channel"
    ).fetchall()
    con.close()

    assert len(overview) == 3
    for rev, cogs, profit, margin_pct, spend, roas, sessions, cvr in overview:
        assert cogs > 0
        assert round(rev - cogs, 2) == profit
        assert 40.0 <= margin_pct <= 70.0
        assert spend > 0 and roas > 0
        assert sessions > 0 and cvr > 0

    assert len(products) == 3
    for rev, unit_cost, total_cogs, profit, margin_pct in products:
        assert unit_cost > 0 and total_cogs > 0
        assert round(rev - total_cogs, 2) == profit
        assert 40.0 <= margin_pct <= 70.0

    assert [c[0] for c in channels] == ["Google Search", "Google Shopping", "Meta Ads", "TikTok Ads"]

