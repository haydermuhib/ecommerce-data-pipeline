import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch, mock_open
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from main import build_parser, main


def test_cli_parser_commands():
    parser = build_parser()
    args_seed = parser.parse_args(["seed", "--orders", "100", "--dry-run"])
    assert args_seed.command == "seed"
    assert args_seed.orders == 100
    assert args_seed.dry_run is True
    assert args_seed.live is False

    args_seed_live = parser.parse_args(["seed", "--orders", "50", "--live"])
    assert args_seed_live.command == "seed"
    assert args_seed_live.orders == 50
    assert args_seed_live.dry_run is False
    assert args_seed_live.live is True

    args_ingest = parser.parse_args(["ingest"])
    assert args_ingest.command == "ingest"

    args_transform = parser.parse_args(["transform"])
    assert args_transform.command == "transform"

    args_export = parser.parse_args(["export"])
    assert args_export.command == "export"

    args_all = parser.parse_args(["run-all"])
    assert args_all.command == "run-all"
    assert args_all.seed_daily is False

    args_seed_daily = parser.parse_args(["seed", "--daily", "--live"])
    assert args_seed_daily.daily is True
    assert args_seed_daily.live is True

    args_run_all_daily = parser.parse_args(["run-all", "--seed-daily", "--live"])
    assert args_run_all_daily.seed_daily is True
    assert args_run_all_daily.live is True


def test_cli_parser_invalid_command():
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["invalid-command"])


@patch.dict("os.environ", {"SHOPIFY_SHOP_NAME": "test-shop", "SHOPIFY_ACCESS_TOKEN": "shpat_123", "SHOPIFY_API_VERSION": "2024-07"})
@patch("main.push_orders_live")
@patch("main.push_orders_dry_run")
@patch("main.simulate_order_stream")
@patch("main.fetch_catalog")
def test_main_seed_dry_run(mock_fetch_catalog, mock_simulate, mock_dry_run, mock_live):
    mock_catalog = [{"variant_id": 1, "price": 10.0}]
    mock_orders = [{"id": 101, "total_price": "10.00"}]
    mock_fetch_catalog.return_value = mock_catalog
    mock_simulate.return_value = mock_orders
    mock_dry_run.return_value = 1

    exit_code = main(["seed", "--orders", "150", "--dry-run"])

    assert exit_code == 0
    mock_fetch_catalog.assert_called_once_with("test-shop", "shpat_123", "2024-07")
    mock_simulate.assert_called_once_with(mock_catalog, target_orders=150, seed=42)
    mock_dry_run.assert_called_once_with(mock_orders)
    mock_live.assert_not_called()


@patch.dict("os.environ", {"SHOPIFY_SHOP_NAME": "test-shop", "SHOPIFY_ACCESS_TOKEN": "shpat_123", "SHOPIFY_API_VERSION": "2024-07"})
@patch("main.push_orders_live")
@patch("main.push_orders_dry_run")
@patch("main.simulate_order_stream")
@patch("main.fetch_catalog")
def test_main_seed_live(mock_fetch_catalog, mock_simulate, mock_dry_run, mock_live):
    mock_catalog = [{"variant_id": 2, "price": 25.0}]
    mock_orders = [{"id": 201, "total_price": "25.00"}]
    mock_fetch_catalog.return_value = mock_catalog
    mock_simulate.return_value = mock_orders
    mock_live.return_value = 1

    exit_code = main(["seed", "--orders", "50", "--live"])

    assert exit_code == 0
    mock_fetch_catalog.assert_called_once_with("test-shop", "shpat_123", "2024-07")
    mock_simulate.assert_called_once_with(mock_catalog, target_orders=50, seed=42)
    mock_live.assert_called_once_with(mock_orders, "test-shop", "shpat_123", "2024-07")
    mock_dry_run.assert_not_called()


@patch.dict("os.environ", {"SHOPIFY_SHOP_NAME": "test-shop", "SHOPIFY_ACCESS_TOKEN": "shpat_123", "SHOPIFY_API_VERSION": "2024-07"})
@patch("main.push_orders_live")
@patch("main.push_orders_dry_run")
@patch("main.simulate_order_stream")
@patch("main.fetch_catalog")
def test_main_seed_default_is_dry_run(mock_fetch_catalog, mock_simulate, mock_dry_run, mock_live):
    mock_catalog = [{"variant_id": 3, "price": 15.0}]
    mock_orders = [{"id": 301, "total_price": "15.00"}]
    mock_fetch_catalog.return_value = mock_catalog
    mock_simulate.return_value = mock_orders
    mock_dry_run.return_value = 1

    exit_code = main(["seed"])

    assert exit_code == 0
    mock_fetch_catalog.assert_called_once_with("test-shop", "shpat_123", "2024-07")
    mock_simulate.assert_called_once_with(mock_catalog, target_orders=100, seed=42)
    mock_dry_run.assert_called_once_with(mock_orders)
    mock_live.assert_not_called()


@patch.dict("os.environ", {"SHOPIFY_SHOP_NAME": "test-shop", "SHOPIFY_ACCESS_TOKEN": "shpat_123", "SHOPIFY_API_VERSION": "2024-07"})
@patch("main.push_orders_live")
@patch("main.push_orders_dry_run")
@patch("main.simulate_daily_orders")
@patch("main.fetch_catalog")
def test_main_seed_daily(mock_fetch_catalog, mock_simulate_daily, mock_dry_run, mock_live):
    mock_catalog = [{"variant_id": 4, "price": 19.99}]
    mock_orders = [{"id": 401, "total_price": "19.99"}]
    mock_fetch_catalog.return_value = mock_catalog
    mock_simulate_daily.return_value = mock_orders
    mock_dry_run.return_value = 1

    exit_code = main(["seed", "--daily"])

    assert exit_code == 0
    mock_fetch_catalog.assert_called_once_with("test-shop", "shpat_123", "2024-07")
    mock_simulate_daily.assert_called_once_with(mock_catalog, num_orders=None, seed=None)
    mock_dry_run.assert_called_once_with(mock_orders)
    mock_live.assert_not_called()


@patch.dict("os.environ", {"SHOPIFY_SHOP_NAME": "test-shop", "SHOPIFY_ACCESS_TOKEN": "shpat_123", "SHOPIFY_API_VERSION": "2024-07"})
@patch("main.push_orders_live")
@patch("main.push_orders_dry_run")
@patch("main.fetch_shopify_orders")
@patch("main.load_simulated_orders")
@patch("os.path.exists")
def test_main_seed_resume(mock_exists, mock_load, mock_fetch_orders, mock_dry_run, mock_live):
    mock_exists.return_value = True
    mock_fetch_orders.return_value = [{"id": 1}, {"id": 2}]
    saved = [{"id": i} for i in range(1, 6)]
    mock_load.return_value = saved
    mock_dry_run.return_value = 3

    exit_code = main(["seed", "--resume"])

    assert exit_code == 0
    mock_fetch_orders.assert_called_once_with("test-shop", "shpat_123", "2024-07")
    mock_dry_run.assert_called_once_with([{"id": 3}, {"id": 4}, {"id": 5}])
    mock_live.assert_not_called()


@patch.dict("os.environ", {"SHOPIFY_SHOP_NAME": "test-shop", "SHOPIFY_ACCESS_TOKEN": "shpat_123", "SHOPIFY_API_VERSION": "2024-07"})
@patch("main.generate_external_sources")
@patch("main.os.path.exists", return_value=True)
@patch("main.fetch_shopify_orders")
def test_main_ingest(mock_fetch_orders, mock_exists, mock_gen_ext):
    mock_fetch_orders.return_value = [{"id": 1}, {"id": 2}]

    exit_code = main(["ingest"])

    assert exit_code == 0
    mock_fetch_orders.assert_called_once_with("test-shop", "shpat_123", "2024-07")
    mock_gen_ext.assert_called_once_with("data/raw/shopify_orders.json")


@patch("main.build_analytical_marts")
def test_main_transform(mock_build_marts):
    mock_build_marts.return_value = {"total_orders": 42}

    exit_code = main(["transform"])

    assert exit_code == 0
    mock_build_marts.assert_called_once_with()


@patch("main.upload_marts_to_r2")
def test_main_export(mock_upload):
    mock_upload.return_value = ["fct_orders.parquet", "dim_customers.parquet"]

    exit_code = main(["export"])

    assert exit_code == 0
    mock_upload.assert_called_once_with()


@patch.dict("os.environ", {"SHOPIFY_SHOP_NAME": "test-shop", "SHOPIFY_ACCESS_TOKEN": "shpat_123", "SHOPIFY_API_VERSION": "2024-07"})
@patch("main.generate_external_sources")
@patch("main.os.path.exists", return_value=True)
@patch("main.upload_marts_to_r2")
@patch("main.build_analytical_marts")
@patch("main.fetch_shopify_orders")
def test_main_run_all(mock_fetch_orders, mock_build_marts, mock_upload, mock_exists, mock_gen_ext):
    manager = MagicMock()
    manager.attach_mock(mock_fetch_orders, "fetch_shopify_orders")
    manager.attach_mock(mock_build_marts, "build_analytical_marts")
    manager.attach_mock(mock_upload, "upload_marts_to_r2")

    mock_fetch_orders.return_value = [{"id": 10}, {"id": 20}]
    mock_build_marts.return_value = {"total_orders": 2}
    mock_upload.return_value = ["mart.parquet"]

    exit_code = main(["run-all"])

    assert exit_code == 0
    mock_fetch_orders.assert_called_once_with("test-shop", "shpat_123", "2024-07")
    mock_build_marts.assert_called_once_with()
    mock_upload.assert_called_once_with()

    # Verify execution order: ingest -> transform -> export
    expected_calls = [
        ("fetch_shopify_orders", ("test-shop", "shpat_123", "2024-07"), {}),
        ("build_analytical_marts", (), {}),
        ("upload_marts_to_r2", (), {}),
    ]
    actual_calls = [
        (name, args, kwargs) for name, args, kwargs in manager.mock_calls
    ]
    assert actual_calls == expected_calls


@patch("sys.argv", ["main.py", "transform"])
@patch("main.build_analytical_marts")
def test_main_sys_argv_invocation(mock_build_marts):
    mock_build_marts.return_value = {"total_orders": 100}

    exit_code = main()

    assert exit_code == 0
    mock_build_marts.assert_called_once_with()


@patch.dict("os.environ", {"SHOPIFY_SHOP_NAME": "test-shop", "SHOPIFY_ACCESS_TOKEN": "shpat_123", "SHOPIFY_API_VERSION": "2024-07"})
@patch("main.generate_external_sources")
@patch("main.os.path.exists", return_value=True)
@patch("main.upload_marts_to_r2")
@patch("main.build_analytical_marts")
@patch("main.fetch_shopify_orders")
@patch("main.push_orders_live")
@patch("main.simulate_daily_orders")
@patch("main.fetch_catalog")
def test_main_run_all_seed_daily_live(
    mock_fetch_catalog,
    mock_simulate_daily,
    mock_push_live,
    mock_fetch_orders,
    mock_build_marts,
    mock_upload,
    mock_exists,
    mock_gen_ext,
):
    mock_catalog = [{"variant_id": 1, "price": 50.0}]
    mock_daily_orders = [{"order": {"id": 99}}]
    mock_fetch_catalog.return_value = mock_catalog
    mock_simulate_daily.return_value = mock_daily_orders
    mock_push_live.return_value = 1
    mock_fetch_orders.return_value = [{"id": 99}]
    mock_build_marts.return_value = {"total_orders": 1}
    mock_upload.return_value = ["mart.parquet"]

    exit_code = main(["run-all", "--seed-daily", "--live"])

    assert exit_code == 0
    mock_simulate_daily.assert_called_once_with(mock_catalog, seed=None)
    mock_push_live.assert_called_once_with(mock_daily_orders, "test-shop", "shpat_123", "2024-07")
    mock_gen_ext.assert_called_once_with("data/raw/shopify_orders.json")
