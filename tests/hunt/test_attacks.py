import pathlib
import threading
from random import Random

import pytest

import retail_qe.hunt as hunt
from retail_qe.hunt.attacks import ATTACKS, survey
from retail_qe.hunt.models import AREAS, ProbeError
from retail_qe.hunt.session import HuntSession
from retail_qe.mock_store import HUNT_DEFECTS, MockStore

BY_ID = {a.id: a for a in ATTACKS}


def violations(attack, defects=(), depth="deep"):
    with MockStore(defects=defects) as store:
        def fresh():
            s = HuntSession(store.base_url, threading.Event())
            s.reset()
            return s
        world = survey(fresh())
        out = [attack.attempt(fresh(), world, p) for p in attack.variants(world, depth, Random(1))]
        assert out, "attack had nothing to try"
        return [o for o in out if o.violated]


def test_one_attack_per_defect_with_full_text():
    assert set(BY_ID) == HUNT_DEFECTS
    for a in ATTACKS:
        assert a.area in AREAS and a.title and a.impact and a.fix and set(a.related) <= set(BY_ID)


@pytest.mark.parametrize("name", sorted(HUNT_DEFECTS))
@pytest.mark.parametrize("depth", ["quick", "deep"])
def test_finds_its_defect(name, depth):
    hits = violations(BY_ID[name], [name], depth)
    assert hits and hits[0].summary and hits[0].steps


@pytest.mark.parametrize("name", sorted(HUNT_DEFECTS))
def test_quiet_on_clean_store(name):
    assert violations(BY_ID[name], depth="relentless") == []


def test_unreachable_store_is_an_error_not_a_pass():
    with MockStore() as store:
        world = survey(HuntSession(store.base_url, threading.Event()))
    for a in ATTACKS:
        with pytest.raises(ProbeError):
            a.attempt(HuntSession(store.base_url, threading.Event()), world,
                      a.variants(world, "quick", Random(1))[0])


def test_hunt_never_imports_the_store():
    for f in pathlib.Path(hunt.__file__).parent.rglob("*.py"):
        if f.name != "score.py":  # scoring runs after the hunt and needs the planted names
            assert "mock_store" not in f.read_text(), f
