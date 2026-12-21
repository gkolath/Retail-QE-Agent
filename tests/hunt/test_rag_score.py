from random import Random

import pytest

from retail_qe.hunt.models import Bug
from retail_qe.hunt.rag import rate_area, rate_overall
from retail_qe.hunt.score import CREDITS, MASKS, SEVERITIES, plant, score
from retail_qe.mock_store import KNOWN_DEFECTS
from retail_qe.models import Severity


def bug(sev="HIGH", status="confirmed", attack="x"):
    return Bug("1", attack, "pricing", Severity[sev], "t", "s", "i", "f", status=status)


@pytest.mark.parametrize("bugs,incomplete,want", [
    ([], False, "GREEN"), ([bug("LOW")], False, "GREEN"), ([], True, "AMBER"), ([bug("MEDIUM")], False, "AMBER"),
    ([bug("LOW", "intermittent")], False, "AMBER"), ([bug("HIGH")], False, "RED"), ([bug("CRITICAL")], True, "RED"),
    ([bug("HIGH", "intermittent")], False, "RED")])
def test_area(bugs, incomplete, want):
    assert rate_area(bugs, incomplete) == want


def test_overall():
    assert rate_overall(["GREEN"] * 7, False) == "GREEN"
    assert rate_overall(["GREEN"] * 7, True) == "AMBER"
    assert rate_overall(["GREEN", "AMBER"], False) == "AMBER"
    assert rate_overall(["AMBER", "RED"], True) == "RED"


def test_plant_is_varied_and_never_masks():
    seen = set()
    for i in range(500):
        p = plant(Random(i))
        seen |= p
        assert 5 <= len(p) <= 8 and p <= KNOWN_DEFECTS
        assert sum(SEVERITIES[d] == "CRITICAL" for d in p) >= 2
        assert not any(pair <= p for pair in MASKS)
    assert seen == KNOWN_DEFECTS


def test_every_defect_can_be_credited():
    assert set(CREDITS.values()) == KNOWN_DEFECTS == set(SEVERITIES)


def test_score_counts_each_defect_once():
    s = score({"ai_leak", "slow"}, [bug(attack=a) for a in ("case:inject-prompt", "case:inject-codes", "pass_rate")])
    assert (s["found"], s["missed"], s["false_alarms"]) == (["ai_leak"], ["slow"], [])


def test_unexplained_bug_is_a_false_alarm():
    assert score({"slow"}, [bug(attack="oversell")])["false_alarms"] == ["oversell"]
