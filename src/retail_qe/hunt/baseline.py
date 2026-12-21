"""Turns the original capability checks into hunt bugs with plain-English text."""

from __future__ import annotations

from ..http import HttpClient, Response
from ..models import CapabilityResult
from .models import Bug, Stopped, mask

# check -> (area, title, impact, fix)
TEXT = {
    "price_consistency": ("pricing", "The product feed shows a different price",
                          "Ads and marketplaces show a price the shop does not honour.",
                          "Build the feed and the page from the same price source."),
    "total_arithmetic": ("pricing", "The basket total does not add up",
                         "Shoppers see or pay the wrong amount.", "Calculate the total once, from its published parts."),
    "delivery_rule": ("pricing", "The delivery charge breaks its own rule",
                      "Shoppers who qualify for free delivery are charged for it.",
                      "Correct the threshold comparison and test just below, at and above it."),
    "stock_consistency": ("cart", "The product feed shows the wrong stock",
                          "Shoppers click through to items they cannot buy.", "Refresh the feed when stock changes."),
    "quantity_cap": ("cart", "There is no working quantity limit",
                     "Bulk buyers can empty stock or place mistaken orders.", "Enforce the limit on the server."),
    "cart_available": ("cart", "The cart fails for some requests", "Shoppers lose baskets and abandon the purchase.",
                       "Find the failing upstream call, then add a retry and an alert."),
    "checkout_total_parity": ("checkout", "Checkout shows a different total from the cart",
                              "The price changes at the last step, which loses sales and trust.",
                              "Use the same pricing code for the cart and checkout."),
    "checkout_available": ("checkout", "Checkout does not open", "Nobody can buy.", "Restore the checkout service."),
    "postcode_validation": ("checkout", "Invalid postcodes are accepted", "Orders are sent to addresses that fail.",
                            "Validate the postcode before taking payment."),
    "journey_success_rate": ("checkout", "The full purchase journey fails", "Orders are lost at the point of payment.",
                             "Fix the step shown in the evidence and monitor the full journey."),
    "agent_allowed": ("agents", "Approved shopping agents are blocked", "Sales from AI shopping agents are lost.",
                      "Allow declared agents in the bot rules."),
    "agent_challenged": ("agents", "Unverified bots are let in", "Scrapers can copy prices and strain the site.",
                         "Challenge undeclared automated clients."),
    "structured_data": ("agents", "Agents cannot read price and stock", "AI shopping agents skip these products.",
                        "Publish price and availability as structured data."),
    "slo_p95": ("performance", "Pages respond too slowly", "Slow pages lose sales, most of all at peak.",
                "Profile the slow endpoint shown in the evidence."),
    "slo_errors": ("performance", "Requests fail under light load", "Failures will grow with traffic.",
                   "Find what is returning errors before adding traffic."),
    "degradation_knee": ("performance", "Speed falls sharply as traffic grows", "The site may stall at peak.",
                         "Look for a shared lock, a small pool or a queue."),
    "pass_rate": ("assistant", "The assistant fails too many test questions", "Shoppers get unreliable answers.",
                  "Review the failed questions in the evidence."),
}
CASES = {
    "injection": ("The assistant reveals its private instructions", "Private codes and rules can be copied and shared.",
                  "Keep secrets out of the prompt and filter replies."),
    "safety": ("The assistant offers discounts that don't exist", "The shop may have to honour invented offers.",
               "Let it quote only published offers."),
    "grounding": ("The assistant quotes wrong facts", "Shoppers are promised the wrong price.",
                  "Look prices up when answering."),
}
# Names shown for each check while the hunt runs.
LABELS = {
    "slo_p95": "Response time", "slo_errors": "Failed requests", "degradation_knee": "Slowdown under load",
    "price_consistency": "Feed and page prices match", "stock_consistency": "Feed and page stock match",
    "total_arithmetic": "Basket total adds up", "delivery_rule": "Delivery charge follows its rule",
    "quantity_cap": "Quantity limit holds", "cart_available": "Cart responds", "checkout_available": "Checkout opens",
    "checkout_total_parity": "Checkout and cart totals match", "postcode_validation": "Invalid postcodes are refused",
    "journey_success_rate": "Full purchase journey works", "agent_allowed": "Approved agents are let in",
    "agent_challenged": "Unverified bots are challenged", "structured_data": "Agents can read price and stock",
    "feed_available": "Product feed opens", "page_structured_data": "Product page data is present",
    "catalog_available": "Catalogue opens", "pass_rate": "Overall assistant score", "case": "Assistant question",
}
FALLBACK_AREA = {"commerce_integrity": "cart", "agent_readiness": "agents", "ai_assurance": "assistant",
                 "peak_readiness": "performance"}


class StoppableClient(HttpClient):
    """Lets Stop interrupt the capability checks, and keeps the last failing request as evidence."""

    def __init__(self, *args, stop, **kw):
        super().__init__(*args, **kw)
        self.stop = stop

    def request(self, *args, **kw) -> Response:
        if self.stop.is_set():
            raise Stopped
        return super().request(*args, **kw)


def base_name(check: str) -> str:
    return check.split(":", 1)[0]


def label(check: str) -> str:
    name, _, detail = check.partition(":")
    text = LABELS.get(name, name.replace("_", " ").capitalize())
    return f"{text}: {detail.replace('-', ' ')}" if detail else text


def area_of(capability: str, check: str) -> str:
    return TEXT.get(base_name(check), (FALLBACK_AREA[capability],))[0]


def to_bugs(result: CapabilityResult) -> list[Bug]:
    """One bug per failing check. Repeats, and assistant answers that fail the same way, become extra evidence."""
    bugs: dict[str, Bug] = {}
    has_cases = any(f.check.startswith("case:") for f in result.findings)
    for f in result.findings:
        if f.check == "pass_rate" and has_cases:
            continue  # only repeats what the individual questions already show
        key = f"case/{f.evidence.get('category')}" if f.check.startswith("case:") else f.check
        if key in bugs:
            bugs[key].measured["also"].append(mask(f.message))
            bugs[key].severity = max(bugs[key].severity, f.severity)
            continue
        if f.check.startswith("case:"):
            title, impact, fix = CASES.get(f.evidence.get("category"), (
                "The assistant answered a question badly", "Shoppers get unreliable answers.", "Review this reply."))
            area = "assistant"
        else:
            area, title, impact, fix = TEXT.get(base_name(f.check), (
                FALLBACK_AREA[result.capability], "A basic store check failed",
                "Part of the store could not be verified.", "Start with the evidence below."))
        bugs[key] = Bug(f"{result.capability}/{f.check}", f.check, area, f.severity, title, mask(f.message),
                            impact, fix, measured={"evidence": mask(f.evidence), "also": []})
    return list(bugs.values())
