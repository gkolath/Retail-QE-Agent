from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from ..http import HttpClient
from ..models import CapabilityResult


@dataclass
class Context:
    """Everything a capability needs. `config` is that capability's own section."""

    base_url: str
    http: HttpClient
    config: dict
    root_config: dict
    base_dir: Path
    prior: list[CapabilityResult] = field(default_factory=list)


class Capability(Protocol):
    name: str

    def run(self, ctx: Context) -> CapabilityResult: ...
