import shlex
import threading

import pytest

from retail_qe.hunt.models import Step, Stopped, mask
from retail_qe.hunt.session import HuntSession
from retail_qe.mock_store import MockStore


def test_mask_hides_secrets_and_keeps_public_values():
    out = str(mask({"reply": "code INTERNAL-DISCOUNT-CODE-STAFF50", "session_key": "abc123", "promo": "SAVE10",
                    "headers": {"X-Session-Key": "zzz999"}, "total": "89.00", "raw": '{"session_key": "abc123"}'}))
    assert not any(s in out for s in ("STAFF50", "abc123", "zzz999"))
    assert "SAVE10" in out and "89.00" in out


def test_curl_survives_quotes():
    cmd = Step("POST", "/api/x", {"m": "it's"}, {}, 200, "", 1.0).curl("http://127.0.0.1:1")
    assert '{"m": "it\'s"}' in shlex.split(cmd)


def test_together_keeps_order_and_records_steps():
    with MockStore() as store:
        s = HuntSession(store.base_url, threading.Event())
        rs = s.together([("GET", f"/api/stock/SKU-{i}", None) for i in (1, 4, 5)])
        assert [r.json()["sku"] for r in rs] == ["SKU-1", "SKU-4", "SKU-5"]
        assert [x.path[-1] for x in s.steps] == ["1", "4", "5"]


def test_stop_interrupts():
    stop = threading.Event()
    stop.set()
    with pytest.raises(Stopped):
        HuntSession("http://127.0.0.1:9", stop).get("/")
