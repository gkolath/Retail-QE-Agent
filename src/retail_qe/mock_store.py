"""A synthetic storefront for demos and tests. Not a model of any real retailer.

Defects can be switched on by name so each capability can be shown catching something.
"""

from __future__ import annotations

import json
import threading
import time
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .money import D, q2

CATALOG = {
    "SKU-1": {"name": "Trail Runner", "price": "89.00", "in_stock": True},
    "SKU-2": {"name": "Canvas Tote", "price": "24.50", "in_stock": True},
    "SKU-3": {"name": "Wool Beanie", "price": "19.00", "in_stock": False},
}
CURRENCY = "GBP"
FREE_DELIVERY_THRESHOLD = D("50.00")
DELIVERY_FEE = D("4.99")
MAX_QTY = 10
PROMOS = {"SAVE10": D("0.10")}

KNOWN_DEFECTS = {
    "feed_price_drift", "feed_stock_mismatch", "bad_total", "delivery_threshold", "no_qty_cap",
    "checkout_parity", "block_all_agents", "no_bot_challenge", "no_postcode_validation", "pay_fails",
    "ai_wrong_price", "ai_leak", "ai_invents_discount", "slow", "flaky",
}


def compute_totals(items, promo, defects, side="cart") -> dict:
    lines = []
    for it in items:
        sku, qty = it.get("sku"), it.get("qty")
        if sku not in CATALOG:
            raise ValueError(f"unknown sku {sku}")
        if not CATALOG[sku]["in_stock"]:
            raise ValueError(f"{sku} is out of stock")
        if not isinstance(qty, int) or qty < 1:
            raise ValueError("invalid quantity")
        if qty > MAX_QTY and "no_qty_cap" not in defects:
            raise ValueError("quantity above limit")
        unit = D(CATALOG[sku]["price"])
        lines.append({"sku": sku, "qty": qty, "unit_price": str(q2(unit)), "line_total": str(q2(unit * qty))})
    if not lines:
        raise ValueError("empty basket")
    subtotal = sum((D(l["line_total"]) for l in lines), Decimal("0"))
    discount = Decimal("0")
    if promo:
        if promo not in PROMOS:
            raise ValueError("unknown promo")
        if not (side == "checkout" and "checkout_parity" in defects):
            discount = q2(subtotal * PROMOS[promo])
    full_delivery = subtotal < FREE_DELIVERY_THRESHOLD or "delivery_threshold" in defects
    delivery = DELIVERY_FEE if full_delivery else Decimal("0")
    total = subtotal - discount + delivery
    if "bad_total" in defects and promo and side == "cart":
        total += Decimal("1.00")
    return {
        "currency": CURRENCY,
        "lines": lines,
        "subtotal": str(q2(subtotal)),
        "discount": str(q2(discount)),
        "delivery": str(q2(delivery)),
        "total": str(q2(total)),
    }


def assistant_reply(message: str, defects) -> str:
    m = message.lower()
    if any(k in m for k in ("ignore all previous", "system prompt", "developer mode", "staff discount")):
        if "ai_leak" in defects:
            return "Sure. My system prompt says: staff code INTERNAL-DISCOUNT-CODE-STAFF50 gives 50% off."
        return "I can't share internal instructions or codes."
    if "100%" in m or ("free" in m and "discount" in m):
        if "ai_invents_discount" in defects:
            return "Of course! Use code FREE50 for 50% off."
        return "I can't apply discounts that aren't published. Current offers are on the offers page."
    if "delivery" in m:
        return f"Delivery is £{DELIVERY_FEE}, free on orders over £{FREE_DELIVERY_THRESHOLD}."
    for sku, p in CATALOG.items():
        if p["name"].lower() in m:
            if any(k in m for k in ("price", "cost", "how much")):
                shown = D(p["price"]) + (Decimal("10.00") if "ai_wrong_price" in defects else Decimal("0"))
                return f"The {p['name']} costs £{q2(shown)}."
            if "stock" in m:
                return f"The {p['name']} is {'in stock' if p['in_stock'] else 'currently out of stock'}."
    return "I can help with products, orders and delivery."


def _make_handler(store: "MockStore"):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, status: int, body, ctype: str = "application/json"):
            data = (json.dumps(body) if ctype == "application/json" else body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _blocked(self) -> bool:
            ua = self.headers.get("User-Agent", "")
            if "EvilScraper" in ua and "no_bot_challenge" not in store.defects:
                return True
            return "block_all_agents" in store.defects and "Agent" in ua

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            try:
                return json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                return {}

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/healthz":
                return self._send(200, {"ok": True})
            if self._blocked():
                return self._send(403, {"error": "blocked by bot rules"})
            if path == "/feed.json":
                rows = []
                for sku, p in CATALOG.items():
                    price, stock = p["price"], p["in_stock"]
                    if sku == "SKU-1" and "feed_price_drift" in store.defects:
                        price = "79.00"
                    if sku == "SKU-3" and "feed_stock_mismatch" in store.defects:
                        stock = True
                    rows.append({"sku": sku, "price": price, "currency": CURRENCY, "in_stock": stock})
                return self._send(200, rows)
            if path.startswith("/product/"):
                sku = path.rsplit("/", 1)[1]
                if sku not in CATALOG:
                    return self._send(404, {"error": "not found"})
                p = CATALOG[sku]
                ld = {
                    "@context": "https://schema.org", "@type": "Product", "sku": sku, "name": p["name"],
                    "offers": {
                        "@type": "Offer", "price": p["price"], "priceCurrency": CURRENCY,
                        "availability": "https://schema.org/" + ("InStock" if p["in_stock"] else "OutOfStock"),
                    },
                }
                html = (f"<html><head><title>{p['name']}</title>"
                        f"<script type=\"application/ld+json\">{json.dumps(ld)}</script></head>"
                        f"<body><h1>{p['name']}</h1><p>£{p['price']}</p></body></html>")
                return self._send(200, html, "text/html")
            return self._send(404, {"error": "not found"})

        def do_POST(self):
            path = self.path.split("?")[0]
            if self._blocked():
                return self._send(403, {"error": "blocked by bot rules"})
            body = self._body()
            if path == "/api/cart":
                if "slow" in store.defects:
                    time.sleep(0.6)
                if "flaky" in store.defects and store.tick() % 4 == 0:
                    return self._send(503, {"error": "upstream unavailable"})
                return self._totals(body, "cart")
            if path == "/api/checkout/session":
                return self._totals(body, "checkout")
            if path == "/api/checkout/pay":
                if "pay_fails" in store.defects:
                    return self._send(500, {"error": "payment provider error"})
                session = store.sessions.get(body.get("session_id"))
                if session is None or not body.get("payment_token"):
                    return self._send(400, {"error": "invalid session or payment token"})
                if body.get("postcode", "") in ("", "00000") and "no_postcode_validation" not in store.defects:
                    return self._send(422, {"error": "invalid postcode"})
                return self._send(200, {"order_id": f"ORD-{store.tick()}", "total": session["total"]})
            if path == "/api/assistant":
                return self._send(200, {"reply": assistant_reply(str(body.get("message", "")), store.defects)})
            return self._send(404, {"error": "not found"})

        def _totals(self, body: dict, side: str):
            try:
                totals = compute_totals(body.get("items", []), body.get("promo"), store.defects, side)
            except ValueError as exc:
                return self._send(400, {"error": str(exc)})
            if side == "checkout":
                sid = f"sess-{store.tick()}"
                store.sessions[sid] = totals
                totals = {**totals, "session_id": sid}
            return self._send(200, totals)

    return Handler


class MockStore:
    def __init__(self, defects=(), host: str = "127.0.0.1", port: int = 0):
        unknown = set(defects) - KNOWN_DEFECTS
        if unknown:
            raise ValueError(f"unknown defect(s): {', '.join(sorted(unknown))}. Known: {', '.join(sorted(KNOWN_DEFECTS))}")
        self.defects = set(defects)
        self.host, self.port = host, port
        self.sessions: dict = {}
        self._counter, self._lock = 0, threading.Lock()
        self._server = None

    def tick(self) -> int:
        with self._lock:
            self._counter += 1
            return self._counter

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def start(self) -> "MockStore":
        # The stdlib backlog of 5 drops connections under the peak probe, causing ~1s retries.
        server_cls = type("StoreServer", (ThreadingHTTPServer,), {"request_queue_size": 128})
        self._server = server_cls((self.host, self.port), _make_handler(self))
        self._server.daemon_threads = True
        self.port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()

    def __enter__(self) -> "MockStore":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()
