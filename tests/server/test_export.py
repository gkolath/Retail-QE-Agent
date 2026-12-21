import re

from retail_qe.hunt.models import AREAS
from retail_qe.server.export import render_html

EVIL = '<img src=x onerror=alert(1)>'
STEP = {"method": "POST", "path": "/api/cart", "body": {"note": EVIL}, "status": 200, "response": EVIL,
        "elapsed_ms": 1.0, "curl": "curl -X POST http://127.0.0.1/api/cart"}
BUG = {"id": "b", "attack": "b", "area": "pricing", "severity": "HIGH", "title": EVIL, "summary": "It broke",
       "impact": "Costly", "fix": "Mend it", "params": {}, "steps": [STEP], "attempts": 4, "reproduced": 4,
       "status": "confirmed", "measured": {}}
RUN = {"id": "20261221-000000-abcdef", "created": "2026-12-21T00:00:00+00:00", "seconds": 3, "status": "finished",
       "depth": "deep", "mode": "mystery",
       "result": {"rating": "RED", "areas": {a: "GREEN" for a in AREAS} | {"pricing": "RED"}, "bugs": [BUG],
                  "probes": 9, "seed": 1, "stopped": False, "not_tested": ["Refunds"],
                  "coverage": [{"attack": "b", "area": "pricing", "title": "T", "tries": 1, "result": "broken"}],
                  "release": {"decision": "HOLD", "revenue_at_risk": 8750.0, "sample_data": True}},
       "score": {"planted": [{"id": "x", "title": "Hidden X"}], "found": [], "missed": [{"id": "x", "title": "Hidden X"}],
                 "false_alarms": []}}


def test_report_is_complete_and_self_contained():
    page = render_html(RUN)
    for text in [*AREAS.values(), "It broke", "Costly", "Mend it", "curl -X POST", "Refunds", "Sample data",
                 "Missed", "Hidden X", "4 of 4", "retail-qe store --defects x"]:
        assert text in page, text
    assert len(re.findall(r'class="rag [a-z]+">(?:Red|Amber|Green)<', page)) == 8
    assert not re.search(r'<(?:script|link|img|iframe)\b|url\(|@import', page)
    assert "@media print" in page


def test_store_text_is_escaped():
    page = render_html(RUN)
    assert "<img" not in page and "&lt;img src=x" in page


def test_unfinished_run_still_renders():
    page = render_html({**RUN, "result": None, "score": None, "status": "interrupted"})
    assert "did not finish" in page
