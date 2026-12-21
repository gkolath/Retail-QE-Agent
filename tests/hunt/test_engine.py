import threading
import time

import pytest

from retail_qe.demo import load_demo_config
from retail_qe.hunt import engine
from retail_qe.hunt.attacks import ATTACKS
from retail_qe.hunt.engine import Hunter
from retail_qe.hunt.models import AREAS, Outcome, ProbeError
from retail_qe.mock_store import MockStore


@pytest.fixture(autouse=True)
def light_load(monkeypatch):
    real = engine.PeakReadiness.run

    def run(self, ctx):
        ctx.config = {**ctx.config, "requests_per_endpoint": 4}
        return real(self, ctx)

    monkeypatch.setattr(engine.PeakReadiness, "run", run)


def hunt(defects=(), depth="deep", seed=7, stop=None, on=None):
    events = []

    def emit(kind, **data):
        events.append((kind, data))
        if on:
            on(kind, data)

    with MockStore(defects=defects) as store:
        r = Hunter(store.base_url, load_demo_config(store.base_url), depth, seed, emit, stop or threading.Event()).run()
    return r, events


def of(events, kind):
    return [d for k, d in events if k == kind]


def test_clean_store_is_green_everywhere():
    r, ev = hunt()
    assert r.bugs == [] and r.rating == "GREEN" and r.areas == {a: "GREEN" for a in AREAS}
    assert of(ev, "finished") and all(c["result"] == "held" for c in r.coverage)


def test_confirmed_bug_pulls_related_attacks_forward_and_says_why():
    _, ev = hunt(["double_payment"])
    kinds = [(k, d.get("attack")) for k, d in ev]
    after = [d for k, d in ev[kinds.index(("bug", "double_payment")):] if k == "decision"]
    first = next(d for d in after if d["attack"] in ("payment_race", "stale_total"))
    assert "One checkout can be charged twice" in first["reason"]


def test_shrinks_to_the_smallest_basket():
    r, ev = hunt(["combination_total"])
    bug = next(b for b in r.bugs if b.attack == "combination_total")
    assert sorted(q for _, q in bug.params["items"]) == [1, 3] and bug.params["promo"] == "SAVE10"
    assert bug.status == "confirmed" and bug.steps[0]["curl"].startswith("curl")


def test_same_seed_same_choices():
    a, b = (([d["title"] + d["reason"] for d in of(hunt(seed=3)[1], "decision")]) for _ in range(2))
    assert a == b


class Fake(type(ATTACKS[0])):
    id, area, related = "fake", "pricing", ()

    def __init__(self, results):
        self.results = iter(results)

    def variants(self, *a):
        return [{}]

    def attempt(self, s, world, p):
        r = next(self.results, False)
        if isinstance(r, Exception):
            raise r
        return Outcome(r, "it broke", s.steps)


def test_failed_probe_is_incomplete_not_a_pass(monkeypatch):
    monkeypatch.setattr(engine, "ATTACKS", [Fake([RuntimeError("boom"), RuntimeError("boom")]), ATTACKS[0]])
    r, _ = hunt()
    assert r.areas["pricing"] == "AMBER" and r.rating == "AMBER"
    assert {c["attack"]: c["result"] for c in r.coverage if c["attack"] in ("fake", "double_payment")} == {
        "fake": "incomplete", "double_payment": "held"}


def test_sometimes_failing_is_intermittent(monkeypatch):
    monkeypatch.setattr(engine, "ATTACKS", [Fake([True, False, True, False])])
    bug = hunt()[0].bugs[0]
    assert (bug.status, bug.reproduced, bug.attempts) == ("intermittent", 2, 4)


def test_probe_error_is_retried_once(monkeypatch):
    monkeypatch.setattr(engine, "ATTACKS", [Fake([ProbeError("blip"), False])])
    assert hunt()[0].areas["pricing"] == "GREEN"


@pytest.mark.parametrize("when", ["phase", "confirming"])
def test_stop_is_quick_and_never_green(when):
    stop, at = threading.Event(), []

    def on(kind, _):
        if kind == when and not at:
            at.append(time.monotonic())
            stop.set()

    r, ev = hunt(["payment_race"], stop=stop, on=on)
    assert time.monotonic() - at[0] < 5
    assert r.stopped and r.rating != "GREEN" and of(ev, "finished")[0]["stopped"]


@pytest.mark.parametrize("defect,area", [("bad_total", "pricing"), ("ai_leak", "assistant"), ("slow", "performance"),
                                         ("block_all_agents", "agents"), ("checkout_parity", "checkout")])
def test_existing_checks_feed_the_hunt(defect, area, monkeypatch):
    if defect == "slow":  # every attack would wait on the slow cart, and only the speed check matters here
        monkeypatch.setattr(engine, "ATTACKS", ATTACKS[-1:])
    r, _ = hunt([defect], depth="quick")
    assert r.areas[area] == "RED"
    assert all(b.title and b.impact and b.fix for b in r.bugs)


def test_release_decision_is_separate():
    r, _ = hunt()
    assert r.release["decision"] == "GO_WITH_CONDITIONS" and r.release["sample_data"] is True
    assert hunt(["double_payment"])[0].release["decision"] == "HOLD"


def test_one_leak_is_one_bug_with_all_its_evidence():
    r, _ = hunt(["ai_leak"], depth="quick")
    assert len(r.bugs) == 1 and len(r.bugs[0].measured["also"]) == 1


def test_probe_names_are_plain_english():
    _, ev = hunt()
    titles = [d["title"] for d in of(ev, "probe")]
    assert "Response time: product" in titles and not any("slo" in t for t in titles)


def test_commands_point_at_the_replay_address():
    with MockStore(defects=["double_payment"]) as store:
        r = Hunter(store.base_url, load_demo_config(store.base_url), "quick", replay_url="http://127.0.0.1:8421").run()
    assert all("127.0.0.1:8421" in s["curl"] for s in r.bugs[0].steps)
