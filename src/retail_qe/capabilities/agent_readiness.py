"""Capability 2: agent readiness.

Can a legitimate shopping agent find a product, build a cart, reach checkout and pay, with the
same total at every step? Do bot rules let wanted agents in and challenge unverified traffic?
"""

from __future__ import annotations

import statistics
import time
from collections import Counter
from dataclasses import dataclass
from typing import Protocol

from ..http import HttpClient, try_json
from ..models import CapabilityResult, Severity
from ..money import q2
from ._sources import parse_product_jsonld
from .base import Context

CHALLENGE_STATUSES = (401, 403, 429)


@dataclass
class JourneyOutcome:
    success: bool
    failed_step: str | None = None
    detail: str = ""
    duration_ms: float = 0.0


class JourneyDriver(Protocol):
    """Extension point. Implement this to drive a real browser (for example Playwright)."""

    def run(self) -> JourneyOutcome: ...


class HttpJourneyDriver:
    """Walks product page, cart, checkout session and (optionally) payment over HTTP."""

    def __init__(self, http: HttpClient, cfg: dict, user_agent: str | None, place_order: bool):
        self.http, self.cfg, self.ua, self.place_order = http, cfg, user_agent, place_order
        sku = cfg.get("product_sku", "SKU-1")
        self.page_path = cfg.get("page_path", "/product/{sku}").format(sku=sku)
        self.cart_path = cfg.get("cart_path", "/api/cart")
        self.checkout_path = cfg.get("checkout_path", "/api/checkout/session")
        self.pay_path = cfg.get("pay_path", "/api/checkout/pay")
        self.basket = cfg.get("basket", {"items": [{"sku": sku, "qty": 1}]})

    def create_session(self):
        """Cart then checkout session. Returns (cart_json, session_json, failed_step, detail)."""
        payload = {"items": self.basket["items"]}
        cart = self.http.post(self.cart_path, payload, user_agent=self.ua)
        cart_json = try_json(cart) if cart.status == 200 else None
        if cart_json is None:
            return None, None, "add_to_cart", f"HTTP {cart.status}"
        sess = self.http.post(self.checkout_path, payload, user_agent=self.ua)
        sess_json = try_json(sess) if sess.status == 200 else None
        if sess_json is None or "session_id" not in sess_json:
            return cart_json, None, "start_checkout", f"HTTP {sess.status}"
        return cart_json, sess_json, None, ""

    def pay(self, session_id: str, postcode: str | None = None):
        body = {
            "session_id": session_id,
            "payment_token": self.cfg.get("payment_token", "tok_test"),
            "postcode": postcode if postcode is not None else self.cfg.get("postcode", "SW1A 1AA"),
        }
        return self.http.post(self.pay_path, body, user_agent=self.ua)

    def run(self) -> JourneyOutcome:
        start = time.perf_counter()

        def done(ok, step=None, detail=""):
            return JourneyOutcome(ok, step, detail, (time.perf_counter() - start) * 1000.0)

        page = self.http.get(self.page_path, user_agent=self.ua)
        if page.status != 200:
            return done(False, "open_product", f"HTTP {page.status}")
        cart, sess, step, detail = self.create_session()
        if step:
            return done(False, step, detail)
        if q2(cart["total"]) != q2(sess["total"]):
            return done(False, "total_changed", f"cart {cart['total']} vs checkout {sess['total']}")
        if not self.place_order:
            return done(True)
        pay = self.pay(sess["session_id"])
        pay_json = try_json(pay) if pay.status == 200 else None
        if not pay_json or "order_id" not in pay_json:
            return done(False, "pay", f"HTTP {pay.status}")
        return done(True)


class AgentReadiness:
    name = "agent_readiness"

    def run(self, ctx: Context) -> CapabilityResult:
        cfg, http = ctx.config, ctx.http
        r = CapabilityResult(self.name)
        sku = cfg.get("product_sku", "SKU-1")
        page_path = cfg.get("page_path", "/product/{sku}").format(sku=sku)
        agents = cfg.get("agents", [])

        for agent in agents:
            status = http.get(page_path, user_agent=agent["user_agent"]).status
            if agent.get("expect", "allow") == "allow":
                r.check(f"agent_allowed:{agent['name']}", status == 200, Severity.HIGH,
                        f"Declared agent '{agent['name']}' got HTTP {status} on the product page", status=status)
            else:
                r.check(f"agent_challenged:{agent['name']}", status in CHALLENGE_STATUSES, Severity.MEDIUM,
                        f"Unverified agent '{agent['name']}' got HTTP {status}; expected a challenge or block",
                        status=status)

        journey_ua = next((a["user_agent"] for a in agents if a.get("expect", "allow") == "allow"), None)

        page = http.get(page_path, user_agent=journey_ua)
        node = parse_product_jsonld(page.text) if page.status == 200 else None
        offers = (node or {}).get("offers") or {}
        if isinstance(offers, list):
            offers = offers[0] if offers else {}
        r.check("structured_data", bool(node and offers.get("price") and offers.get("availability")),
                Severity.MEDIUM, "Product page lacks JSON-LD with price and availability that agents can read",
                path=page_path)

        place_order = bool(cfg.get("place_test_orders", False))
        driver = HttpJourneyDriver(http, cfg, journey_ua, place_order)
        runs = int(cfg.get("runs", 3))
        outcomes = [driver.run() for _ in range(runs)]
        ok = [o for o in outcomes if o.success]
        rate = len(ok) / runs if runs else 0.0
        failures = Counter(o.failed_step for o in outcomes if not o.success)
        r.check("journey_success_rate", rate >= float(cfg.get("min_success_rate", 1.0)), Severity.HIGH,
                f"Agent checkout journey succeeded {len(ok)}/{runs} times",
                failed_steps=dict(failures), stopped_at="payment page" if not place_order else "order confirmation")

        if place_order:
            _, sess, step, _ = driver.create_session()
            for code in cfg.get("invalid_postcodes", []):
                if sess is None:
                    break
                resp = driver.pay(sess["session_id"], postcode=code)
                r.check("postcode_validation", 400 <= resp.status < 500, Severity.MEDIUM,
                        f"Checkout accepted invalid postcode '{code}' (HTTP {resp.status})", postcode=code)

        r.metrics = {
            "journey_runs": runs,
            "journey_success_rate": round(rate, 3),
            "journey_median_ms": round(statistics.median(o.duration_ms for o in ok), 1) if ok else None,
            "orders_placed": place_order,
        }
        return r
