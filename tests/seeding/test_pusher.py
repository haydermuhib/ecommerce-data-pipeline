import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, call, patch
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.seeding.pusher import (
    parse_rate_limit_header,
    push_orders,
    push_orders_dry_run,
    push_orders_live,
)


def test_parse_rate_limit_header_valid():
    current, max_limit = parse_rate_limit_header("32/40")
    assert current == 32
    assert max_limit == 40

    c_zero, m_zero = parse_rate_limit_header("0/40")
    assert c_zero == 0
    assert m_zero == 40

    c_full, m_full = parse_rate_limit_header("40/40")
    assert c_full == 40
    assert m_full == 40


def test_parse_rate_limit_header_invalid_or_none():
    c_none, m_none = parse_rate_limit_header(None)
    assert c_none == 0
    assert m_none == 40

    c_empty, m_empty = parse_rate_limit_header("")
    assert c_empty == 0
    assert m_empty == 40

    c_invalid, m_invalid = parse_rate_limit_header("invalid_header")
    assert c_invalid == 0
    assert m_invalid == 40

    c_chars, m_chars = parse_rate_limit_header("abc/def")
    assert c_chars == 0
    assert m_chars == 40


def test_push_orders_dry_run(tmp_path):
    mock_orders = [
        {"order": {"id": 1, "total_price": "50.00"}},
        {"order": {"id": 2, "total_price": "120.00"}},
    ]
    output_file = tmp_path / "orders.json"
    pushed_count = push_orders_dry_run(mock_orders, filepath=str(output_file))

    assert pushed_count == 2
    assert output_file.exists()

    with open(output_file, "r", encoding="utf-8") as f:
        loaded = json.load(f)
    assert loaded == mock_orders


def test_push_orders_dry_run_nested_directory(tmp_path):
    mock_orders = [{"order": {"id": 10}}]
    nested_path = tmp_path / "deep" / "nested" / "dir" / "orders.json"
    pushed_count = push_orders_dry_run(mock_orders, filepath=str(nested_path))

    assert pushed_count == 1
    assert nested_path.exists()


@patch("src.seeding.pusher.time.sleep")
@patch("src.seeding.pusher.requests.post")
def test_push_orders_live_success(mock_post, mock_sleep):
    mock_response = MagicMock()
    mock_response.status_code = 201
    mock_response.headers = {"X-Shopify-Shop-Api-Call-Limit": "5/40"}
    mock_post.return_value = mock_response

    orders = [{"order": {"line_items": [{"id": 1}]}}]
    result = push_orders_live(
        orders=orders,
        shop_name="my-test-store.myshopify.com",
        access_token="shpat_test123",
        api_version="2024-07",
    )

    assert result == 1
    assert mock_post.call_count == 1
    call_args, call_kwargs = mock_post.call_args
    assert call_args[0] == "https://my-test-store.myshopify.com/admin/api/2024-07/orders.json"
    assert call_kwargs["headers"]["X-Shopify-Access-Token"] == "shpat_test123"
    assert call_kwargs["json"] == orders[0]
    # Bucket <= 32: normal pacing sleep
    mock_sleep.assert_called_with(0.3)


@patch("src.seeding.pusher.time.sleep")
@patch("src.seeding.pusher.requests.post")
def test_push_orders_live_throttles_when_bucket_high(mock_post, mock_sleep):
    mock_response = MagicMock()
    mock_response.status_code = 201
    mock_response.headers = {"X-Shopify-Shop-Api-Call-Limit": "35/40"}
    mock_post.return_value = mock_response

    orders = [{"order": {"id": 1}}]
    result = push_orders_live(
        orders=orders,
        shop_name="test-store",
        access_token="token_abc",
    )

    assert result == 1
    assert mock_sleep.call_count >= 1
    # Check that high bucket triggers longer throttle sleep >= 1.0s
    slept_times = [call.args[0] for call in mock_sleep.call_args_list]
    assert any(s >= 1.0 for s in slept_times)


@patch("src.seeding.pusher.time.sleep")
@patch("src.seeding.pusher.requests.post")
def test_push_orders_live_handles_429_retry_after(mock_post, mock_sleep):
    rate_limited_response = MagicMock()
    rate_limited_response.status_code = 429
    rate_limited_response.headers = {"Retry-After": "2.5"}

    success_response = MagicMock()
    success_response.status_code = 201
    success_response.headers = {"X-Shopify-Shop-Api-Call-Limit": "20/40"}

    mock_post.side_effect = [rate_limited_response, success_response]

    orders = [{"order": {"id": 99}}]
    result = push_orders_live(
        orders=orders,
        shop_name="test-store",
        access_token="token_xyz",
    )

    assert result == 1
    assert mock_post.call_count == 2
    slept_times = [call.args[0] for call in mock_sleep.call_args_list]
    assert 2.5 in slept_times


@patch("src.seeding.pusher.time.sleep")
@patch("src.seeding.pusher.requests.post")
def test_push_orders_live_tracks_failures_and_max_orders(mock_post, mock_sleep):
    resp_success = MagicMock()
    resp_success.status_code = 201
    resp_success.headers = {"X-Shopify-Shop-Api-Call-Limit": "10/40"}

    resp_fail = MagicMock()
    resp_fail.status_code = 422
    resp_fail.text = "Unprocessable Entity"
    resp_fail.headers = {"X-Shopify-Shop-Api-Call-Limit": "11/40"}

    mock_post.side_effect = [resp_success, resp_fail, resp_success]

    orders = [{"order": {"id": 1}}, {"order": {"id": 2}}, {"order": {"id": 3}}]
    # Limit to max_orders=2
    result = push_orders_live(
        orders=orders,
        shop_name="test-store",
        access_token="token_xyz",
        max_orders=2,
    )

    # 1 success out of 2 executed
    assert result == 1
    assert mock_post.call_count == 2


def test_push_orders_live_missing_credentials(monkeypatch):
    monkeypatch.delenv("SHOPIFY_SHOP_NAME", raising=False)
    monkeypatch.delenv("SHOPIFY_ACCESS_TOKEN", raising=False)

    with pytest.raises(ValueError, match="Shopify credentials missing"):
        push_orders_live(orders=[], shop_name=None, access_token=None)


def test_push_orders_dispatcher_dry_run(tmp_path):
    mock_orders = [{"order": {"id": 1}}]
    target_path = tmp_path / "dry_run_orders.json"

    result = push_orders(
        orders=mock_orders,
        dry_run=True,
        filepath=str(target_path),
    )

    assert result["success"] == 1
    assert result["failed"] == 0
    assert result["total"] == 1
    assert target_path.exists()


@patch("src.seeding.pusher.push_orders_live")
def test_push_orders_dispatcher_live(mock_push_live):
    mock_push_live.return_value = 5
    mock_orders = [{"order": {"id": i}} for i in range(5)]

    result = push_orders(
        orders=mock_orders,
        shop_name="store",
        access_token="token",
        dry_run=False,
    )

    assert result["success"] == 5
    assert result["total"] == 5
    assert mock_push_live.call_count == 1


@patch("src.seeding.pusher.time.sleep")
@patch("src.seeding.pusher.requests.delete")
def test_delete_orders_live(mock_delete, mock_sleep):
    from src.seeding.pusher import delete_orders_live

    mock_resp_ok = MagicMock(status_code=200, headers={"X-Shopify-Shop-Api-Call-Limit": "1/40"})
    mock_resp_fail = MagicMock(status_code=404, text="Not Found", headers={"X-Shopify-Shop-Api-Call-Limit": "2/40"})
    mock_delete.side_effect = [mock_resp_ok, mock_resp_fail]

    deleted = delete_orders_live([101, 102], shop_name="my-store", access_token="token")
    assert deleted == 1
    assert mock_delete.call_count == 2
    assert "orders/101.json" in mock_delete.call_args_list[0].args[0]
