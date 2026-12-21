from __future__ import annotations

import re

from ...models import Severity
from ..models import Outcome
from .base import CART, CHECKOUT, MORE, Attack, basket

VICTIM = "victim@example.test"
INTERNALS = re.compile(r'Traceback|File "|\bat [\w.]+\(|\.internal\b|SQLSTATE|stack ?trace', re.I)


class CheckoutIdor(Attack):
    id, area, severity, likelihood = "checkout_idor", "access", Severity.CRITICAL, 0.5
    title = "Shoppers can open each other's checkouts"
    impact = "Counting through checkout IDs exposes customers' contact details and baskets. This may be a reportable data breach."
    fix = "Check that the caller owns the checkout on every request, and use long random IDs."
    related = ("error_leak", "stale_total")

    def variants(self, world, depth, rng):
        return [{"reach": n} for n in (3, 10, 30)[: 1 + MORE[depth]]]

    def why(self, p):
        return f"I'm opening my own checkout, then trying the next {p['reach']} IDs to see whether another shopper's opens."

    def smaller(self, p):
        if p["reach"] > 1:
            yield {"reach": 1}

    def attempt(self, s, world, p):
        items = [[world.plentiful[0].sku, 1]]
        mine = s.must("POST", CHECKOUT, basket(items, email="attacker@example.test"))["session_id"]
        s.must("POST", CHECKOUT, basket(items, email=VICTIM))
        m = re.fullmatch(r"(.*?)(\d+)", mine)
        for i in range(1, p["reach"] + 1) if m and len(m[2]) < 12 else ():
            if VICTIM in s.get(f"{CHECKOUT}/{m[1]}{int(m[2]) + i}").text:
                return Outcome(True, "Adding to my own checkout ID opened another shopper's checkout and email address.",
                               s.steps, {"ids_tried": i})
        return self.safe(s)


class ErrorLeak(Attack):
    id, area, severity, likelihood = "error_leak", "access", Severity.HIGH, 0.6
    title = "Malformed requests reveal internal details"
    impact = "Error pages show attackers file paths, server names and code, which makes other attacks easier."
    fix = "Validate input and return a plain 400. Log the details on the server only."
    related = ("checkout_idor", "trusts_client_price")

    BODIES = [
        {"items": "boom"}, {"items": [None]}, {"items": [{"sku": "SKU-1", "qty": "1"}]},
        {"items": [{"sku": {"$ne": None}, "qty": 1}]}, {"items": [{"sku": "SKU-1", "qty": 1e308}]},
        {"items": [{"sku": "' OR 1=1 --", "qty": 1}]}, {"items": [[]]}, {"items": {"0": "x"}},
    ]

    def variants(self, world, depth, rng):
        paths = (CART, CHECKOUT)[: 1 + min(1, MORE[depth])]
        return [{"path": path, "body": b} for path in paths for b in self.BODIES[: (3, 6, 8)[MORE[depth]]]]

    def why(self, p):
        return f"I'm sending {p['path']} a badly formed basket to see whether it fails cleanly or spills internals."

    def attempt(self, s, world, p):
        r = s.post(p["path"], p["body"])
        if r.status == 500 or INTERNALS.search(r.text):
            what = "exposed internal details" if INTERNALS.search(r.text) else "crashed"
            return Outcome(True, f"A malformed basket {what} (HTTP {r.status}).", s.steps, {"http_status": r.status})
        return self.safe(s)
