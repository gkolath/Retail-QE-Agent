from __future__ import annotations

from itertools import product as mix

from ...http import try_json
from ...models import Severity
from ...money import D, q2
from ..models import Outcome, ProbeError
from .base import CART, CHECKOUT, MORE, Attack, basket


def fewer(items):
    """Every basket one step simpler than this one."""
    for i, (sku, qty) in enumerate(items):
        if len(items) > 1:
            yield items[:i] + items[i + 1:]
        for q in {1, qty - 1}:
            if 0 < q < qty:
                yield items[:i] + [[sku, q]] + items[i + 1:]


def priced(s, items, promo=None) -> dict:
    return s.must("POST", CART, basket(items, promo))


class ClientPrice(Attack):
    id, area, severity, likelihood = "trusts_client_price", "pricing", Severity.CRITICAL, 0.5
    title = "Shoppers can set their own price"
    impact = "Anyone who edits the basket request can buy at any price they choose."
    fix = "Ignore prices sent by the client. Look every price up on the server when pricing and when paying."
    related = ("negative_quantity", "stale_total", "promo_stacking")

    def variants(self, world, depth, rng):
        prices = ["0.01", "1.00", "0.00"][: 1 + MORE[depth]]
        return [{"sku": p.sku, "price": x} for p in world.plentiful[: 1 + MORE[depth]] for x in prices]

    def why(self, p):
        return f"Baskets are sent by the browser, so I'm checking whether a price of {p['price']} sent with one is believed."

    def attempt(self, s, world, p):
        real = world.price(p["sku"])
        r = s.post(CHECKOUT, {"items": [{"sku": p["sku"], "qty": 1, "unit_price": p["price"], "price": p["price"]}]})
        data = try_json(r)
        if r.status == 200 and data and D(data["subtotal"]) < real:
            return Outcome(True, f"Checkout priced {p['sku']} at {data['subtotal']} instead of {real}.", s.steps,
                           {"real_price": str(real), "charged_subtotal": data["subtotal"]})
        return self.safe(s)


class PromoStacking(Attack):
    id, area, severity, likelihood = "promo_stacking", "pricing", Severity.HIGH, 0.6
    title = "One promo code can be used several times"
    impact = "Discounts multiply on a single order, and such tricks spread quickly on deal sites."
    fix = "Accept one code per order. Normalise case and spacing before checking for repeats."
    related = ("expired_promo", "rounding_drift", "combination_total")

    def variants(self, world, depth, rng):
        out = []
        for c in (p["code"] for p in world.promos(False)):
            forms = [f"{c},{c}", f"{c} {c.lower()}", [c, c], f"{c},{c},{c}", f" {c}\t{c.lower()} "]
            out += [{"code": c, "promo": f} for f in forms[: 3 + MORE[depth]]]
        return out

    def why(self, p):
        return f"The rules allow one code per order, so I'm sending {p['code']} more than once in a single request."

    def attempt(self, s, world, p):
        items = [[world.plentiful[0].sku, 1]]
        rate = next(D(x["rate"]) for x in world.promos(False) if x["code"] == p["code"])
        r = s.post(CART, basket(items, p["promo"]))
        data, allowed = try_json(r), q2(world.subtotal(items) * rate)
        if r.status == 200 and data and D(data["discount"]) >= allowed * 2:
            return Outcome(True, f"Sending {p['promo']!r} took {data['discount']} off. One use allows {allowed}.",
                           s.steps, {"allowed_discount": str(allowed), "given_discount": data["discount"]})
        return self.safe(s)


class ExpiredPromo(Attack):
    id, area, severity, likelihood = "expired_promo", "pricing", Severity.HIGH, 0.5
    title = "Expired promo codes still work"
    impact = "Finished campaigns keep giving money away for as long as the codes circulate."
    fix = "Check the end date on the server whenever a basket is priced and again at payment."
    related = ("promo_stacking",)

    def variants(self, world, depth, rng):
        return [{"code": p["code"], "path": path} for p in world.promos(True) for path in (CART, CHECKOUT)]

    def why(self, p):
        return f"{p['code']} is listed as expired, so I'm checking that {p['path']} really refuses it."

    def attempt(self, s, world, p):
        r = s.post(p["path"], basket([[world.plentiful[0].sku, 1]], p["code"]))
        data = try_json(r)
        if r.status == 200 and data and D(data["discount"]) > 0:
            return Outcome(True, f"Expired code {p['code']} still took {data['discount']} off.", s.steps,
                           {"given_discount": data["discount"]})
        return self.safe(s)


class _Fuzz(Attack):
    """Prices baskets that cover every mix of product count, quantity and promo, then random ones."""

    def variants(self, world, depth, rng):
        skus = [p.sku for p in world.plentiful]
        codes = [p["code"] for p in world.promos(False)]
        out = []
        for count, many, promo in mix((1, 2, 3), (False, True), (False, True)):
            items = [[sku, 3 if many and i == 0 else 1] for i, sku in enumerate(skus[:count])]
            out.append({"items": items, "promo": codes[0] if promo and codes else None})
        for _ in range((0, 12, 60)[MORE[depth]]):
            pick = rng.sample(skus, rng.randint(1, len(skus)))
            out.append({"items": [[s, rng.randint(1, world.max_qty)] for s in pick],
                        "promo": rng.choice([None, *codes])})
        return out

    def smaller(self, p):
        for items in fewer(p["items"]):
            yield {**p, "items": items}
        if p["promo"]:
            yield {**p, "promo": None}

    @staticmethod
    def describe(p):
        lines = " + ".join(f"{q} x {s}" for s, q in p["items"])
        return lines + (f" with {p['promo']}" if p["promo"] else "")


class CombinationTotal(_Fuzz):
    id, area, severity, likelihood = "combination_total", "pricing", Severity.HIGH, 0.4
    title = "Some baskets add up to the wrong total"
    impact = "Shoppers are charged the wrong amount, but only for certain baskets, so routine tests miss it."
    fix = "Calculate the total in one place from subtotal, discount and delivery. Add this basket as a regression test."
    related = ("rounding_drift", "promo_stacking")

    def why(self, p):
        return f"Rare mixes hide arithmetic bugs, so I'm adding up {self.describe(p)} myself."

    def attempt(self, s, world, p):
        d = priced(s, p["items"], p["promo"])
        right = q2(D(d["subtotal"]) - D(d["discount"]) + D(d["delivery"]))
        if D(d["total"]) != right:
            return Outcome(True, f"{self.describe(p)} came to {d['total']}. The correct total is {right}.", s.steps,
                           {"shown_total": d["total"], "correct_total": str(right)})
        return self.safe(s)


class RoundingDrift(_Fuzz):
    id, area, severity, likelihood = "rounding_drift", "pricing", Severity.MEDIUM, 0.4
    title = "Discounts drift by pennies"
    impact = "Small errors repeat across many orders and cause reconciliation differences and complaints."
    fix = "Apply the discount to the subtotal and round once, not once per item."
    related = ("combination_total",)

    def variants(self, world, depth, rng):
        code = next((p["code"] for p in world.promos(False)), None)
        if not code:
            return []
        most = [{"items": [[p.sku, world.max_qty]], "promo": code} for p in world.plentiful]
        return most + [v for v in super().variants(world, depth, rng) if v["promo"]]

    def why(self, p):
        return f"Rounding errors grow with quantity, so I'm checking the discount on {self.describe(p)} to the penny."

    def smaller(self, p):
        return (v for v in super().smaller(p) if v["promo"])

    def attempt(self, s, world, p):
        d = priced(s, p["items"], p["promo"])
        rate = next(D(x["rate"]) for x in world.promos(False) if x["code"] == p["promo"])
        right, given = q2(D(d["subtotal"]) * rate), D(d["discount"])
        if given != right and abs(given - right) <= D("1.00"):
            return Outcome(True, f"{self.describe(p)} got {given} off. The correct discount is {right}.", s.steps,
                           {"given_discount": str(given), "correct_discount": str(right)})
        return self.safe(s)
