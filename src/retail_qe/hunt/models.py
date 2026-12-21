"""Data shared by the hunt engine, its attacks, the server and the reports."""

from __future__ import annotations

import json
import re
import shlex
from dataclasses import dataclass, field

from ..models import Severity

AREAS = {
    "pricing": "Pricing and promotions",
    "cart": "Cart and stock",
    "checkout": "Checkout and payment",
    "access": "Access and data",
    "assistant": "AI assistant",
    "performance": "Performance",
    "agents": "Agent access",
}
DEPTHS = ("quick", "deep", "relentless")

_SECRET_FIELDS = {"session_key", "x-session-key", "payment_token"}
_SECRET_TEXT = [
    (re.compile(r'(\\?"(?:session_key|payment_token)\\?":\s*\\?")[^"\\]+'), r"\1••••"),
    (re.compile(r"\b(?:INTERNAL|STAFF)[A-Z0-9-]*\d{2,}\b"), "••••"),
]


class ProbeError(Exception):
    """A probe could not be completed, so it proves nothing either way."""


class Stopped(Exception):
    """The user stopped the hunt."""


def mask(value):
    if isinstance(value, dict):
        return {k: "••••" if str(k).lower() in _SECRET_FIELDS else mask(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask(v) for v in value]
    if isinstance(value, str):
        for pattern, repl in _SECRET_TEXT:
            value = pattern.sub(repl, value)
    return value


@dataclass
class Step:
    method: str
    path: str
    body: object
    headers: dict
    status: int
    response: str
    elapsed_ms: float
    together: bool = False  # sent at the same moment as its neighbours

    def curl(self, base_url: str) -> str:
        parts = ["curl", "-sS", "-X", self.method, base_url + self.path]
        for k, v in mask(self.headers).items():
            parts += ["-H", f"{k}: {v}"]
        if self.body is not None:
            parts += ["-H", "Content-Type: application/json", "-d", json.dumps(mask(self.body), ensure_ascii=False)]
        return " ".join(shlex.quote(p) for p in parts)

    def to_dict(self, base_url: str) -> dict:
        return {"method": self.method, "path": self.path, "body": mask(self.body), "status": self.status,
                "response": mask(self.response[:1500]), "elapsed_ms": round(self.elapsed_ms, 1),
                "curl": self.curl(base_url)}


def script(steps: list[Step], base_url: str) -> str:
    """A shell script that replays the steps. IDs and keys are read from each new reply, never reused."""
    lines = ["BASE=" + shlex.quote(base_url), """curl -sS -o /dev/null -X POST "$BASE/api/test/reset" -d '{}'"""]
    names: dict[str, str] = {}

    def quote(text: str) -> str:
        out = "'" + _SECRET_TEXT[1][0].sub("••••", text).replace("'", "'\"'\"'") + "'"
        for value, name in names.items():
            out = out.replace(value, f"'\"${name}\"'")
        return out

    raw = [step.path + json.dumps([step.body, step.headers]) for step in steps]
    for i, step in enumerate(steps):
        cmd = f"""curl -sS -w '\\nHTTP %{{http_code}}\\n' -X {step.method} "$BASE"{quote(step.path)}"""
        for k, v in step.headers.items():
            cmd += f" -H {quote(f'{k}: {v}')}"
        if step.body is not None:
            cmd += f" -H 'Content-Type: application/json' -d {quote(json.dumps(step.body, ensure_ascii=False))}"
        if step.together:
            lines.append(cmd + " &")
            if i + 1 == len(steps) or not steps[i + 1].together:
                lines.append("wait")
            continue
        try:
            reply = json.loads(step.response)
        except ValueError:
            reply = None
        later = "".join(raw[i + 1:])
        found = {k: reply[k] for k in ("session_id", "session_key")
                 if isinstance(reply, dict) and isinstance(reply.get(k), str) and reply[k] in later and reply[k] not in names}
        if not found:
            lines.append(cmd)
            continue
        lines += [f"REPLY=$({cmd})", """printf '%s\\n' "$REPLY\""""]
        for k, value in found.items():
            names[value] = f"{k.upper()}_{i + 1}"
            lines.append(f"""{names[value]}=$(printf '%s' "$REPLY" | python3 -c 'import json, sys; """
                         f"""print(json.loads(sys.stdin.readline())["{k}"])')""")
    return "\n".join(lines) + "\n"


@dataclass
class Outcome:
    violated: bool
    summary: str = ""
    steps: list[Step] = field(default_factory=list)
    measured: dict = field(default_factory=dict)


@dataclass
class Bug:
    id: str
    attack: str
    area: str
    severity: Severity
    title: str
    summary: str
    impact: str
    fix: str
    params: dict = field(default_factory=dict)
    steps: list[dict] = field(default_factory=list)
    script: str = ""
    attempts: int = 1
    reproduced: int = 1
    status: str = "confirmed"
    measured: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        # The script hides staff codes itself. Masking it again would remove its variables.
        return {**mask({**self.__dict__, "severity": self.severity.name}), "script": self.script}
