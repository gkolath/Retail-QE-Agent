"""The QE agent: runs the enabled capabilities in a fixed order and assembles one report."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from .capabilities.agent_readiness import AgentReadiness
from .capabilities.ai_assurance import AIAssurance, Judge, anthropic_judge
from .capabilities.base import Context
from .capabilities.commerce_integrity import CommerceIntegrity
from .capabilities.peak_readiness import PeakReadiness
from .capabilities.release_risk import ReleaseRisk
from .http import HttpClient
from .models import CapabilityResult, Report, Severity

# release_risk runs last because it reads the findings of the others.
ORDER = ["commerce_integrity", "agent_readiness", "ai_assurance", "peak_readiness", "release_risk"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class QEAgent:
    def __init__(self, config: dict, base_dir: Path | str | None = None, judge: Judge | None = None):
        self.config = config
        self.base_dir = Path(base_dir) if base_dir else Path.cwd()
        self.judge = judge

    def _capabilities(self) -> dict:
        judge = self.judge
        if judge is None and self.config.get("ai_assurance", {}).get("judge") == "anthropic":
            judge = anthropic_judge()
        return {
            "commerce_integrity": CommerceIntegrity(),
            "agent_readiness": AgentReadiness(),
            "ai_assurance": AIAssurance(judge=judge),
            "peak_readiness": PeakReadiness(),
            "release_risk": ReleaseRisk(),
        }

    def run(self, only: list[str] | None = None) -> Report:
        target = self.config.get("target", {})
        base_url = target["base_url"]
        enabled = set(self.config.get("agent", {}).get("enabled", ORDER))
        if only:
            unknown = set(only) - set(ORDER)
            if unknown:
                raise ValueError(f"unknown capability: {', '.join(sorted(unknown))}")
            enabled = set(only)

        http = HttpClient(base_url, user_agent=target.get("user_agent", "RetailQE/0.1"),
                          timeout=float(target.get("timeout_s", 10)))
        caps = self._capabilities()
        started, results = _now(), []
        for name in ORDER:
            if name not in enabled:
                continue
            ctx = Context(base_url, http, self.config.get(name, {}), self.config, self.base_dir, list(results))
            try:
                result = caps[name].run(ctx)
            except Exception as exc:  # a crashing capability must not hide the others
                result = CapabilityResult(name)
                result.check("capability_crashed", False, Severity.HIGH, f"{type(exc).__name__}: {exc}")
            results.append(result)
        return Report(target.get("name", base_url), base_url, started, _now(), results)

    @staticmethod
    def write_report(report: Report, out_dir: Path | str) -> tuple[Path, Path]:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        json_path, md_path = out / "report.json", out / "report.md"
        json_path.write_text(report.to_json(), encoding="utf-8")
        md_path.write_text(report.to_markdown(), encoding="utf-8")
        return json_path, md_path
