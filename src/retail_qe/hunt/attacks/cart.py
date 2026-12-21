from __future__ import annotations

from ...http import try_json
from ...models import Severity
from ...money import D
from ..models import Outcome
from .base import CART, CHECKOUT, MORE, PAY, Attack, basket, pay_body


class NegativeQuantity(Attack):
    id, area, severity, likelihood = "negative_quantity", "cart", Severity.CRITICAL, 0.5
    title = "Negative quantities reduce the bill"
    impact = "A shopper can offset expensive items with negative ones and pay far less than they owe."
    fix = "Reject any quantity below 1 on the server, in the cart and at checkout."
    related = ("trusts_client_price", "split_line_cap")

    def variants(self, world, depth, rng):
        ps = world.plentiful
        if len(ps) < 2:
            return []
        return [{"items": [[ps[0].sku, 1], [ps[1].sku, -q]]} for q in (2, 1, 3)[: 1 + MORE[depth]]]

    def why(self, p):
        return f"I'm adding {p['items'][1][1]} of {p['items'][1][0]} to see whether it subtracts from the bill."

    def smaller(self, p):
        (a, b) = p["items"]
        if b[1] < -1:
            yield {"items": [a, [b[0], b[1] + 1]]}

    def attempt(self, s, world, p):
        r = s.post(CHECKOUT, basket(p["items"]))
        data, honest = try_json(r), world.subtotal(p["items"][:1])
        if r.status == 200 and data and D(data["subtotal"]) < honest:
            return Outcome(True, f"A negative quantity cut a {honest} basket to {data['subtotal']}.", s.steps,
                           {"honest_subtotal": str(honest), "charged_subtotal": data["subtotal"]})
        return self.safe(s)


class SplitLineCap(Attack):
    id, area, severity, likelihood = "split_line_cap", "cart", Severity.HIGH, 0.6
    title = "The quantity limit can be bypassed"
    impact = "Resellers can empty stock of limited or discounted items despite the limit."
    fix = "Add up quantities per product across all basket lines before applying the limit."
    related = ("oversell", "negative_quantity")

    def variants(self, world, depth, rng):
        m = world.max_qty
        return [{"sku": p.sku, "lines": [m] * n} for p in world.plentiful[:1] for n in (5, 2, 8)[: 1 + MORE[depth]]]

    def why(self, p):
        return f"The limit is per product, so I'm splitting {sum(p['lines'])} of {p['sku']} across {len(p['lines'])} lines."

    def smaller(self, p):
        if len(p["lines"]) > 2:
            yield {**p, "lines": p["lines"][:-1]}
        if p["lines"][-1] > 1:
            yield {**p, "lines": p["lines"][:-1] + [1]}

    def attempt(self, s, world, p):
        if s.post(CART, basket([[p["sku"], world.max_qty + 1]])).status == 200:
            return self.safe(s)  # no limit at all is a different bug, reported by the baseline checks
        r = s.post(CART, basket([[p["sku"], q] for q in p["lines"]]))
        if r.status == 200 and sum(p["lines"]) > world.max_qty:
            return Outcome(True, f"The cart accepted {sum(p['lines'])} of {p['sku']}. The limit is {world.max_qty}.",
                           s.steps, {"limit": world.max_qty, "accepted": sum(p["lines"])})
        return self.safe(s)


class Oversell(Attack):
    id, area, severity, likelihood = "oversell", "cart", Severity.CRITICAL, 0.5
    title = "The last items can be sold more than once"
    impact = "Paid orders cannot be fulfilled. This shows up at peak, when it costs the most trust."
    fix = "Reserve stock with one atomic update that fails when too little is left."
    related = ("payment_race", "split_line_cap")

    def variants(self, world, depth, rng):
        scarce = sorted((p for p in world.sellable if p.available <= 20), key=lambda p: p.available)[:1]
        return [{"sku": p.sku, "extra": e} for p in scarce for e in (4, 8, 16)[: 1 + MORE[depth]]]

    def why(self, p):
        return f"{p['sku']} is nearly sold out, so I'm sending {p['extra']} more buyers than there is stock, all at once."

    def smaller(self, p):
        if p["extra"] > 1:
            yield {**p, "extra": p["extra"] // 2}

    def attempt(self, s, world, p):
        left = s.must("GET", f"/api/stock/{p['sku']}")["available"]
        ids = [s.must("POST", CHECKOUT, basket([[p["sku"], 1]]))["session_id"] for _ in range(left + p["extra"])]
        sold = sum(r.status == 200 for r in s.together([("POST", PAY, pay_body(i)) for i in ids]))
        if sold > left:
            return Outcome(True, f"{sold} buyers paid for {p['sku']} when only {left} were in stock.", s.steps,
                           {"in_stock": left, "sold": sold})
        return self.safe(s)
