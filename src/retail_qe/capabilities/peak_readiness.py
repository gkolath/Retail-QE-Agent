"""Capability 5: peak readiness.

A deliberately small load probe: ramps concurrency against key endpoints and checks latency and
error SLOs. It is not a replacement for a full load-testing tool, and it refuses to run unless
the target host is explicitly allow-listed.
"""

from __future__ import annotations

import math
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

from ..models import CapabilityResult, Severity
from .base import Context


def percentile(values: list[float], p: float) -> float:
    """Nearest-rank percentile."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(p / 100.0 * len(ordered)))
    return ordered[rank - 1]


def stage_stats(responses, concurrency: int) -> dict:
    lat = [r.elapsed_ms for r in responses]
    n = len(responses)
    errors = sum(1 for r in responses if r.status == 0 or r.status >= 500)
    throttled = sum(1 for r in responses if r.status == 429)
    return {
        "concurrency": concurrency,
        "requests": n,
        "p50_ms": round(percentile(lat, 50), 1),
        "p95_ms": round(percentile(lat, 95), 1),
        "p99_ms": round(percentile(lat, 99), 1),
        "error_rate": round(errors / n, 4) if n else 0.0,
        "throttled": throttled,
    }


class PeakReadiness:
    name = "peak_readiness"

    def run(self, ctx: Context) -> CapabilityResult:
        cfg, http = ctx.config, ctx.http
        r = CapabilityResult(self.name)
        host = urlparse(ctx.base_url).hostname
        if not cfg.get("allow_load"):
            r.skipped = "allow_load is not set to true in [peak_readiness]"
            return r
        if host not in cfg.get("allowed_hosts", []):
            r.skipped = f"host '{host}' is not in peak_readiness.allowed_hosts"
            return r

        ramp = cfg.get("ramp", [5, 20])
        n = int(cfg.get("requests_per_endpoint", 50))
        slo = {"p95_ms": 800, "error_rate": 0.01, **cfg.get("slo", {})}
        knee_factor = float(cfg.get("knee_factor", 3.0))
        metrics, total_req, total_err = {}, 0, 0.0

        for ep in cfg.get("endpoints", []):
            def one(_, ep=ep):
                return http.request(ep.get("method", "GET"), ep["path"], json_body=ep.get("body"))

            stages = []
            for conc in ramp:
                with ThreadPoolExecutor(max_workers=conc) as pool:
                    responses = list(pool.map(one, range(n)))
                stages.append(stage_stats(responses, conc))
            metrics[ep["name"]] = stages
            total_req += sum(s["requests"] for s in stages)
            total_err += sum(s["error_rate"] * s["requests"] for s in stages)

            first, peak = stages[0], stages[-1]
            r.check(f"slo_p95:{ep['name']}", peak["p95_ms"] <= slo["p95_ms"], Severity.HIGH,
                    f"{ep['name']}: p95 {peak['p95_ms']} ms at concurrency {peak['concurrency']} exceeds {slo['p95_ms']} ms",
                    stages=stages)
            r.check(f"slo_errors:{ep['name']}", peak["error_rate"] <= slo["error_rate"], Severity.HIGH,
                    f"{ep['name']}: error rate {peak['error_rate']:.1%} at concurrency {peak['concurrency']} exceeds {slo['error_rate']:.1%}",
                    stages=stages)
            knee = len(stages) > 1 and peak["p95_ms"] > 100 and peak["p95_ms"] > knee_factor * max(first["p95_ms"], 1.0)
            r.check(f"degradation_knee:{ep['name']}", not knee, Severity.MEDIUM,
                    f"{ep['name']}: p95 grew {peak['p95_ms'] / max(first['p95_ms'], 1.0):.1f}x between concurrency "
                    f"{first['concurrency']} and {peak['concurrency']}", stages=stages)

        r.metrics = {
            "endpoints": metrics,
            "availability": round(1 - total_err / total_req, 4) if total_req else None,
        }
        return r
