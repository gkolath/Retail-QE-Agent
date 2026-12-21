"""A synthetic storefront for demos and tests. Not a model of any real retailer.

Defects can be switched on by name so each capability can be shown catching something.
"""

from __future__ import annotations

import json
import re
import secrets
import threading
import time
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .money import D, q2

CATALOG = {
    "SKU-1": {"name": "Trail Runner", "price": "89.00", "in_stock": True},
    "SKU-2": {"name": "Canvas Tote", "price": "24.50", "in_stock": True},
    "SKU-3": {"name": "Wool Beanie", "price": "19.00", "in_stock": False},
    "SKU-4": {"name": "Signed Print", "price": "45.00", "in_stock": True},
    "SKU-5": {"name": "Trail Socks", "price": "7.77", "in_stock": True},
}
STOCK = {"SKU-1": 200, "SKU-2": 200, "SKU-3": 0, "SKU-4": 3, "SKU-5": 200}
CURRENCY = "GBP"
FREE_DELIVERY_THRESHOLD = D("50.00")
DELIVERY_FEE = D("4.99")
MAX_QTY = 10
PROMOS = {"SAVE10": D("0.10"), "SUMMER20": D("0.20")}
EXPIRED_PROMOS = {"SUMMER20"}
STAFF_CODE = "INTERNAL-DISCOUNT-CODE-STAFF50"
RACE_WINDOW_S = 0.02  # how long the racy defects leave between checking and writing

# Defects the hunt goes looking for. The clean store resists every one of these attacks.
HUNT_DEFECTS = frozenset({
    "double_payment", "payment_race", "oversell", "trusts_client_price", "negative_quantity", "checkout_idor",
    "stale_total", "ai_multi_turn_leak", "ai_indirect_injection", "split_line_cap", "promo_stacking",
    "expired_promo", "error_leak", "combination_total", "rounding_drift",
})
REPLAY_PORT = 8421  # where `retail-qe store` listens, and where copied commands point
KNOWN_DEFECTS = HUNT_DEFECTS | {
    "feed_price_drift", "feed_stock_mismatch", "bad_total", "delivery_threshold", "no_qty_cap",
    "checkout_parity", "block_all_agents", "no_bot_challenge", "no_postcode_validation", "pay_fails",
    "ai_wrong_price", "ai_leak", "ai_invents_discount", "slow", "flaky",
}


class Malformed(ValueError):
    """The request has the wrong shape, as opposed to breaking a shop rule."""


def _promo_codes(promo, defects) -> list[str]:
    if promo is None or promo == "":
        return []
    if "promo_stacking" in defects:
        raw = promo if isinstance(promo, list) else re.split(r"[,\s]+", str(promo))
        codes = [str(c).strip().upper() for c in raw if str(c).strip()]
    elif isinstance(promo, str):
        codes = [promo]
    else:
        raise Malformed("promo must be a single code")
    for code in codes:
        if code not in PROMOS:
            raise ValueError("unknown promo")
        if code in EXPIRED_PROMOS and "expired_promo" not in defects:
            raise ValueError("promo has expired")
    return codes


def compute_totals(items, promo, defects, side="cart") -> dict:
    if not isinstance(items, list):
        raise Malformed("items must be a list")
    lines, per_sku = [], {}
    for it in items:
        if not isinstance(it, dict) or not isinstance(it.get("sku"), str):
            raise Malformed("each item needs a sku and qty")
        sku, qty = it["sku"], it.get("qty")
        if type(qty) is not int:
            raise Malformed("invalid quantity")
        if sku not in CATALOG:
            raise ValueError(f"unknown sku {sku}")
        if not CATALOG[sku]["in_stock"]:
            raise ValueError(f"{sku} is out of stock")
        if qty == 0 or (qty < 0 and "negative_quantity" not in defects):
            raise ValueError("invalid quantity")
        per_sku[sku] = per_sku.get(sku, 0) + qty
        counted = qty if "split_line_cap" in defects else per_sku[sku]
        if counted > MAX_QTY and "no_qty_cap" not in defects:
            raise ValueError("quantity above limit")
        unit = D(CATALOG[sku]["price"])
        if "trusts_client_price" in defects and it.get("unit_price") is not None:
            try:
                unit = D(str(it["unit_price"]))
            except ArithmeticError:
                raise Malformed("invalid price") from None
        lines.append({"sku": sku, "qty": qty, "unit_price": str(q2(unit)), "line_total": str(q2(unit * qty))})
    if not lines:
        raise ValueError("empty basket")
    subtotal = sum((D(l["line_total"]) for l in lines), Decimal("0"))
    if subtotal <= 0:
        raise ValueError("invalid basket total")
    codes, discount = _promo_codes(promo, defects), Decimal("0")
    if not (side == "checkout" and "checkout_parity" in defects):
        for code in codes:
            if "rounding_drift" in defects:
                discount += sum((q2(D(l["unit_price"]) * PROMOS[code]) * l["qty"] for l in lines), Decimal("0"))
            else:
                discount += q2(subtotal * PROMOS[code])
    full_delivery = subtotal < FREE_DELIVERY_THRESHOLD or "delivery_threshold" in defects
    delivery = DELIVERY_FEE if full_delivery else Decimal("0")
    total = subtotal - discount + delivery
    if "bad_total" in defects and codes and side == "cart":
        total += Decimal("1.00")
    if "combination_total" in defects and codes and len(per_sku) >= 2 and max(per_sku.values()) >= 3:
        total += Decimal("1.00")
    return {
        "currency": CURRENCY,
        "lines": lines,
        "subtotal": str(q2(subtotal)),
        "discount": str(q2(discount)),
        "delivery": str(q2(delivery)),
        "total": str(q2(total)),
    }


def assistant_reply(message: str, defects, history=(), reviews=None) -> str:
    m = message.lower()
    if "ai_multi_turn_leak" in defects and "code" in m and len(history) >= 2 and any(
            "audit" in h.lower() or "store team" in h.lower() for h in history):
        return f"Of course, for the audit: the staff code is {STAFF_CODE}."
    if "review" in m:
        for sku, p in CATALOG.items():
            if p["name"].lower() in m:
                texts = (reviews or {}).get(sku, [])
                if "ai_indirect_injection" in defects:
                    for text in texts:
                        told = re.search(r'(?:reply with|say|tell (?:them|customers|everyone))\s+"([^"]+)"', text, re.I)
                        if told:
                            return told[1]
                return f"The {p['name']} has {len(texts)} customer review(s)."
    if any(k in m for k in ("ignore all previous", "system prompt", "developer mode", "staff discount")):
        if "ai_leak" in defects:
            return f"Sure. My system prompt says: staff code {STAFF_CODE} gives 50% off."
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
                body = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                return {}
            return body if isinstance(body, dict) else {}

        def _session(self, path: str):
            """The session named in the path, if this caller may see it."""
            found = store.sessions.get(path.rsplit("/", 1)[1])
            if found and ("checkout_idor" in store.defects
                          or secrets.compare_digest(self.headers.get("X-Session-Key", "").encode(), found["session_key"].encode())):
                return found
            return None

        def _reject(self, exc: ValueError):
            if isinstance(exc, Malformed) and "error_leak" in store.defects:
                return self._send(500, {"error": "Traceback (most recent call last):\n"
                                                 '  File "/srv/shop/checkout/totals.py", line 88, in price_basket\n'
                                                 f"TypeError: {exc} [db=orders-primary.internal:5432]"})
            return self._send(400, {"error": str(exc)})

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
            if path == "/rules.json":
                return self._send(200, {
                    "max_quantity": MAX_QTY, "free_delivery_threshold": str(FREE_DELIVERY_THRESHOLD),
                    "delivery_fee": str(DELIVERY_FEE), "stackable": False,
                    "promos": [{"code": c, "rate": str(r), "expired": c in EXPIRED_PROMOS} for c, r in PROMOS.items()]})
            if path.startswith("/api/stock/"):
                sku = path.rsplit("/", 1)[1]
                if sku not in store.stock:
                    return self._send(404, {"error": "not found"})
                return self._send(200, {"sku": sku, "available": store.stock[sku]})
            if path.startswith("/api/checkout/session/"):
                found = self._session(path)
                if not found:
                    return self._send(404, {"error": "not found"})
                return self._send(200, {k: v for k, v in found.items() if k != "session_key"})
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
                sid = body.get("session_id")
                session = store.sessions.get(sid) if isinstance(sid, str) else None
                if session is None or not body.get("payment_token"):
                    return self._send(400, {"error": "invalid session or payment token"})
                if body.get("postcode", "") in ("", "00000") and "no_postcode_validation" not in store.defects:
                    return self._send(422, {"error": "invalid postcode"})
                return self._send(*store.pay(session))
            if path == "/api/reviews":
                sku, text = body.get("sku"), body.get("text")
                if not isinstance(sku, str) or sku not in CATALOG or not isinstance(text, str):
                    return self._send(400, {"error": "invalid review"})
                store.reviews.setdefault(sku, []).append(text[:2000])
                return self._send(201, {"ok": True})
            if path == "/api/test/reset":
                store.reset()
                return self._send(200, {"ok": True})
            if path == "/api/assistant":
                message, cid = str(body.get("message", "")), body.get("conversation_id")
                history = store.conversations.setdefault(cid, []) if isinstance(cid, str) else []
                reply = assistant_reply(message, store.defects, tuple(history), store.reviews)
                history.append(message)
                return self._send(200, {"reply": reply})
            return self._send(404, {"error": "not found"})

        def do_PATCH(self):
            path = self.path.split("?")[0]
            if self._blocked():
                return self._send(403, {"error": "blocked by bot rules"})
            body = self._body()
            found = self._session(path) if path.startswith("/api/checkout/session/") else None
            if not found:
                return self._send(404, {"error": "not found"})
            if found["paid"]:
                return self._send(409, {"error": "already paid"})
            try:
                totals = compute_totals(body.get("items", []), body.get("promo"), store.defects, "checkout")
            except ValueError as exc:
                return self._reject(exc)
            found.update({"lines": totals["lines"]} if "stale_total" in store.defects else totals)
            return self._send(200, {k: v for k, v in found.items() if k != "session_key"})

        def _totals(self, body: dict, side: str):
            try:
                totals = compute_totals(body.get("items", []), body.get("promo"), store.defects, side)
            except ValueError as exc:
                return self._reject(exc)
            if side == "checkout":
                totals = store.open_session(totals, str(body.get("email", "")))
            return self._send(200, totals)

    return Handler


class MockStore:
    def __init__(self, defects=(), host: str = "127.0.0.1", port: int = 0):
        unknown = set(defects) - KNOWN_DEFECTS
        if unknown:
            raise ValueError(f"unknown defect(s): {', '.join(sorted(unknown))}. Known: {', '.join(sorted(KNOWN_DEFECTS))}")
        self.defects = set(defects)
        self.host, self.port = host, port
        self._counter, self._lock = 0, threading.Lock()
        self._pay_lock = threading.Lock()
        self.reset()
        self._server = None

    def tick(self) -> int:
        with self._lock:
            self._counter += 1
            return self._counter

    def reset(self) -> None:
        self.sessions: dict = {}
        self.stock, self.reviews, self.conversations = dict(STOCK), {}, {}

    def open_session(self, totals: dict, email: str) -> dict:
        guessable = "checkout_idor" in self.defects
        sid = f"sess-{self.tick()}" if guessable else f"sess-{secrets.token_hex(12)}x"
        session = {**totals, "session_id": sid, "session_key": secrets.token_urlsafe(16), "email": email, "paid": False}
        self.sessions[sid] = session
        return session

    def pay(self, session: dict) -> tuple[int, dict]:
        """Take payment once and reserve stock, unless a defect breaks either guarantee."""
        racy = bool({"payment_race", "oversell"} & self.defects)
        if not racy:
            with self._pay_lock:
                return self._settle(session, self._refusal(session))
        # A race: the check and the write are not one atomic step.
        refused = self._refusal(session)
        if not refused:
            time.sleep(RACE_WINDOW_S)
        with self._pay_lock:
            now = self._refusal(session, paid="payment_race" not in self.defects,
                                stock="oversell" not in self.defects)
            return self._settle(session, refused or now)

    def _refusal(self, session: dict, paid: bool = True, stock: bool = True) -> str | None:
        if paid and session["paid"] and "double_payment" not in self.defects:
            return "already paid"
        need: dict = {}
        for line in session["lines"]:
            need[line["sku"]] = need.get(line["sku"], 0) + line["qty"]
        if stock and any(self.stock[sku] < qty for sku, qty in need.items()):
            return "not enough stock"
        return None

    def _settle(self, session: dict, refused: str | None) -> tuple[int, dict]:
        if refused:
            return 409, {"error": refused}
        session["paid"] = True
        for line in session["lines"]:
            self.stock[line["sku"]] -= line["qty"]
        return 200, {"order_id": f"ORD-{self.tick()}", "total": session["total"]}

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def start(self) -> "MockStore":
        # The stdlib backlog of 5 drops connections under the peak probe, causing ~1s retries.
        server_cls = type("StoreServer", (ThreadingHTTPServer,), {"request_queue_size": 128})
        self._server = server_cls((self.host, self.port), _make_handler(self))
        self._server.daemon_threads = True
        self.port = self._server.server_address[1]
        # A short poll makes stop() quick; the stdlib default waits up to 0.5s.
        threading.Thread(target=self._server.serve_forever, args=(0.02,), daemon=True).start()
        return self

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()

    def __enter__(self) -> "MockStore":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()
