import json

import pytest

from retail_qe import QEAgent
from retail_qe.cli import main
from retail_qe.demo import load_demo_config
from retail_qe.mock_store import MockStore


def test_full_run_order_and_shape():
    with MockStore() as store:
        report = QEAgent(load_demo_config(store.base_url)).run()
    assert [r.capability for r in report.results] == [
        "commerce_integrity", "agent_readiness", "ai_assurance", "peak_readiness", "release_risk"]
    d = json.loads(report.to_json())
    assert d["max_severity"] == "MEDIUM"
    assert "# " in report.to_markdown()


def test_unknown_capability_rejected():
    with MockStore() as store:
        with pytest.raises(ValueError):
            QEAgent(load_demo_config(store.base_url)).run(only=["nope"])


def test_unknown_defect_rejected():
    with pytest.raises(ValueError):
        MockStore(defects=["typo"])


def test_crashing_capability_is_recorded_not_raised():
    with MockStore() as store:
        cfg = load_demo_config(store.base_url)
        cfg["ai_assurance"]["evalset"] = "/does/not/exist.jsonl"
        report = QEAgent(cfg).run(only=["ai_assurance"])
    assert [f.check for f in report.results[0].findings] == ["capability_crashed"]


def test_cli_demo_exit_codes(tmp_path):
    assert main(["demo", "--out", str(tmp_path / "ok")]) == 0
    assert main(["demo", "--defects", "bad_total", "--out", str(tmp_path / "bad")]) == 1
    assert main(["demo", "--defects", "bad_total", "--fail-on", "none", "--out", str(tmp_path / "n")]) == 0
    assert (tmp_path / "bad" / "report.json").exists() and (tmp_path / "bad" / "report.md").exists()


def test_cli_bad_input_returns_2(tmp_path):
    assert main(["demo", "--defects", "typo", "--out", str(tmp_path)]) == 2
    assert main(["run", "--config", str(tmp_path / "missing.toml")]) == 2
