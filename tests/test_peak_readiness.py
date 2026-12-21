from conftest import failed
from retail_qe.capabilities.peak_readiness import percentile


def test_percentile_nearest_rank():
    data = list(range(1, 101))
    assert percentile(data, 50) == 50 and percentile(data, 95) == 95 and percentile(data, 99) == 99
    assert percentile([], 95) == 0.0 and percentile([7], 99) == 7


def test_clean_store_passes(run_cap):
    r = run_cap("peak_readiness")
    assert r.findings == [] and r.metrics["availability"] == 1.0


def test_slow_endpoint_breaches_slo(run_cap):
    assert "slo_p95:cart" in failed(run_cap("peak_readiness", defects=["slow"]))


def test_flaky_endpoint_breaches_error_slo(run_cap):
    assert "slo_errors:cart" in failed(run_cap("peak_readiness", defects=["flaky"]))


def test_skipped_without_opt_in(run_cap):
    r = run_cap("peak_readiness", overrides={"allow_load": False})
    assert r.skipped and "allow_load" in r.skipped and r.checks == []


def test_skipped_for_host_not_allowlisted(run_cap):
    r = run_cap("peak_readiness", overrides={"allowed_hosts": ["shop.example.com"]})
    assert r.skipped and "allowed_hosts" in r.skipped
