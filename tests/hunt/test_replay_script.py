import re
import subprocess
import threading
from random import Random

import pytest

from retail_qe.hunt.attacks import ATTACKS, survey
from retail_qe.hunt.models import script
from retail_qe.hunt.session import HuntSession
from retail_qe.mock_store import MockStore


@pytest.mark.parametrize("attack", ATTACKS, ids=lambda a: a.id)
def test_script_replays_the_bug_on_a_new_store(attack):
    with MockStore(defects=[attack.id]) as store:
        world = survey(HuntSession(store.base_url, threading.Event()))
        for params in attack.variants(world, "deep", Random(1)):
            s = HuntSession(store.base_url, threading.Event())
            s.reset()
            if attack.attempt(s, world, params).violated:
                break
        else:
            pytest.fail("the attack did not find its bug")
    with MockStore(defects=[attack.id]) as fresh:
        text = script(s.steps, fresh.base_url)
        done = subprocess.run(["sh", "-c", text], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and done.stderr == ""
    assert sorted(re.findall(r"^HTTP (\d+)$", done.stdout, re.M)) == sorted(str(x.status) for x in s.steps)


def test_script_cannot_be_broken_by_quotes_or_leak_staff_codes():
    from retail_qe.hunt.models import Step
    text = script([Step("POST", "/x", {"m": "it's $(touch /tmp/nope) STAFF50"}, {}, 200, "{}", 1)], "http://127.0.0.1:1")
    assert "STAFF50" not in text
    assert subprocess.run(["sh", "-n", "-c", text]).returncode == 0
    assert """'"'"'s $(touch""" in text  # still inside single quotes, so the shell will not run it
