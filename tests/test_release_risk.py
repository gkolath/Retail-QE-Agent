import pytest

from retail_qe.capabilities.release_risk import changed_files_from_git, clamp, score_components

CFG = {
    "detection_hours": 4,
    "journeys": {"checkout": {"daily_revenue": 240000}},
    "components": [{"name": "checkout", "paths": ["src/checkout/*"], "journeys": ["checkout"],
                    "change_failure_rate": 0.1, "coverage": 0.5}],
}


def test_probability_and_exposure_math():
    risks, unmapped = score_components(CFG, ["src/checkout/a.py"])
    # p = 0.02 + 0.20*(1/10) + 0.50*0.1 + 0.15*0.5 = 0.165 ; exposure = 240000/24*4*0.165 = 6600
    assert risks[0].probability == pytest.approx(0.165)
    assert risks[0].revenue_at_risk == pytest.approx(6600.0)
    assert unmapped == []


def test_unmapped_and_ignored_files():
    cfg = {**CFG, "ignore_paths": ["docs/*"]}
    _, unmapped = score_components(cfg, ["docs/a.md", "src/other/b.py"])
    assert unmapped == ["src/other/b.py"]


def test_clamp():
    assert clamp(2.0) == 0.95 and clamp(-1) == 0.0


@pytest.mark.parametrize("bad", ["--output=/tmp/x", "main; rm -rf /", "a b"])
def test_git_range_rejects_injection(bad):
    with pytest.raises(ValueError):
        changed_files_from_git(".", bad)


def test_clean_run_is_go_with_conditions(run_cap):
    r = run_cap("release_risk")
    assert r.metrics["decision"] == "GO_WITH_CONDITIONS"


def test_critical_finding_forces_hold(run_cap):
    r = run_cap("release_risk", defects=["bad_total"],
                prior_caps=["commerce_integrity", "release_risk"])
    assert r.metrics["decision"] == "HOLD"


def test_no_changes_is_go(run_cap):
    r = run_cap("release_risk", overrides={"changed_files": []})
    assert r.metrics["decision"] == "GO"
