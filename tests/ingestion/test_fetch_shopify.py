import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, call, patch
import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.ingestion.fetch_shopify import (
    extract_all_orders,
    extract_orders_from_pages,
    fetch_shopify_orders,
    parse_link_header,
    parse_rate_limit_header,
)


def test_extract_orders_from_pages():
    mock_pages = [
        {"orders": [{"id": 1, "total_price": "20.00"}, {"id": 2, "total_price": "40.00"}]},
        {"orders": [{"id": 3, "total_price": "60.00"}]},
    ]
    all_orders = extract_orders_from_pages(mock_pages)
    assert len(all_orders) == 3
    assert [o["id"] for o in all_orders] == [1, 2, 3]


def test_parse_link_header_next():
    header = (
        '<https://test-shop.myshopify.com/admin/api/2024-07/orders.json?page_info=prev>; rel="previous", '
        '<https://test-shop.myshopify.com/admin/api/2024-07/orders.json?page_info=next123&limit=250>; rel="next"'
    )
    next_url = parse_link_header(header)
    assert next_url == "https://test-shop.myshopify.com/admin/api/2024-07/orders.json?page_info=next123&limit=250"


def test_parse_link_header_no_next():
    assert parse_link_header(None) is None
    assert parse_link_header("") is None
    header = '<https://test-shop.myshopify.com/admin/api/2024-07/orders.json?page_info=prev>; rel="previous"'
    assert parse_link_header(header) is None


def test_parse_rate_limit_header():
    current, max_limit = parse_rate_limit_header("33/40")
    assert current == 33
    assert max_limit == 40

    c_invalid, m_invalid = parse_rate_limit_header("invalid")
    assert c_invalid == 0
    assert m_invalid == 40


@patch("requests.get")
def test_fetch_shopify_orders_single_page(mock_get, tmp_path):
    output_file = tmp_path / "raw" / "orders.json"
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "orders": [
            {"id": 101, "total_price": "25.00"},
            {"id": 102, "total_price": "55.00"},
        ]
    }
    mock_response.headers = {
        "X-Shopify-Shop-Api-Call-Limit": "10/40"
    }
    mock_get.return_value = mock_response

    orders = fetch_shopify_orders(
        shop_name="quickstart-store",
        access_token="shpat_test_token_123",
        output_path=str(output_file),
    )

    assert len(orders) == 2
    assert orders[0]["id"] == 101
    assert output_file.exists()

    with open(output_file, "r", encoding="utf-8") as f:
        saved_orders = json.load(f)
    assert len(saved_orders) == 2


@patch("requests.get")
def test_fetch_shopify_orders_cursor_pagination(mock_get, tmp_path):
    output_file = tmp_path / "raw" / "paginated_orders.json"

    page1_url = "https://test-store.myshopify.com/admin/api/2024-07/orders.json?status=any&limit=250"
    page2_url = "https://test-store.myshopify.com/admin/api/2024-07/orders.json?limit=250&page_info=cursor_page_2"

    resp1 = MagicMock()
    resp1.status_code = 200
    resp1.json.return_value = {"orders": [{"id": 1}, {"id": 2}]}
    resp1.headers = {
        "Link": f'<{page2_url}>; rel="next"',
        "X-Shopify-Shop-Api-Call-Limit": "12/40",
    }

    resp2 = MagicMock()
    resp2.status_code = 200
    resp2.json.return_value = {"orders": [{"id": 3}]}
    resp2.headers = {
        "X-Shopify-Shop-Api-Call-Limit": "13/40",
    }

    mock_get.side_effect = [resp1, resp2]

    orders = fetch_shopify_orders(
        shop_name="test-store",
        access_token="shpat_secret",
        output_path=str(output_file),
    )

    assert len(orders) == 3
    assert [o["id"] for o in orders] == [1, 2, 3]
    assert mock_get.call_count == 2
    assert mock_get.call_args_list[0][0][0] == page1_url
    assert mock_get.call_args_list[1][0][0] == page2_url


@patch("time.sleep")
@patch("requests.get")
def test_fetch_shopify_orders_throttle_when_limit_exceeded(mock_get, mock_sleep, tmp_path):
    output_file = tmp_path / "throttled.json"

    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"orders": [{"id": 500}]}
    resp.headers = {
        "X-Shopify-Shop-Api-Call-Limit": "35/40",
    }
    mock_get.return_value = resp

    fetch_shopify_orders(
        shop_name="test-store",
        access_token="shpat_secret",
        output_path=str(output_file),
    )

    mock_sleep.assert_called()


@patch("time.sleep")
@patch("requests.get")
def test_fetch_shopify_orders_http_429_retry(mock_get, mock_sleep, tmp_path):
    output_file = tmp_path / "retry.json"

    resp_429 = MagicMock()
    resp_429.status_code = 429
    resp_429.headers = {"Retry-After": "1.0"}

    resp_200 = MagicMock()
    resp_200.status_code = 200
    resp_200.json.return_value = {"orders": [{"id": 777}]}
    resp_200.headers = {"X-Shopify-Shop-Api-Call-Limit": "15/40"}

    mock_get.side_effect = [resp_429, resp_200]

    orders = fetch_shopify_orders(
        shop_name="test-store",
        access_token="shpat_secret",
        output_path=str(output_file),
    )

    assert len(orders) == 1
    assert orders[0]["id"] == 777
    assert mock_get.call_count == 2
    mock_sleep.assert_called_with(1.0)


def test_fetch_shopify_orders_missing_credentials(monkeypatch):
    monkeypatch.delenv("SHOPIFY_SHOP_NAME", raising=False)
    monkeypatch.delenv("SHOPIFY_ACCESS_TOKEN", raising=False)

    with pytest.raises(ValueError, match="Shopify credentials missing"):
        fetch_shopify_orders(shop_name="", access_token="")


@patch("requests.get")
def test_extract_all_orders_alias(mock_get, tmp_path):
    output_file = tmp_path / "alias.json"
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"orders": [{"id": 999}]}
    mock_response.headers = {}
    mock_get.return_value = mock_response

    orders = extract_all_orders(
        shop_name="alias-shop",
        access_token="tok",
        output_path=str(output_file),
    )

    assert len(orders) == 1
    assert orders[0]["id"] == 999
