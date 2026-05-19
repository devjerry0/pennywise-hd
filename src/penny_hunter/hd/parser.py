from typing import Any

from ..models import Observation, Sku


def _price_ending(price: float) -> str:
    return f".{int(round(price * 100)) % 100:02d}"


def _coerce_price(pricing: dict[str, Any] | None) -> float | None:
    if not pricing:
        return None
    # MAP-protected items (Minimum Advertised Price) have value=null +
    # mapAboveOriginalPrice=true + message="see final price in cart". HD legally
    # can't display the price publicly. Skip — we can't trust anything we'd compute.
    if pricing.get("mapAboveOriginalPrice") and pricing.get("value") is None:
        return None
    clearance = pricing.get("clearance") or {}
    for candidate in (clearance.get("value"), pricing.get("value")):
        if candidate is None:
            continue
        try:
            return float(candidate)
        except (TypeError, ValueError):
            continue
    return None


def _category_from_path(path: Any) -> tuple[str | None, str | None]:
    if not path:
        return None, None
    if isinstance(path, str):
        return path.split("/")[-1] or None, path
    if isinstance(path, list) and path:
        leaves = [str(p) for p in path if p is not None]
        if not leaves:
            return None, None
        return leaves[-1], "/".join(leaves)
    return None, None


def _build_pair(product: dict[str, Any], store_id: str) -> tuple[Sku, Observation] | None:
    if not isinstance(product, dict):
        return None
    item_id = product.get("itemId")
    identifiers = product.get("identifiers") or {}
    sku_id = identifiers.get("storeSkuNumber") or item_id
    if not sku_id:
        return None
    sku_id = str(sku_id)

    price = _coerce_price(product.get("pricing"))
    if price is None:
        return None

    category, category_path = _category_from_path(product.get("categoryPath"))

    sku = Sku(
        sku=sku_id,
        upc=identifiers.get("upc"),
        item_id=str(item_id) if item_id is not None else None,
        title=identifiers.get("productLabel"),
        brand=identifiers.get("brandName"),
        category=category,
        category_path=category_path,
    )

    fulfillment = product.get("fulfillment") or {}
    inventory = fulfillment.get("inventory") or {}
    info = product.get("info") or {}
    inventory_status = inventory.get("status")
    if info.get("hasNoHome"):
        inventory_status = "no_home"

    observation = Observation(
        sku=sku_id,
        store_id=str(store_id),
        price=price,
        price_ending=_price_ending(price),
        inventory_status=inventory_status,
        bay=fulfillment.get("bayLocation"),
        aisle=fulfillment.get("aisleLocation"),
    )
    return sku, observation


def parse_search_response(payload: dict) -> list[tuple[Sku, Observation]]:
    if not isinstance(payload, dict):
        return []
    data = payload.get("data") or {}
    search = data.get("searchModel") or {}
    products = search.get("products") or []
    store_id = (search.get("searchReport") or {}).get("storeId") or ""

    out: list[tuple[Sku, Observation]] = []
    for product in products:
        pair = _build_pair(product, store_id)
        if pair is not None:
            out.append(pair)
    return out


def parse_product_response(payload: dict, store_id: str) -> tuple[Sku, Observation] | None:
    if not isinstance(payload, dict):
        return None
    data = payload.get("data") or {}
    product = data.get("product") or data.get("productClientOnlyProduct")
    if not product:
        return None
    return _build_pair(product, store_id)
