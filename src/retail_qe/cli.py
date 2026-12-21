"""Command line: `retail-qe run --config x.toml`, `retail-qe demo`, `retail-qe serve`
and `retail-qe store`."""

from __future__ import annotations

import argparse
import sys
import threading
import tomllib
from pathlib import Path

from .agent import ORDER, QEAgent
from .demo import load_demo_config
from .mock_store import KNOWN_DEFECTS, REPLAY_PORT, MockStore
from .models import Report, Severity


def _summary(report: Report) -> str:
    lines = [f"Target: {report.target}", f"Highest severity: {report.max_severity().name}", ""]
    lines.append(f"{'capability':<20} {'checks':>8} {'findings':>9}  status")
    for r in report.results:
        d = r.to_dict()
        status = "SKIPPED" if r.skipped else ("PASS" if r.passed else "FAIL")
        lines.append(f"{r.capability:<20} {d['checks_passed']:>3}/{d['checks_run']:<4} {len(r.findings):>9}  {status}")
    findings = sorted(report.findings(), key=lambda f: -f.severity)
    if findings:
        lines += ["", "Findings (worst first):"]
        lines += [f"  [{f.severity.name}] {f.capability}/{f.check}: {f.message[:140]}" for f in findings[:20]]
        if len(findings) > 20:
            lines.append(f"  ... and {len(findings) - 20} more in the report")
    return "\n".join(lines)


def _exit_code(report: Report, fail_on: str) -> int:
    if fail_on == "none":
        return 0
    return 1 if report.max_severity() >= Severity.parse(fail_on) else 0


def _only(value: str | None):
    return [v.strip() for v in value.split(",") if v.strip()] if value else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="retail-qe", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="run the agent against a configured target")
    run.add_argument("--config", required=True, type=Path)
    run.add_argument("--only", help=f"comma-separated subset of: {', '.join(ORDER)}")
    run.add_argument("--out", default="qe-report", type=Path)
    run.add_argument("--fail-on", default="high", choices=["medium", "high", "critical", "none"])

    demo = sub.add_parser("demo", help="run against a synthetic mock store")
    demo.add_argument("--defects", help=f"comma-separated defects to seed: {', '.join(sorted(KNOWN_DEFECTS))}")
    demo.add_argument("--only", help="comma-separated capability subset")
    demo.add_argument("--out", default="qe-report", type=Path)
    demo.add_argument("--fail-on", default="high", choices=["medium", "high", "critical", "none"])

    web = sub.add_parser("serve", help="open the Mission Control dashboard on this computer")
    web.add_argument("--port", default=8420, type=int)
    web.add_argument("--runs-dir", default="qe-runs", type=Path)
    web.add_argument("--no-open", action="store_true", help="do not open a browser")

    shop = sub.add_parser("store", help="keep a demo store running, to replay a bug by hand")
    shop.add_argument("--defects", help="comma-separated bugs to plant")
    shop.add_argument("--port", default=REPLAY_PORT, type=int)

    args = parser.parse_args(argv)
    if args.cmd == "store":
        try:
            with MockStore(port=args.port, defects=_only(args.defects) or []) as store:
                print(f"Demo store running at {store.base_url}\nPress Ctrl+C to stop it.", flush=True)
                threading.Event().wait()
        except KeyboardInterrupt:
            return 0
        except (ValueError, OSError, OverflowError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    if args.cmd == "serve":
        from .server.app import serve

        try:
            return serve(args.port, args.runs_dir, not args.no_open)
        except (OSError, OverflowError) as exc:
            print(f"error: could not start on port {args.port}: {exc}", file=sys.stderr)
            return 2
    try:
        if args.cmd == "run":
            with open(args.config, "rb") as fh:
                cfg = tomllib.load(fh)
            agent = QEAgent(cfg, base_dir=args.config.parent)
            report = agent.run(only=_only(args.only))
        else:
            defects = _only(args.defects) or []
            with MockStore(defects=defects) as store:
                agent = QEAgent(load_demo_config(store.base_url))
                report = agent.run(only=_only(args.only))
    except (ValueError, OSError, tomllib.TOMLDecodeError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    json_path, md_path = QEAgent.write_report(report, args.out)
    print(_summary(report))
    print(f"\nReports: {json_path}  {md_path}")
    return _exit_code(report, args.fail_on)


if __name__ == "__main__":
    sys.exit(main())
