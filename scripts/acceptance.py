"""Full-depth proof that the hunt works. Hunts run one after another so speed checks are not disturbed.

python scripts/acceptance.py [alone] [clean] [mystery]      (default: all three)
"""

import sys
import time
from random import Random

from retail_qe.demo import load_demo_config
from retail_qe.hunt.engine import Hunter
from retail_qe.hunt.score import plant, score
from retail_qe.mock_store import KNOWN_DEFECTS, MockStore


def hunt(planted, seed):
    began = time.monotonic()
    with MockStore(defects=planted) as store:
        r = Hunter(store.base_url, load_demo_config(store.base_url), "deep", seed).run()
    return r, score(set(planted), r.bugs), time.monotonic() - began


def line(name, r, s, secs):
    print(f"{name:26} {r.rating:6} found {len(s['found'])}/{len(s['planted'])} missed={s['missed']} "
          f"false={s['false_alarms']} {secs:.1f}s", flush=True)


def main(parts) -> int:
    bad = 0
    if "alone" in parts:
        n = 0
        for d in sorted(KNOWN_DEFECTS):
            r, s, t = hunt([d], 1)
            n += s["found"] == [d]
            bad += bool(s["missed"] or s["false_alarms"])
            line(d, r, s, t)
        print(f"ALONE: {n}/{len(KNOWN_DEFECTS)} found", flush=True)
    if "clean" in parts:
        runs = [hunt([], i) for i in range(20)]
        green = sum(r.rating == "GREEN" for r, *_ in runs)
        bad += 20 - green
        for i, (r, s, t) in enumerate(runs):
            if r.rating != "GREEN":
                line(f"clean {i}", r, s, t)
        print(f"CLEAN: {green}/20 green", flush=True)
    if "mystery" in parts:
        total = {"planted": 0, "found": 0, "missed": 0, "false_alarms": 0}
        for i in range(20):
            r, s, t = hunt(plant(Random(i)), i)
            line(f"mystery {i}", r, s, t)
            for k in total:
                total[k] += len(s[k])
            bad += bool(s["missed"] or s["false_alarms"])
        print(f"MYSTERY: {total}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["alone", "clean", "mystery"]))
