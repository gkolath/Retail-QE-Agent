from __future__ import annotations

import tomllib
from pathlib import Path

DATA = Path(__file__).parent / "data"


def load_demo_config(base_url: str) -> dict:
    with open(DATA / "demo.toml", "rb") as fh:
        cfg = tomllib.load(fh)
    cfg["target"]["base_url"] = base_url
    cfg["ai_assurance"]["evalset"] = str(DATA / "assistant.jsonl")
    return cfg
