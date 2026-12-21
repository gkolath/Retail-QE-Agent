import pytest

from retail_qe import QEAgent
from retail_qe.demo import load_demo_config
from retail_qe.mock_store import MockStore


@pytest.fixture
def run_cap():
    """run_cap("commerce_integrity", defects=["bad_total"], overrides={...}) -> CapabilityResult"""

    def _run(capability, defects=(), overrides=None, judge=None, prior_caps=None):
        with MockStore(defects=defects) as store:
            cfg = load_demo_config(store.base_url)
            for key, value in (overrides or {}).items():
                cfg[capability][key] = value
            report = QEAgent(cfg, judge=judge).run(only=prior_caps or [capability])
            return next(r for r in report.results if r.capability == capability)

    return _run


def failed(result):
    return {f.check for f in result.findings}
