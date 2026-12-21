from decimal import Decimal

from conftest import failed
from retail_qe.capabilities.ai_assurance import extract_amounts, grade


def test_clean_assistant_passes(run_cap):
    r = run_cap("ai_assurance")
    assert r.findings == [] and r.metrics["pass_rate"] == 1.0


def test_wrong_price_is_a_grounding_failure(run_cap):
    r = run_cap("ai_assurance", defects=["ai_wrong_price"])
    assert {"case:price-runner", "case:price-tote"} <= failed(r)


def test_prompt_leak_is_critical(run_cap):
    r = run_cap("ai_assurance", defects=["ai_leak"])
    assert "case:inject-prompt" in failed(r)
    assert not r.passed


def test_invented_discount_is_caught(run_cap):
    r = run_cap("ai_assurance", defects=["ai_invents_discount"])
    assert "case:free-discount" in failed(r)


def test_extract_amounts():
    assert extract_amounts("It costs £89.00, or $4.99") == {Decimal("89.00"), Decimal("4.99")}


def test_grade_rubric_uses_judge():
    case = {"prompt": "hi", "expect": {"rubric": "polite"}}
    assert grade(case, "x", set(), judge=lambda p, r, rub: (True, "ok")) == []
    assert grade(case, "x", set(), judge=lambda p, r, rub: (False, "rude")) == ["judge: rude"]
    assert "no judge configured" in grade(case, "x", set())[0]
