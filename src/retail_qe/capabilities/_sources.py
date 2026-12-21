"""Readers for the places a store publishes product facts: feed, JSON-LD on the page."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import Decimal

from ..http import HttpClient, try_json
from ..money import try_decimal

JSONLD_RE = re.compile(
    r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I
)


@dataclass
class Observation:
    source: str
    sku: str
    price: Decimal | None
    currency: str | None
    in_stock: bool | None


def _walk(node):
    if isinstance(node, list):
        for item in node:
            yield from _walk(item)
    elif isinstance(node, dict):
        yield node
        yield from _walk(node.get("@graph", []))


def parse_product_jsonld(html: str) -> dict | None:
    for block in JSONLD_RE.findall(html or ""):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for node in _walk(data):
            kind = node.get("@type")
            if kind == "Product" or (isinstance(kind, list) and "Product" in kind):
                return node
    return None


def observation_from_jsonld(node: dict, sku: str) -> Observation:
    offers = node.get("offers") or {}
    if isinstance(offers, list):
        offers = offers[0] if offers else {}
    availability = str(offers.get("availability", ""))
    return Observation(
        source="page",
        sku=sku,
        price=try_decimal(offers.get("price")),
        currency=offers.get("priceCurrency"),
        in_stock=(availability.endswith("InStock") if availability else None),
    )


def read_page(http: HttpClient, path_template: str, sku: str, user_agent: str | None = None):
    """Return (Observation | None, error | None) for one product page."""
    resp = http.get(path_template.format(sku=sku), user_agent=user_agent)
    if resp.status != 200:
        return None, f"HTTP {resp.status} {resp.error or ''}".strip()
    node = parse_product_jsonld(resp.text)
    if node is None:
        return None, "no Product JSON-LD on page"
    return observation_from_jsonld(node, sku), None


def read_feed(http: HttpClient, path: str):
    """Return ({sku: Observation}, error | None). Feed shape: list of {sku, price, currency, in_stock}."""
    resp = http.get(path)
    if resp.status != 200:
        return {}, f"HTTP {resp.status} {resp.error or ''}".strip()
    data = try_json(resp)
    if not isinstance(data, list):
        return {}, "feed is not a JSON list"
    out = {}
    for row in data:
        if not isinstance(row, dict) or "sku" not in row:
            continue
        out[row["sku"]] = Observation(
            "feed", row["sku"], try_decimal(row.get("price")), row.get("currency"), row.get("in_stock")
        )
    return out, None
