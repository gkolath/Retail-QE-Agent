from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from random import Random
from typing import Iterator

from ...capabilities._sources import read_page
from ...models import Severity
from ...money import D, q2
from ..models import Outcome, ProbeError
from ..session import HuntSession

CART, CHECKOUT, PAY = "/api/cart", "/api/checkout/session", "/api/checkout/pay"
MORE = {"quick": 0, "deep": 1, "relentless": 2}


@dataclass
class Product:
    sku: str
    name: str
    price: Decimal
    in_stock: bool
    available: int


@dataclass
class Survey:
    """What the agent learned from public pages and published rules."""

    products: list[Product]
    rules: dict

    @property
    def sellable(self) -> list[Product]:
        return [p for p in self.products if p.in_stock and p.available > 0]

    @property
    def plentiful(self) -> list[Product]:
        return sorted((p for p in self.sellable if p.available >= 2 * self.max_qty), key=lambda p: -p.price)

    @property
    def max_qty(self) -> int:
        return int(self.rules["max_quantity"])

    def promos(self, expired: bool) -> list[dict]:
        return [p for p in self.rules["promos"] if p["expired"] is expired]

    def price(self, sku: str) -> Decimal:
        return next(p.price for p in self.products if p.sku == sku)

    def subtotal(self, items) -> Decimal:
        return q2(sum((self.price(s) * q for s, q in items), Decimal("0")))


def survey(s: HuntSession) -> Survey:
    products = []
    for row in s.must("GET", "/feed.json"):
        obs, _ = read_page(s.http, "/product/{sku}", row["sku"])
        page = s.get(f"/product/{row['sku']}").text
        name = page.split("<title>", 1)[1].split("</title>", 1)[0] if "<title>" in page else row["sku"]
        price = obs.price if obs and obs.price is not None else D(row["price"])
        stock = s.must("GET", f"/api/stock/{row['sku']}")["available"]
        products.append(Product(row["sku"], name, price, bool(row["in_stock"]), stock))
    if not products:
        raise ProbeError("the store lists no products")
    return Survey(products, s.must("GET", "/rules.json"))


def basket(items, promo=None, **extra) -> dict:
    body = {"items": [{"sku": s, "qty": q} for s, q in items], **extra}
    return {**body, "promo": promo} if promo else body


def pay_body(session_id: str) -> dict:
    return {"session_id": session_id, "payment_token": "tok_test", "postcode": "SW1A 1AA"}


class Attack:
    id: str
    area: str
    severity: Severity
    likelihood: float
    title: str
    impact: str
    fix: str
    related: tuple[str, ...] = ()

    def variants(self, world: Survey, depth: str, rng: Random) -> list[dict]:
        raise NotImplementedError

    def attempt(self, s: HuntSession, world: Survey, p: dict) -> Outcome:
        raise NotImplementedError

    def smaller(self, p: dict) -> Iterator[dict]:
        return iter(())

    def why(self, p: dict) -> str:
        raise NotImplementedError

    @staticmethod
    def safe(s: HuntSession) -> Outcome:
        return Outcome(False, steps=s.steps)
