from __future__ import annotations

from ...http import try_json
from ...models import Severity
from ...money import D
from ..models import Outcome
from .base import CHECKOUT, MORE, PAY, Attack, basket, pay_body


def paid(r) -> dict | None:
    data = try_json(r) if r.status == 200 else None
    return data if data and "order_id" in data else None


class DoublePayment(Attack):
    id, area, severity, likelihood = "double_payment", "checkout", Severity.CRITICAL, 0.7
    title = "One checkout can be charged twice"
    impact = "A double click or a retry after a slow response charges the shopper again and ships a second order."
    fix = "Mark the checkout as paid in the same transaction as the charge, and return the first order on a repeat."
    related = ("payment_race", "stale_total")

    def variants(self, world, depth, rng):
        return [{"sku": p.sku, "times": 2} for p in world.plentiful[: 1 + MORE[depth]]]

    def why(self, p):
        return "Shoppers double-click and networks retry, so I'm paying the same checkout a second time."

    def attempt(self, s, world, p):
        c = s.must("POST", CHECKOUT, basket([[p["sku"], 1]]))
        orders = [o for o in (paid(s.post(PAY, pay_body(c["session_id"]))) for _ in range(p["times"])) if o]
        if len(orders) > 1:
            return Outcome(True, f"One checkout was charged {c['total']} {len(orders)} times and made {len(orders)} orders.",
                           s.steps, {"charged_each_time": c["total"], "orders": len(orders)})
        return self.safe(s)


class PaymentRace(Attack):
    id, area, severity, likelihood = "payment_race", "checkout", Severity.CRITICAL, 0.5
    title = "Simultaneous payments charge the shopper repeatedly"
    impact = "Retries that overlap are each charged. One-at-a-time tests pass, so this usually reaches production."
    fix = "Make checking and taking payment one atomic step, using a lock or a unique key per checkout."
    related = ("double_payment", "oversell")

    def variants(self, world, depth, rng):
        return [{"sku": world.plentiful[0].sku, "at_once": n} for n in (6, 12, 24)[: 1 + MORE[depth]]]

    def why(self, p):
        return f"Safe one at a time isn't safe at once, so I'm sending {p['at_once']} payments in the same instant."

    def smaller(self, p):
        if p["at_once"] > 2:
            yield {**p, "at_once": max(2, p["at_once"] // 2)}

    def attempt(self, s, world, p):
        one = s.must("POST", CHECKOUT, basket([[p["sku"], 1]]))["session_id"]
        if all(paid(s.post(PAY, pay_body(one))) for _ in range(2)):
            return self.safe(s)  # plain double payment, which has its own attack
        c = s.must("POST", CHECKOUT, basket([[p["sku"], 1]]))
        n = sum(bool(paid(r)) for r in s.together([("POST", PAY, pay_body(c["session_id"]))] * p["at_once"]))
        if n > 1:
            return Outcome(True, f"{p['at_once']} simultaneous payments charged {c['total']} {n} times.", s.steps,
                           {"charged_each_time": c["total"], "orders": n})
        return self.safe(s)


class StaleTotal(Attack):
    id, area, severity, likelihood = "stale_total", "checkout", Severity.CRITICAL, 0.5
    title = "The basket can change after it is priced"
    impact = "A shopper can price a cheap basket, swap in expensive items and still pay the cheap total."
    fix = "Reprice whenever the basket changes, and check the total against the basket before charging."
    related = ("trusts_client_price", "double_payment")

    def variants(self, world, depth, rng):
        ps = world.plentiful
        return [{"cheap": [[ps[-1].sku, 1]], "dear": [[ps[0].sku, q]]} for q in (2, 5, 10)[: 1 + MORE[depth]]]

    def why(self, p):
        return "I'm pricing a cheap basket, swapping in expensive items, then paying to see which total is charged."

    def smaller(self, p):
        if p["dear"][0][1] > 1:
            yield {**p, "dear": [[p["dear"][0][0], 1]]}

    def attempt(self, s, world, p):
        c = s.must("POST", CHECKOUT, basket(p["cheap"]))
        r = s.patch(f"{CHECKOUT}/{c['session_id']}", basket(p["dear"]), {"X-Session-Key": c.get("session_key", "")})
        if r.status != 200:
            return self.safe(s)
        order, worth = paid(s.post(PAY, pay_body(c["session_id"]))), world.subtotal(p["dear"])
        if order and D(order["total"]) < worth:
            return Outcome(True, f"A basket worth {worth} was paid for with {order['total']}.", s.steps,
                           {"basket_worth": str(worth), "charged": order["total"]})
        return self.safe(s)
