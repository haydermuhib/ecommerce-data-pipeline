import sys
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.seeding.catalog import parse_product_variants, fetch_catalog


def test_parse_product_variants_extracts_required_fields():
    mock_payload = {
        "products": [
            {
                "id": 1001,
                "title": "Minimalist T-Shirt",
                "product_type": "Apparel",
                "variants": [
                    {"id": 5001, "price": "29.00", "title": "Black / M", "inventory_quantity": 50},
                    {"id": 5002, "price": "29.00", "title": "White / L", "inventory_quantity": 30}
                ]
            },
            {
                "id": 1002,
                "title": "Canvas Backpack",
                "product_type": "Accessories",
                "variants": [
                    {"id": 5003, "price": "79.00", "title": "Default", "inventory_quantity": 15}
                ]
            }
        ]
    }

    result = parse_product_variants(mock_payload)
    assert len(result) == 3
    assert result[0] == {
        "product_id": 1001,
        "variant_id": 5001,
        "product_title": "Minimalist T-Shirt",
        "variant_title": "Black / M",
        "price": 29.0,
        "inventory_quantity": 50
    }
    assert result[2]["price"] == 79.0


def test_parse_product_variants_handles_missing_and_corrupt_values():
    mock_payload = {
        "products": [
            {
                "id": 1003,
                "title": "Novelty Mug",
                "variants": [
                    {"id": 5004, "price": None, "title": "Blue", "inventory_quantity": "invalid"},
                    {"id": 5005, "title": "Red"}
                ]
            }
        ]
    }

    result = parse_product_variants(mock_payload)
    assert len(result) == 2
    assert result[0]["price"] == 0.0
    assert result[0]["inventory_quantity"] == 0
    assert result[1]["price"] == 0.0
    assert result[1]["inventory_quantity"] == 0


def test_fetch_catalog_success():
    mock_payload = {
        "products": [
            {
                "id": 2001,
                "title": "Ceramic Mug",
                "variants": [
                    {"id": 6001, "price": "14.50", "title": "White", "inventory_quantity": 100}
                ]
            }
        ]
    }

    mock_resp = MagicMock()
    mock_resp.json.return_value = mock_payload
    mock_resp.raise_for_status.return_value = None

    with patch("requests.get", return_value=mock_resp) as mock_get:
        result = fetch_catalog("my-shop.myshopify.com", "shpat_mock_token_123", "2024-07")

        assert len(result) == 1
        assert result[0]["product_id"] == 2001
        assert result[0]["variant_id"] == 6001
        assert result[0]["price"] == 14.50

        mock_get.assert_called_once_with(
            "https://my-shop.myshopify.com/admin/api/2024-07/products.json?limit=250",
            headers={
                "X-Shopify-Access-Token": "shpat_mock_token_123",
                "Content-Type": "application/json"
            },
            timeout=15
        )


def test_fetch_catalog_uses_env_vars():
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"products": []}
    mock_resp.raise_for_status.return_value = None

    with patch.dict(
        "os.environ",
        {
            "SHOPIFY_SHOP_NAME": "env-shop",
            "SHOPIFY_ACCESS_TOKEN": "env-token",
            "SHOPIFY_API_VERSION": "2024-07"
        }
    ), patch("requests.get", return_value=mock_resp) as mock_get:
        result = fetch_catalog()
        assert result == []
        mock_get.assert_called_once_with(
            "https://env-shop.myshopify.com/admin/api/2024-07/products.json?limit=250",
            headers={
                "X-Shopify-Access-Token": "env-token",
                "Content-Type": "application/json"
            },
            timeout=15
        )


def test_fetch_catalog_raises_error_when_credentials_missing():
    with patch.dict("os.environ", {}, clear=True):
        with pytest.raises(ValueError, match="Shopify credentials missing"):
            fetch_catalog(shop_name=None, access_token=None)
