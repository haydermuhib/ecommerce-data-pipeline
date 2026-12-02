"""Shopify product catalog extractor.

Fetches product and variant metadata from the Shopify Admin REST API
and normalizes records for downstream order simulation.
"""

from typing import Any
import requests
from dotenv import load_dotenv

from src.ingestion.shopify_client import resolve_shopify_context

load_dotenv()


def parse_product_variants(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten products payload into a list of normalized variant dictionaries.

    Args:
        payload: JSON dictionary returned by Shopify products API.

    Returns:
        List of dictionaries containing product and variant metadata.
    """
    parsed: list[dict[str, Any]] = []
    products = payload.get("products", [])
    for product in products:
        product_id = product.get("id")
        product_title = product.get("title", "")
        for variant in product.get("variants", []):
            raw_price = variant.get("price")
            try:
                price = float(raw_price) if raw_price is not None else 0.0
            except (ValueError, TypeError):
                price = 0.0

            raw_inventory = variant.get("inventory_quantity")
            try:
                inventory = int(raw_inventory) if raw_inventory is not None else 0
            except (ValueError, TypeError):
                inventory = 0

            parsed.append({
                "product_id": product_id,
                "variant_id": variant.get("id"),
                "product_title": product_title,
                "variant_title": variant.get("title", ""),
                "price": price,
                "inventory_quantity": inventory
            })
    return parsed


def fetch_catalog(
    shop_name: str | None = None,
    access_token: str | None = None,
    api_version: str | None = None
) -> list[dict[str, Any]]:
    """Fetch product catalog from Shopify Admin REST API.

    Args:
        shop_name: Shopify store name or myshopify domain.
        access_token: Admin API access token.
        api_version: Shopify API release version.

    Returns:
        List of extracted product variants.
    """
    clean_shop, resolved_version, headers = resolve_shopify_context(
        shop_name, access_token, api_version
    )
    url = f"https://{clean_shop}.myshopify.com/admin/api/{resolved_version}/products.json?limit=250"

    response = requests.get(url, headers=headers, timeout=15)
    response.raise_for_status()
    return parse_product_variants(response.json())
