"""Red / Amber / Green rules. One place, so the dashboard and the reports cannot disagree."""

from __future__ import annotations

from ..models import Severity


def rate_area(bugs, incomplete: bool) -> str:
    if any(b.severity >= Severity.HIGH for b in bugs):
        return "RED"
    if incomplete or any(b.severity == Severity.MEDIUM or b.status == "intermittent" for b in bugs):
        return "AMBER"
    return "GREEN"


def rate_overall(areas, stopped: bool) -> str:
    areas = list(areas)
    if "RED" in areas:
        return "RED"
    return "AMBER" if stopped or "AMBER" in areas else "GREEN"
