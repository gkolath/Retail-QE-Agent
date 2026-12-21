"""An HTTP session that records every request, so any bug can be replayed step by step."""

from __future__ import annotations

import threading

from ..http import HttpClient, Response, try_json
from .models import ProbeError, Step, Stopped


class HuntSession:
    def __init__(self, base_url: str, stop: threading.Event, user_agent: str = "RetailQE/0.1", timeout: float = 5.0):
        self.http = HttpClient(base_url, user_agent=user_agent, timeout=timeout)
        self.stop = stop
        self.steps: list[Step] = []

    def _send(self, method, path, body=None, headers=None) -> tuple[Response, Step]:
        if self.stop.is_set():
            raise Stopped
        r = self.http.request(method, path, json_body=body, headers=headers)
        return r, Step(method, path, body, headers or {}, r.status, r.text, r.elapsed_ms)

    def request(self, method, path, body=None, headers=None) -> Response:
        for _ in range(3):  # a passing outage is not a verdict on the attack
            r, step = self._send(method, path, body, headers)
            self.steps.append(step)
            if r.status not in (502, 503, 504):
                break
        if r.status in (0, 502, 503, 504):
            raise ProbeError(f"no usable response from {method} {path}: {r.error or f'HTTP {r.status}'}")
        return r

    def get(self, path, headers=None) -> Response:
        return self.request("GET", path, None, headers)

    def post(self, path, body) -> Response:
        return self.request("POST", path, body)

    def patch(self, path, body, headers=None) -> Response:
        return self.request("PATCH", path, body, headers)

    def must(self, method, path, body=None, headers=None):
        """JSON from a step that has to work before the attack means anything."""
        r = self.request(method, path, body, headers)
        data = try_json(r)
        if r.status not in (200, 201) or data is None:
            raise ProbeError(f"{method} {path} returned HTTP {r.status} during set-up")
        return data

    def together(self, calls: list[tuple]) -> list[Response]:
        """Send every call at the same moment. Results keep the order of `calls`."""
        results: list = [None] * len(calls)
        gate = threading.Barrier(len(calls))

        def go(i):
            gate.wait()
            try:
                results[i] = self._send(*calls[i])
            except Stopped:
                pass

        threads = [threading.Thread(target=go, args=(i,), daemon=True) for i in range(len(calls))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        if any(r is None for r in results):
            raise Stopped
        for _, step in results:
            step.together = True
            self.steps.append(step)
        if any(r.status == 0 for r, _ in results):
            raise ProbeError("a simultaneous request got no response")
        return [r for r, _ in results]

    def reset(self) -> None:
        """Put a test store back to its starting state. Not part of the recorded steps."""
        r, _ = self._send("POST", "/api/test/reset", {})
        if r.status != 200:
            raise ProbeError(f"could not reset the store (HTTP {r.status})")
