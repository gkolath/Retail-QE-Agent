"""Result and report models shared by every capability."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import IntEnum


class Severity(IntEnum):
    INFO = 0
    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4

    @classmethod
    def parse(cls, name: str) -> "Severity":
        return cls[name.strip().upper()]


@dataclass
class Finding:
    capability: str
    check: str
    severity: Severity
    message: str
    evidence: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "capability": self.capability,
            "check": self.check,
            "severity": self.severity.name,
            "message": self.message,
            "evidence": self.evidence,
        }


@dataclass
class CapabilityResult:
    capability: str
    findings: list[Finding] = field(default_factory=list)
    checks: list[dict] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    skipped: str | None = None

    def check(self, name: str, ok: bool, severity: Severity, message: str, **evidence) -> bool:
        """Record one check. A failed check becomes a finding at the given severity."""
        self.checks.append({"name": name, "passed": bool(ok)})
        if not ok:
            self.findings.append(Finding(self.capability, name, severity, message, evidence))
        return bool(ok)

    @property
    def passed(self) -> bool:
        return not any(f.severity >= Severity.HIGH for f in self.findings)

    def to_dict(self) -> dict:
        return {
            "capability": self.capability,
            "passed": self.passed,
            "skipped": self.skipped,
            "checks_run": len(self.checks),
            "checks_passed": sum(1 for c in self.checks if c["passed"]),
            "metrics": self.metrics,
            "findings": [f.to_dict() for f in self.findings],
        }


@dataclass
class Report:
    target: str
    base_url: str
    started_at: str
    finished_at: str
    results: list[CapabilityResult]

    def findings(self) -> list[Finding]:
        return [f for r in self.results for f in r.findings]

    def max_severity(self) -> Severity:
        return max((f.severity for f in self.findings()), default=Severity.INFO)

    def to_dict(self) -> dict:
        return {
            "target": self.target,
            "base_url": self.base_url,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "max_severity": self.max_severity().name,
            "results": [r.to_dict() for r in self.results],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, default=str)

    def to_markdown(self) -> str:
        lines = [
            f"# QE report: {self.target}",
            "",
            f"Base URL: `{self.base_url}`  ",
            f"Run: {self.started_at} to {self.finished_at}  ",
            f"Highest severity: **{self.max_severity().name}**",
            "",
            "| Capability | Checks passed | Findings | Status |",
            "| --- | --- | --- | --- |",
        ]
        for r in self.results:
            d = r.to_dict()
            status = "SKIPPED" if r.skipped else ("PASS" if r.passed else "FAIL")
            lines.append(
                f"| {r.capability} | {d['checks_passed']}/{d['checks_run']} | {len(r.findings)} | {status} |"
            )
        for r in self.results:
            if r.skipped:
                lines += ["", f"## {r.capability}", "", f"Skipped: {r.skipped}"]
                continue
            lines += ["", f"## {r.capability}", ""]
            if r.metrics:
                lines += ["Metrics:", "", "```json", json.dumps(r.metrics, indent=2, default=str), "```", ""]
            if not r.findings:
                lines.append("No findings.")
            for f in sorted(r.findings, key=lambda x: -x.severity):
                lines.append(f"- **{f.severity.name}** `{f.check}`: {f.message}")
                if f.evidence:
                    ev = json.dumps(f.evidence, default=str)
                    lines.append(f"  - evidence: `{ev[:400]}{'...' if len(ev) > 400 else ''}`")
        return "\n".join(lines) + "\n"
