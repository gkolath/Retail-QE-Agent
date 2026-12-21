"""Small stdlib HTTP client. It never raises on HTTP errors, so checks can assert on status."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from urllib.parse import urlparse

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


@dataclass
class Response:
    status: int
    text: str = ""
    headers: dict = field(default_factory=dict)
    elapsed_ms: float = 0.0
    error: str | None = None

    def json(self):
        return json.loads(self.text)


def try_json(resp: Response):
    """Parsed JSON body, or None when the body is not JSON."""
    try:
        return resp.json()
    except ValueError:
        return None


class HttpClient:
    def __init__(self, base_url: str, user_agent: str = "RetailQE/0.1", timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.user_agent = user_agent
        self.timeout = timeout
        host = urlparse(self.base_url).hostname or ""
        # Loopback targets must not go through an outbound proxy.
        if host in LOOPBACK:
            self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        else:
            self._opener = urllib.request.build_opener()

    def request(self, method: str, path: str, *, json_body=None, headers: dict | None = None,
                user_agent: str | None = None) -> Response:
        url = path if path.startswith("http") else f"{self.base_url}{path}"
        hdrs = {"User-Agent": user_agent or self.user_agent, "Accept": "application/json, text/html"}
        data = None
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        hdrs.update(headers or {})
        req = urllib.request.Request(url, data=data, method=method.upper(), headers=hdrs)
        start = time.perf_counter()
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                return Response(resp.status, body, dict(resp.headers.items()), _ms(start))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            return Response(exc.code, body, dict(exc.headers.items()), _ms(start))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return Response(0, "", {}, _ms(start), error=str(exc))

    def get(self, path: str, **kw) -> Response:
        return self.request("GET", path, **kw)

    def post(self, path: str, body=None, **kw) -> Response:
        return self.request("POST", path, json_body=body if body is not None else {}, **kw)


def _ms(start: float) -> float:
    return (time.perf_counter() - start) * 1000.0
