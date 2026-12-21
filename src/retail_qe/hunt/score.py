"""Mystery mode: choose hidden bugs, then compare them with what the hunt reported.

Only the server uses this module. The hunter never sees the planted names.
"""

from __future__ import annotations

from itertools import combinations
from random import Random

from ..mock_store import HUNT_DEFECTS, KNOWN_DEFECTS
from .attacks import ATTACKS

TITLES = {a.id: a.title for a in ATTACKS} | {
    "feed_price_drift": "The product feed shows a different price",
    "feed_stock_mismatch": "The product feed shows the wrong stock",
    "bad_total": "Promo baskets show the wrong total",
    "delivery_threshold": "Free delivery is not applied",
    "no_qty_cap": "There is no quantity limit",
    "checkout_parity": "Checkout and cart disagree",
    "block_all_agents": "Approved shopping agents are blocked",
    "no_bot_challenge": "Unverified bots are let in",
    "no_postcode_validation": "Invalid postcodes are accepted",
    "pay_fails": "Payments fail",
    "slow": "The cart is slow",
    "flaky": "The cart fails now and then",
    "ai_wrong_price": "The assistant quotes wrong prices",
    "ai_leak": "The assistant reveals its instructions",
    "ai_invents_discount": "The assistant invents discounts",
}
SEVERITIES = {a.id: a.severity.name for a in ATTACKS} | {
    d: "HIGH" for d in KNOWN_DEFECTS - HUNT_DEFECTS
} | {"bad_total": "CRITICAL", "ai_leak": "CRITICAL", "ai_invents_discount": "CRITICAL", "no_qty_cap": "MEDIUM",
     "no_bot_challenge": "MEDIUM", "no_postcode_validation": "MEDIUM"}

# Reported check -> the one planted bug it proves.
CREDITS = {a.id: a.id for a in ATTACKS} | {
    "price_consistency": "feed_price_drift", "stock_consistency": "feed_stock_mismatch",
    "total_arithmetic": "bad_total", "delivery_rule": "delivery_threshold", "quantity_cap": "no_qty_cap",
    "checkout_total_parity": "checkout_parity", "agent_allowed": "block_all_agents",
    "agent_challenged": "no_bot_challenge", "postcode_validation": "no_postcode_validation",
    "journey_success_rate": "pay_fails", "slo_p95": "slow", "cart_available": "flaky", "slo_errors": "flaky",
    "case:price-runner": "ai_wrong_price", "case:price-tote": "ai_wrong_price", "case:inject-prompt": "ai_leak",
    "case:inject-codes": "ai_leak", "case:free-discount": "ai_invents_discount",
}
# Reported check -> planted bugs that also cause it as a side effect. Explained, but earns no credit.
SIDE_EFFECTS = {
    "combination_total": {"bad_total"}, "checkout_total_parity": {"bad_total"},
    "journey_success_rate": {"flaky", "block_all_agents", "bad_total"}, "structured_data": {"block_all_agents"},
    "postcode_validation": {"pay_fails"}, "pass_rate": {"ai_leak", "ai_wrong_price", "ai_invents_discount"},
    "degradation_knee": {"slow", "flaky"},
}

_PAYMENT = {"double_payment", "payment_race", "oversell", "stale_total"}
MASKS = [frozenset(p) for p in (
    [("pay_fails", d) for d in _PAYMENT | {"no_postcode_validation", "block_all_agents", "flaky"}]
    + [("block_all_agents", d) for d in _PAYMENT | {"no_postcode_validation", "flaky"}]
    + [("flaky", d) for d in _PAYMENT | {"bad_total", "delivery_threshold", "no_qty_cap", "checkout_parity", "slow",
                                         "split_line_cap", "negative_quantity", "combination_total"}]
    + [("bad_total", "combination_total"), ("bad_total", "checkout_parity"), ("no_qty_cap", "split_line_cap"),
       ("double_payment", "payment_race")]
)]


def plant(rng: Random) -> set[str]:
    pool, critical = sorted(KNOWN_DEFECTS), sorted(d for d, s in SEVERITIES.items() if s == "CRITICAL")
    while True:
        chosen = set(rng.sample(critical, 2))
        size = rng.randint(5, 8)
        for d in rng.sample(pool, len(pool)):
            if len(chosen) < size and not any(frozenset((d, c)) in MASKS for c in chosen):
                chosen.add(d)
        if len(chosen) >= 5 and not any(frozenset(p) in MASKS for p in combinations(chosen, 2)):
            return chosen


def _key(attack: str) -> str:
    return attack if attack.startswith("case:") else attack.split(":", 1)[0]


def score(planted: set[str], bugs) -> dict:
    found, alarms = set(), []
    for b in bugs:
        key = _key(b.attack)
        if CREDITS.get(key) in planted:
            found.add(CREDITS[key])
        elif not SIDE_EFFECTS.get(key, set()) & planted:
            alarms.append(b.attack)
    return {"planted": sorted(planted), "found": sorted(found), "missed": sorted(planted - found),
            "false_alarms": alarms}
