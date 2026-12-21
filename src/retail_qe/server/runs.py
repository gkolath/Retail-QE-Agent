"""Runs one hunt at a time, records its events and keeps past runs on disk."""

from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from random import Random

from ..demo import load_demo_config
from ..hunt.engine import Hunter
from ..hunt.models import DEPTHS
from ..hunt.score import TITLES, plant, score
from ..mock_store import KNOWN_DEFECTS, REPLAY_PORT, MockStore

ID = re.compile(r"\d{8}-\d{6}-[0-9a-f]{6}")
MODES = ("mystery", "clean", "choose")
# Seconds between decisions. Hunts run in seconds, so "watch" leaves time to follow them.
PACES = {"watch": 0.3, "fast": 0.0}


class Busy(Exception):
    def __init__(self, run_id: str):
        super().__init__("a hunt is already running")
        self.run_id = run_id


class Run:
    def __init__(self, depth: str, mode: str, planted: set[str], pace: float):
        now = datetime.now(timezone.utc)
        self.id = f"{now:%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
        self.meta = {"id": self.id, "created": now.isoformat(timespec="seconds"), "depth": depth, "mode": mode}
        self.planted, self.pace = planted, pace
        self.events: list[dict] = []
        self.changed = threading.Condition()
        self.stop, self.done = threading.Event(), False

    def emit(self, kind: str, **data) -> None:
        with self.changed:
            self.events.append({"id": len(self.events) + 1, "type": kind, "data": data})
            self.changed.notify_all()


class RunManager:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.lock = threading.Lock()
        self.active: Run | None = None
        self.thread: threading.Thread | None = None

    # -------------------------------------------------------------- control
    def start(self, depth="deep", mode="mystery", defects=None, pace="watch") -> Run:
        if depth not in DEPTHS or mode not in MODES or pace not in PACES:
            raise ValueError("unknown depth, mode or pace")
        planted: set[str] = set()
        if mode == "choose":
            if not isinstance(defects, list) or not defects or not all(isinstance(d, str) for d in defects):
                raise ValueError("choose at least one bug")
            planted = set(defects)
            if planted - KNOWN_DEFECTS:
                raise ValueError("unknown bug")
        elif mode == "mystery":
            planted = plant(Random(secrets.randbits(64)))
        with self.lock:
            if self.active:
                raise Busy(self.active.id)
            run = Run(depth, mode, planted, PACES[pace])
            self._save({**run.meta, "status": "running"})
            self.active = run
            self.thread = threading.Thread(target=self._work, args=(run,), daemon=True)
            self.thread.start()
        return run

    def stop(self, run_id: str) -> bool:
        run = self.active
        if not run or run.id != run_id:
            return False
        run.stop.set()
        return True

    def shutdown(self) -> None:
        run, thread = self.active, self.thread
        if run:
            run.stop.set()
        if thread:
            thread.join(10)

    def _work(self, run: Run) -> None:
        began, status, result, scored, error = time.monotonic(), "failed", None, None, None
        try:
            with MockStore(defects=run.planted) as store:
                hunter = Hunter(store.base_url, load_demo_config(store.base_url), run.meta["depth"],
                                emit=run.emit, stop=run.stop, pace=run.pace,
                                replay_url=f"http://127.0.0.1:{REPLAY_PORT}")
                found = hunter.run()
            result, status = found.to_dict(), "stopped" if found.stopped else "finished"
            s = score(run.planted, found.bugs)
            scored = {k: [{"id": d, "title": TITLES.get(d, d)} for d in v] for k, v in s.items()}
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
        try:
            self._save({**run.meta, "status": status, "seconds": round(time.monotonic() - began, 1), "error": error,
                        "result": result, "score": scored, "events": run.events})
        except OSError as exc:
            error = f"The report could not be saved: {exc}"
        with self.lock:
            self.active = None
        run.done = True
        run.emit("complete", status=status, error=error)

    # -------------------------------------------------------------- storage
    def _save(self, data: dict) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / f"{data['id']}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, default=str), encoding="utf-8")
        os.replace(tmp, path)

    def get(self, run_id: str) -> dict | None:
        """A stored run. While a hunt is running this says nothing about what was planted."""
        if not ID.fullmatch(run_id):
            return None
        try:
            data = json.loads((self.folder / f"{run_id}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or data.get("id") != run_id:
            return None
        active = self.active
        if data.get("status") == "running" and not (active and active.id == run_id):
            data["status"] = "interrupted"
        return {"seconds": None, "result": None, "score": None, "error": None, "events": [], **data}

    def list(self) -> list[dict]:
        out = []
        for path in sorted(self.folder.glob("*.json"), reverse=True) if self.folder.is_dir() else []:
            run = self.get(path.stem)
            if not run:
                continue
            result, scored = run["result"] or {}, run["score"]
            counts = dict.fromkeys(("CRITICAL", "HIGH", "MEDIUM", "LOW"), 0)
            for b in result.get("bugs", []):
                counts[b["severity"]] = counts.get(b["severity"], 0) + 1
            out.append({k: run.get(k) for k in ("id", "created", "depth", "mode", "status", "seconds")} | {
                "rating": result.get("rating"), "counts": counts, "probes": result.get("probes", 0),
                "score": {k: len(v) for k, v in scored.items()} if scored else None})
        return out

    def follow(self, run_id: str, after: int):
        """Yield events after a given number, live if the hunt is running. None means still waiting."""
        run = self.active
        if not run or run.id != run_id:
            stored = self.get(run_id) or {}
            events = stored.get("events", [])
            end = {"id": len(events) + 1, "type": "complete",
                   "data": {"status": stored.get("status"), "error": stored.get("error")}}
            yield from [e for e in [*events, end] if e["id"] > after]
            return
        while True:
            with run.changed:
                if len(run.events) <= after:
                    run.changed.wait(10)
                batch = run.events[after:]
            if not batch:
                yield None
            for e in batch:
                yield e
                after = e["id"]
                if e["type"] == "complete":
                    return
