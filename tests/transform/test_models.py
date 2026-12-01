import json
import sys
from pathlib import Path
import pytest
import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.transform.models import build_analytical_marts


@pytest.fixture
def sample_orders_json(tmp_path):
    orders = [
        {
            "id": 101,
            "created_at": "2024-01-15T12:00:00Z",
            "total_price": "100.00",
            "financial_status": "paid",
            "customer": {"id": 1, "email": "customer1@example.com"},
            "line_items": [{"id": 11, "price": "50.00", "quantity": 2}],
        },
        {
            "id": 102,
            "created_at": "2024-02-10T14:30:00Z",
            "total_price": "50.00",
            "financial_status": "paid",
            "customer": {"id": 1, "email": "customer1@example.com"},
            "line_items": [{"id": 12, "price": "50.00", "quantity": 1}],
        },
        {
            "id": 103,
            "created_at": "2024-02-12T10:00:00Z",
            "total_price": "75.00",
            "financial_status": "refunded",
            "customer": {"id": 2, "email": "customer2@example.com"},
            "line_items": [{"id": 13, "price": "75.00", "quantity": 1}],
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
    assert (output_dir / "analyst" / "fct_orders.parquet").exists()
    assert (output_dir / "analyst" / "dim_customers.parquet").exists()
    assert (output_dir / "admin" / "fct_orders.parquet").exists()
    assert (output_dir / "admin" / "dim_customers.parquet").exists()
    assert not (output_dir / "fct_orders.parquet").exists()
    assert metrics["total_orders"] == 3


def test_fct_orders_schema_and_values(sample_orders_json, tmp_path):
    output_dir = tmp_path / "marts"
    build_analytical_marts(raw_json_path=sample_orders_json, output_dir=str(output_dir))

    con = duckdb.connect()
    admin_path = output_dir / "admin" / "fct_orders.parquet"
    analyst_path = output_dir / "analyst" / "fct_orders.parquet"

    res = con.execute(f"SELECT * FROM read_parquet('{admin_path}')").fetchall()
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
    ]
    assert columns == expected_columns
    assert len(res) == 3

    order_ids = [row[0] for row in res]
    assert order_ids == [101, 102, 103]

    net_revenues = {row[0]: row[7] for row in res}
    assert net_revenues[101] == 100.0
    assert net_revenues[102] == 50.0
    assert net_revenues[103] == 0.0

    admin_emails = {row[0]: row[4] for row in res}
    assert admin_emails[101] == "customer1@example.com"
    assert analyst_res[0] == (101, "c***@example.com")
    assert analyst_res[2] == (103, "c***@example.com")
    con.close()


def test_dim_customers_aggregations(sample_orders_json, tmp_path):
    output_dir = tmp_path / "marts"
    build_analytical_marts(raw_json_path=sample_orders_json, output_dir=str(output_dir))

    con = duckdb.connect()
    admin_path = output_dir / "admin" / "dim_customers.parquet"
    analyst_path = output_dir / "analyst" / "dim_customers.parquet"

    res = con.execute(
        f"SELECT customer_id, customer_email, acquisition_cohort, lifetime_orders, lifetime_spend "
        f"FROM read_parquet('{admin_path}') ORDER BY customer_id"
    ).fetchall()
    analyst_res = con.execute(
        f"SELECT customer_id, customer_email, acquisition_cohort, lifetime_orders, lifetime_spend "
        f"FROM read_parquet('{analyst_path}') ORDER BY customer_id"
    ).fetchall()

    assert len(res) == 2
    assert res[0] == (1, "customer1@example.com", "2024-01", 2, 150.0)
    assert res[1] == (2, "customer2@example.com", "2024-02", 1, 0.0)
    assert analyst_res[0] == (1, "c***@example.com", "2024-01", 2, 150.0)
    assert analyst_res[1] == (2, "c***@example.com", "2024-02", 1, 0.0)
    con.close()


def test_mart_cohort_retention_metrics(sample_orders_json, tmp_path):
    output_dir = tmp_path / "marts"
    build_analytical_marts(raw_json_path=sample_orders_json, output_dir=str(output_dir))

    con = duckdb.connect()
    parquet_path = output_dir / "shared" / "mart_cohort_retention.parquet"
    res = con.execute(
        f"SELECT cohort_month, cohort_size, month_number, active_customers, retention_rate "
        f"FROM read_parquet('{parquet_path}') ORDER BY cohort_month, month_number"
    ).fetchall()

    assert len(res) == 2
    assert res[0] == ("2024-01", 1, 0, 1, 1.0)
    assert res[1] == ("2024-01", 1, 1, 1, 1.0)
    con.close()


def test_mart_commercial_overview_metrics(sample_orders_json, tmp_path):
    output_dir = tmp_path / "marts"
    build_analytical_marts(raw_json_path=sample_orders_json, output_dir=str(output_dir))

    con = duckdb.connect()
    parquet_path = output_dir / "shared" / "mart_commercial_overview.parquet"
    res = con.execute(
        f"SELECT CAST(order_date AS VARCHAR), total_orders, paid_orders, refunded_orders, gross_revenue, average_order_value "
        f"FROM read_parquet('{parquet_path}') ORDER BY order_date"
    ).fetchall()

    assert len(res) == 3
    assert res[0] == ("2024-01-15", 1, 1.0, 0.0, 100.0, 100.0)
    assert res[1] == ("2024-02-10", 1, 1.0, 0.0, 50.0, 50.0)
    assert res[2] == ("2024-02-12", 1, 0.0, 1.0, 0.0, None)
    con.close()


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

