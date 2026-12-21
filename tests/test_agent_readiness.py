from conftest import failed


def test_clean_store_passes(run_cap):
    r = run_cap("agent_readiness")
    assert r.findings == [] and r.metrics["journey_success_rate"] == 1.0


def test_declared_agent_blocked(run_cap):
    r = run_cap("agent_readiness", defects=["block_all_agents"])
    assert "agent_allowed:declared-agent" in failed(r)
    assert "journey_success_rate" in failed(r)


def test_unverified_agent_not_challenged(run_cap):
    r = run_cap("agent_readiness", defects=["no_bot_challenge"])
    assert "agent_challenged:unverified-scraper" in failed(r)


def test_invalid_postcode_accepted(run_cap):
    r = run_cap("agent_readiness", defects=["no_postcode_validation"])
    assert "postcode_validation" in failed(r)


def test_payment_failure(run_cap):
    r = run_cap("agent_readiness", defects=["pay_fails"])
    assert "journey_success_rate" in failed(r)


def test_journey_stops_before_payment_by_default(run_cap):
    # pay_fails would break the journey if it reached payment
    r = run_cap("agent_readiness", defects=["pay_fails"], overrides={"place_test_orders": False})
    assert r.findings == [] and r.metrics["orders_placed"] is False
