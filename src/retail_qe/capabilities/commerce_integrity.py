"""Capability 1: commerce integrity.

Price, promotion, stock and totals must agree across feed, product page, cart and checkout.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from ..http import try_json
from ..models import CapabilityResult, Severity
from ..money import D, q2
from ._sources import read_feed, read_page
from .base import Context

TOTAL_FIELDS = ("subtotal", "discount", "delivery", "total")


def check_totals(payload: dict, *, unit_prices: dict, threshold, fee, promo_pct, label: str) -> list[tuple]:
    """Pure checks on one cart or checkout payload.

    Returns tuples of (name, ok, severity, message, evidence).
    Delivery threshold is evaluated on the subtotal before discount.
    """
    out: list[tuple] = []
    try:
        lines = payload["lines"]
        bad_lines = [
            l for l in lines if q2(D(l["unit_price"]) * int(l["qty"])) != q2(l["line_total"])
        ]
        out.append(("line_arithmetic", not bad_lines, Severity.CRITICAL,
                    f"[{label}] line total is not unit price x quantity", {"basket": label, "lines": bad_lines}))

        subtotal = q2(payload["subtotal"])
        discount = q2(payload["discount"])
        delivery = q2(payload["delivery"])
        total = q2(payload["total"])
        line_sum = sum((q2(l["line_total"]) for l in lines), Decimal("0"))
        out.append(("subtotal_arithmetic", subtotal == line_sum, Severity.CRITICAL,
                    f"[{label}] subtotal {subtotal} differs from sum of lines {line_sum}",
                    {"basket": label}))

        expected_total = subtotal - discount + delivery
        out.append(("total_arithmetic", total == expected_total, Severity.CRITICAL,
                    f"[{label}] total {total} differs from subtotal - discount + delivery = {expected_total}",
                    {"basket": label, "payload": {k: payload[k] for k in TOTAL_FIELDS}}))

        mismatched = [
            {"sku": l["sku"], "cart": l["unit_price"], "page": str(unit_prices[l["sku"]])}
            for l in lines
            if unit_prices.get(l["sku"]) is not None and q2(l["unit_price"]) != unit_prices[l["sku"]]
        ]
        out.append(("price_matches_page", not mismatched, Severity.HIGH,
                    f"[{label}] unit price differs from the product page", {"basket": label, "items": mismatched}))

        if threshold is not None and fee is not None:
            expected_delivery = Decimal("0") if subtotal >= threshold else fee
            out.append(("delivery_rule", delivery == expected_delivery, Severity.HIGH,
                        f"[{label}] delivery {delivery}, expected {expected_delivery} for subtotal {subtotal}",
                        {"basket": label, "threshold": str(threshold)}))

        if promo_pct is not None:
            expected_discount = q2(subtotal * promo_pct)
            out.append(("promo_discount_rule", discount == expected_discount, Severity.HIGH,
                        f"[{label}] discount {discount}, expected {expected_discount}", {"basket": label}))
    except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
        out.append(("response_shape", False, Severity.HIGH,
                    f"[{label}] response does not match the expected cart schema: {exc!r}", {"basket": label}))
    return out


class CommerceIntegrity:
    name = "commerce_integrity"

    def run(self, ctx: Context) -> CapabilityResult:
        cfg, http = ctx.config, ctx.http
        r = CapabilityResult(self.name)
        skus = cfg.get("skus", [])
        feed_path = cfg.get("feed_path", "/feed.json")
        page_path = cfg.get("page_path", "/product/{sku}")
        cart_path = cfg.get("cart_path", "/api/cart")
        checkout_path = cfg.get("checkout_path", "/api/checkout/session")

        feed, feed_err = read_feed(http, feed_path)
        r.check("feed_available", feed_err is None, Severity.HIGH, f"Product feed not readable: {feed_err}",
                path=feed_path)

        pages = {}
        for sku in skus:
            obs, err = read_page(http, page_path, sku)
            if obs is None:
                r.check("page_structured_data", False, Severity.MEDIUM, f"{sku}: {err}", sku=sku)
            else:
                pages[sku] = obs

        price_mismatch, stock_mismatch = [], []
        for sku in skus:
            seen = [o for o in (feed.get(sku), pages.get(sku)) if o is not None]
            if len(seen) < 2:
                continue
            if len({o.price for o in seen if o.price is not None}) > 1:
                price_mismatch.append({"sku": sku, **{o.source: str(o.price) for o in seen}})
            if len({o.in_stock for o in seen if o.in_stock is not None}) > 1:
                stock_mismatch.append({"sku": sku, **{o.source: o.in_stock for o in seen}})
        r.check("price_consistency", not price_mismatch, Severity.HIGH,
                f"{len(price_mismatch)} SKU(s) show different prices in feed and page", mismatches=price_mismatch)
        r.check("stock_consistency", not stock_mismatch, Severity.HIGH,
                f"{len(stock_mismatch)} SKU(s) show different availability in feed and page", mismatches=stock_mismatch)

        unit_prices = {sku: o.price for sku, o in pages.items()}
        threshold = D(cfg["free_delivery_threshold"]) if "free_delivery_threshold" in cfg else None
        fee = D(cfg["delivery_fee"]) if "delivery_fee" in cfg else None
        promos = {code: D(pct) for code, pct in cfg.get("promos", {}).items()}

        baskets = cfg.get("baskets", [])
        for basket in baskets:
            label = basket.get("name", "basket")
            payload = {"items": basket["items"], "promo": basket.get("promo")}
            cart_resp = http.post(cart_path, payload)
            cart = try_json(cart_resp) if cart_resp.status == 200 else None
            if not r.check("cart_available", cart is not None, Severity.HIGH,
                           f"[{label}] cart returned HTTP {cart_resp.status}", basket=label):
                continue
            promo_pct = promos.get(basket.get("promo")) if basket.get("promo") else None
            for name, ok, sev, msg, ev in check_totals(
                cart, unit_prices=unit_prices, threshold=threshold, fee=fee, promo_pct=promo_pct, label=label
            ):
                r.check(name, ok, sev, msg, **ev)

            co_resp = http.post(checkout_path, payload)
            checkout = try_json(co_resp) if co_resp.status == 200 else None
            if not r.check("checkout_available", checkout is not None, Severity.HIGH,
                           f"[{label}] checkout session returned HTTP {co_resp.status}", basket=label):
                continue
            diffs = {f: {"cart": cart.get(f), "checkout": checkout.get(f)}
                     for f in TOTAL_FIELDS if q2(cart.get(f, "0")) != q2(checkout.get(f, "0"))}
            r.check("checkout_total_parity", not diffs, Severity.HIGH,
                    f"[{label}] checkout totals differ from cart totals", basket=label, differences=diffs)

        probe = cfg.get("qty_probe")
        if probe:
            max_qty = cfg.get("max_quantity", 10)
            resp = http.post(cart_path, {"items": [{"sku": probe["sku"], "qty": probe["qty"]}]})
            body = try_json(resp) if resp.status == 200 else None
            accepted = bool(body) and any(int(l["qty"]) > max_qty for l in body.get("lines", []))
            r.check("quantity_cap", not accepted, Severity.MEDIUM,
                    f"Cart accepted quantity {probe['qty']} for {probe['sku']} (cap should be {max_qty})",
                    status=resp.status)

        r.metrics = {
            "skus_checked": len(skus),
            "baskets_checked": len(baskets),
            "price_mismatches": len(price_mismatch),
            "stock_mismatches": len(stock_mismatch),
        }
        return r
