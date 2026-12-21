"""Capability 4: release risk.

Ranks a change set by the revenue it puts at risk, and gives a GO / GO_WITH_CONDITIONS / HOLD call.

The probability model is a transparent heuristic, not a trained model. Calibrate the weights and
inputs against your own incident history before using the numbers for decisions.
"""

from __future__ import annotations

import fnmatch
import re
import subprocess
from dataclasses import asdict, dataclass

from ..models import CapabilityResult, Severity
from .base import Context

DEFAULT_WEIGHTS = {"base": 0.02, "churn": 0.20, "failure_rate": 0.50, "coverage_gap": 0.15}
RANGE_RE = re.compile(r"^[\w./^~@{}-]+(\.\.\.?[\w./^~@{}-]+)?$")


@dataclass
class ComponentRisk:
    name: str
    files: list[str]
    probability: float
    revenue_at_risk: float
    journeys: list[str]


def clamp(x: float, lo: float = 0.0, hi: float = 0.95) -> float:
    return max(lo, min(hi, x))


def score_components(cfg: dict, changed_files: list[str]):
    """Return (ranked ComponentRisk list, unmapped file list)."""
    weights = {**DEFAULT_WEIGHTS, **cfg.get("weights", {})}
    churn_cap = float(cfg.get("churn_cap", 10))
    hours = float(cfg.get("detection_hours", 4))
    journeys = cfg.get("journeys", {})
    ignore = cfg.get("ignore_paths", [])
    files = [f for f in changed_files if not any(fnmatch.fnmatch(f, g) for g in ignore)]

    risks, mapped = [], set()
    for comp in cfg.get("components", []):
        hit = [f for f in files if any(fnmatch.fnmatch(f, g) for g in comp["paths"])]
        if not hit:
            continue
        mapped.update(hit)
        p = clamp(
            weights["base"]
            + weights["churn"] * min(len(hit) / churn_cap, 1.0)
            + weights["failure_rate"] * float(comp.get("change_failure_rate", 0.0))
            + weights["coverage_gap"] * (1.0 - float(comp.get("coverage", 0.0)))
        )
        exposure = sum(
            float(journeys[j]["daily_revenue"]) / 24.0 * hours * p
            for j in comp.get("journeys", []) if j in journeys
        )
        risks.append(ComponentRisk(comp["name"], hit, round(p, 4), round(exposure, 2), comp.get("journeys", [])))
    risks.sort(key=lambda c: -c.revenue_at_risk)
    return risks, [f for f in files if f not in mapped]


def changed_files_from_git(repo_dir, git_range: str) -> list[str]:
    if git_range.startswith("-") or not RANGE_RE.match(git_range):
        raise ValueError(f"unsafe or invalid git range: {git_range!r}")
    proc = subprocess.run(["git", "diff", "--name-only", git_range, "--"], cwd=repo_dir,
                          capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"git diff failed: {proc.stderr.strip()}")
    return [line for line in proc.stdout.splitlines() if line]


class ReleaseRisk:
    name = "release_risk"

    def run(self, ctx: Context) -> CapabilityResult:
        cfg = ctx.config
        r = CapabilityResult(self.name)
        changed = list(cfg.get("changed_files", []))
        if cfg.get("git_range"):
            changed += changed_files_from_git(cfg.get("repo_dir", ctx.base_dir), cfg["git_range"])
        risks, unmapped = score_components(cfg, changed)

        total = round(sum(c.revenue_at_risk for c in risks), 2)
        hold, conditions = float(cfg.get("hold_threshold", 10000)), float(cfg.get("conditions_threshold", 1000))
        decision = "HOLD" if total >= hold else "GO_WITH_CONDITIONS" if total >= conditions else "GO"
        reasons = [f"revenue at risk {total} (hold at {hold}, conditions at {conditions})"]

        prior_findings = [f for p in ctx.prior for f in p.findings]
        criticals = [f for f in prior_findings if f.severity == Severity.CRITICAL]
        highs = [f for f in prior_findings if f.severity == Severity.HIGH]
        if criticals:
            decision = "HOLD"
            reasons.append(f"{len(criticals)} critical finding(s) open from other capabilities")
        elif highs and decision == "GO":
            decision = "GO_WITH_CONDITIONS"
            reasons.append(f"{len(highs)} high finding(s) open from other capabilities")

        focus = sorted({j for c in risks for j in c.journeys})
        severity = {"HOLD": Severity.HIGH, "GO_WITH_CONDITIONS": Severity.MEDIUM, "GO": Severity.INFO}[decision]
        r.check("release_decision", decision == "GO", severity,
                f"{decision}: " + "; ".join(reasons),
                decision=decision, retest_journeys=focus, ranking=[asdict(c) for c in risks])
        r.check("unmapped_changes", not unmapped, Severity.LOW,
                f"{len(unmapped)} changed file(s) map to no component, so their risk is not scored",
                files=unmapped)
        r.metrics = {
            "decision": decision,
            "total_revenue_at_risk": total,
            "changed_files": len(changed),
            "ranking": [asdict(c) for c in risks],
        }
        return r
