import pytest
from conftest import failed


def test_clean_store_passes(run_cap):
    r = run_cap("commerce_integrity")
    assert r.findings == [] and r.passed


@pytest.mark.parametrize("defect,check", [
    ("feed_price_drift", "price_consistency"),
    ("feed_stock_mismatch", "stock_consistency"),
    ("bad_total", "total_arithmetic"),
    ("delivery_threshold", "delivery_rule"),
    ("no_qty_cap", "quantity_cap"),
    ("checkout_parity", "checkout_total_parity"),
])
def test_defect_is_caught(run_cap, defect, check):
    r = run_cap("commerce_integrity", defects=[defect])
    assert check in failed(r)


def test_arithmetic_defect_is_critical(run_cap):
    r = run_cap("commerce_integrity", defects=["bad_total"])
    assert not r.passed
    assert max(f.severity for f in r.findings).name == "CRITICAL"


def test_unreachable_feed_is_reported(run_cap):
    r = run_cap("commerce_integrity", overrides={"feed_path": "/missing.json"})
    assert "feed_available" in failed(r)
