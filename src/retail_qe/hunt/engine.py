"""The autonomous hunter: survey, choose, attack, confirm, simplify, report.

Decisions come from a scoring rule, not a language model. Every choice is emitted with its real reason.
"""

from __future__ import annotations

import secrets
import threading
from dataclasses import dataclass, field
from pathlib import Path
from random import Random
from typing import Callable

from ..capabilities.agent_readiness import AgentReadiness
from ..capabilities.ai_assurance import AIAssurance
from ..capabilities.base import Context
from ..capabilities.commerce_integrity import CommerceIntegrity
from ..capabilities.peak_readiness import PeakReadiness
from ..capabilities.release_risk import ReleaseRisk
from ..models import CapabilityResult, Finding, Severity
from . import baseline
from .attacks import ATTACKS, survey
from .models import AREAS, DEPTHS, Bug, Outcome, ProbeError, Stopped, mask, script
from .rag import rate_area, rate_overall
from .session import HuntSession

RETRIES = {"quick": 1, "deep": 3, "relentless": 5}
WEIGHT = {Severity.CRITICAL: 10, Severity.HIGH: 6, Severity.MEDIUM: 3, Severity.LOW: 1, Severity.INFO: 0}
SHRINK_LIMIT = 40
BASELINE = [
    # peak readiness runs first and alone, so nothing else disturbs its timings
    ("peak_readiness", "performance", "Speed under load", "I'm timing the store first, while nothing else is running."),
    ("commerce_integrity", "pricing", "Prices, stock and totals", "Before attacking, I'm checking that everyday baskets add up."),
    ("agent_readiness", "agents", "Shopping agents", "I'm checking that approved agents can buy and unknown bots are challenged."),
    ("ai_assurance", "assistant", "Assistant questions", "I'm asking the assistant questions with known right answers."),
]
NOT_TESTED = [
    "How pages look and behave in a real browser, and accessibility",
    "Real payment providers, refunds and returns",
    "Sign-in, accounts and loyalty",
    "Sustained peak traffic",
]


@dataclass
class HuntResult:
    depth: str
    seed: int
    bugs: list[Bug]
    areas: dict[str, str]
    rating: str
    probes: int
    stopped: bool
    coverage: list[dict]
    release: dict | None
    not_tested: list[str] = field(default_factory=lambda: list(NOT_TESTED))

    def to_dict(self) -> dict:
        return {**self.__dict__, "bugs": [b.to_dict() for b in self.bugs]}


class Hunter:
    def __init__(self, base_url: str, config: dict, depth: str = "deep", seed: int | None = None,
                 emit: Callable = lambda kind, **data: None, stop: threading.Event | None = None, pace: float = 0.0, replay_url: str | None = None):
        if depth not in DEPTHS:
            raise ValueError(f"depth must be one of: {', '.join(DEPTHS)}")
        self.base_url, self.config, self.depth = base_url, config, depth
        self.shown_url = replay_url or base_url  # the address printed in commands people copy
        self.seed = secrets.randbelow(2**31) if seed is None else seed
        self.emit, self.stop, self.pace = emit, stop or threading.Event(), pace
        self.rng = Random(self.seed)
        self.bugs: list[Bug] = []
        self.probes = 0
        # Every line of work the hunt intends to do. An area is only complete when all of its lines are.
        self.coverage = {k: {"attack": k, "area": a, "title": t, "tries": 0, "result": "not run"}
                         for k, a, t, _ in BASELINE}
        self.coverage |= {a.id: {"attack": a.id, "area": a.area, "title": a.title, "tries": 0, "result": "not run"}
                          for a in ATTACKS}
        self._rated: dict[str, str] = {}

    # ------------------------------------------------------------------ run
    def run(self) -> HuntResult:
        stopped = False
        try:
            self.emit("phase", name="survey", text="Exploring the store")
            world = self._survey()
            self.emit("phase", name="baseline", text="Checking the basics")
            self._baseline()
            self.emit("phase", name="hunt", text="Hunting for serious bugs")
            self._hunt(world)
        except Stopped:
            stopped = True
        areas = {a: self._rate(a) for a in AREAS}
        rating = rate_overall(areas.values(), stopped)
        self.bugs.sort(key=lambda b: (-b.severity, b.status != "confirmed", b.title))
        result = HuntResult(self.depth, self.seed, self.bugs, areas, rating, self.probes, stopped,
                            list(self.coverage.values()), self._release())
        self.emit("finished", rating=rating, areas=areas, stopped=stopped, bugs=len(self.bugs), probes=self.probes)
        return result

    def _pause(self) -> None:
        if self.stop.wait(self.pace) if self.pace else self.stop.is_set():
            raise Stopped

    def _survey(self):
        s = HuntSession(self.base_url, self.stop)
        s.reset()
        world = survey(s)
        self.emit("survey", products=len(world.products), promos=len(world.rules["promos"]),
                  max_quantity=world.max_qty)
        return world

    # ------------------------------------------------------------- baseline
    def _check(self, name: str) -> CapabilityResult:
        cap = {"commerce_integrity": CommerceIntegrity, "agent_readiness": AgentReadiness,
               "ai_assurance": AIAssurance, "peak_readiness": PeakReadiness}[name]()
        target = self.config.get("target", {})
        http = baseline.StoppableClient(self.base_url, user_agent=target.get("user_agent", "RetailQE/0.1"),
                                        timeout=float(target.get("timeout_s", 10)), stop=self.stop)
        return cap.run(Context(self.base_url, http, self.config.get(name, {}), self.config, Path.cwd()))

    def _baseline(self) -> None:
        for name, area, title, reason in BASELINE:
            self._pause()
            line = self.coverage[name]
            self.emit("decision", attack=name, area=area, title=title, reason=reason, score=None)
            try:
                HuntSession(self.base_url, self.stop).reset()
                first = self._check(name)
                found = baseline.to_bugs(first)
                tries = min(RETRIES[self.depth], 2 if self.depth == "relentless" else 1) \
                    if name == "peak_readiness" else RETRIES[self.depth]
                for i in range(tries if found else 0):
                    self.emit("confirming", attack=name, area=area, title=title, attempt=i + 1, of=tries)
                    HuntSession(self.base_url, self.stop).reset()
                    again = {b.attack for b in baseline.to_bugs(self._check(name))}
                    for b in found:
                        b.attempts += 1
                        b.reproduced += b.attack in again
            except Stopped:
                raise
            except Exception as exc:
                line["result"] = "incomplete"
                self.emit("incomplete", attack=name, area=area, title=title, error=mask(f"{type(exc).__name__}: {exc}"))
                self._rate(area)
                continue
            line.update(tries=1, result="broken" if found else "held")
            for c in first.checks:
                self.probes += 1
                self.emit("probe", n=self.probes, attack=name, area=baseline.area_of(name, c["name"]),
                          title=baseline.label(c["name"]),
                          verdict="held" if c["passed"] else "broken", steps=[])
            for b in found:
                self._record(b)
            for a in {area, *(b.area for b in found)}:
                self._rate(a)

    # ----------------------------------------------------------------- hunt
    def _score(self, attack, tried: int) -> tuple[float, list[Bug]]:
        links = [b for b in self.bugs if attack.id in self._related.get(b.attack, ())]
        return WEIGHT[attack.severity] * attack.likelihood * 1.5 ** len(links) * 0.6 ** tried, links

    def _hunt(self, world) -> None:
        self._related = {a.id: a.related for a in ATTACKS}
        queue = {a.id: (a, a.variants(world, self.depth, self.rng)) for a in ATTACKS}
        for key, (a, variants) in list(queue.items()):
            if not variants:
                self.coverage[key]["result"] = "incomplete"
                self.emit("incomplete", attack=key, area=a.area, title=a.title, error="The store has nothing to try this on.")
                del queue[key]
        while queue:
            self._pause()
            ranked = {k: self._score(a, self.coverage[k]["tries"]) for k, (a, _) in queue.items()}
            key = max(ranked, key=lambda k: ranked[k][0])
            (attack, variants), (points, links) = queue[key], ranked[key]
            params = variants.pop(0)
            reason = attack.why(params)
            if links and not self.coverage[key]["tries"]:
                reason += f" I moved this up because I confirmed \"{links[-1].title}\"."
            self.emit("decision", attack=key, area=attack.area, title=attack.title, reason=reason, score=round(points, 1))
            done = self._probe(attack, world, params)
            if done or not variants:
                del queue[key]
            self._rate(attack.area)

    def _try(self, attack, world, params) -> Outcome:
        """One attempt on a freshly reset store. A set-up failure gets a single retry."""
        for last in (False, True):
            s = HuntSession(self.base_url, self.stop)
            s.reset()
            try:
                return attack.attempt(s, world, params)
            except ProbeError:
                if last:
                    raise
        raise AssertionError("unreachable")

    def _probe(self, attack, world, params) -> bool:
        """Returns True when this attack needs no further variants."""
        line, tag = self.coverage[attack.id], {"attack": attack.id, "area": attack.area, "title": attack.title}
        line["tries"] += 1
        self.probes += 1
        try:
            out = self._try(attack, world, params)
            self.emit("probe", n=self.probes, **tag, params=mask(params), verdict="broken" if out.violated else "held",
                      steps=[x.to_dict(self.shown_url) for x in out.steps[-12:]])
            if not out.violated:
                if line["result"] == "not run":
                    line["result"] = "held"
                return False
            self.emit("suspect", **tag, summary=mask(out.summary))
            hits, n = 1, RETRIES[self.depth]
            for i in range(n):
                self._pause()
                self.emit("confirming", **tag, attempt=i + 1, of=n)
                hits += self._try(attack, world, params).violated
            small, out = self._shrink(attack, world, params, out)
        except Stopped:
            raise
        except Exception as exc:
            line["result"] = "incomplete"
            self.emit("incomplete", **tag, error=mask(f"{type(exc).__name__}: {exc}"))
            return False
        line["result"] = "broken"
        self._record(Bug(attack.id, attack.id, attack.area, attack.severity, attack.title, out.summary, attack.impact,
                         attack.fix, small, [x.to_dict(self.shown_url) for x in out.steps],
                         script(out.steps, self.shown_url), n + 1, hits,
                         measured=out.measured))
        return True

    def _shrink(self, attack, world, params, out: Outcome) -> tuple[dict, Outcome]:
        """Keep taking the first simpler version that still fails."""
        best, tries, progress = params, 0, True
        while progress and tries < SHRINK_LIMIT:
            progress = False
            for smaller in attack.smaller(best):
                tries += 1
                attempt = self._try(attack, world, smaller)
                if attempt.violated:
                    best, out, progress = smaller, attempt, True
                    break
                if tries >= SHRINK_LIMIT:
                    break
        if best != params:
            self.emit("shrunk", attack=attack.id, area=attack.area, title=attack.title, before=mask(params),
                      after=mask(best))
        return best, out

    def _record(self, bug: Bug) -> None:
        bug.status = "confirmed" if bug.reproduced == bug.attempts else "intermittent"
        self.bugs.append(bug)
        self.emit("bug", attack=bug.attack, area=bug.area, bug=bug.to_dict())

    # -------------------------------------------------------------- ratings
    def _rate(self, area: str) -> str:
        """Current rating. Emitted once the area is finished, or as soon as it has a bug."""
        lines = [c["result"] for c in self.coverage.values() if c["area"] == area]
        bugs = [b for b in self.bugs if b.area == area]
        rating = rate_area(bugs, any(r in ("not run", "incomplete") for r in lines))
        if self._rated.get(area) != rating and (bugs or "not run" not in lines):
            self._rated[area] = rating
            self.emit("area_rag", area=area, rating=rating)
        return rating

    def _release(self) -> dict | None:
        """The original release-risk view. It uses sample revenue, so it never affects the ratings."""
        cfg = self.config.get("release_risk")
        if not cfg:
            return None
        found = CapabilityResult("hunt", findings=[Finding("hunt", b.attack, b.severity, b.title) for b in self.bugs])
        try:
            metrics = ReleaseRisk().run(Context(self.base_url, None, cfg, self.config, Path.cwd(), [found])).metrics
        except Exception:
            return None
        return {"decision": metrics["decision"], "revenue_at_risk": metrics["total_revenue_at_risk"], "sample_data": True}
