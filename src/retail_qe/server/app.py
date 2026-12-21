"""HTTP API, live event stream and static files for Mission Control."""

from __future__ import annotations

import json
import mimetypes
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from ..hunt.models import AREAS
from ..hunt.score import SEVERITIES, TITLES
from .export import render_html
from .runs import Busy, RunManager

HOST = "127.0.0.1"
MAX_BODY = 64 * 1024
WEB = Path(__file__).resolve().parents[3] / "web" / "dist"
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
OPTIONS = {
    "depths": [
        {"id": "quick", "title": "Quick", "text": "Every attack once, with one retry"},
        {"id": "deep", "title": "Deep", "text": "More variations, follow-ups and three retries"},
        {"id": "relentless", "title": "Relentless", "text": "Widest random search, most simultaneous buyers"},
    ],
    "areas": [{"id": k, "title": v} for k, v in AREAS.items()],
    "defects": sorted(({"id": d, "title": t, "severity": SEVERITIES[d]} for d, t in TITLES.items()),
                      key=lambda d: (["CRITICAL", "HIGH", "MEDIUM"].index(d["severity"]), d["title"])),
}


class Handler(BaseHTTPRequestHandler):
    server: "Server"

    def log_message(self, *args):
        pass

    def _send(self, status: int, body, ctype="application/json", **headers):
        data = body if isinstance(body, bytes) else (json.dumps(body, default=str) if ctype == "application/json" else body).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype if ctype.startswith(("image", "font")) else f"{ctype}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Cache-Control", "no-store")
        for k, v in headers.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(data)

    def _trusted(self) -> bool:
        """Only this server's own pages may talk to it. Other websites and rebound hostnames may not."""
        hosts = {f"{h}:{self.server.server_address[1]}" for h in (HOST, "localhost")}
        origin = self.headers.get("Origin")
        if self.headers.get("Host") in hosts and (origin is None or origin in {f"http://{h}" for h in hosts}):
            return True
        self._send(403, {"error": "This server only answers its own page."})
        return False

    def do_GET(self):
        if not self._trusted():
            return
        path, runs = unquote(self.path.split("?")[0]), self.server.runs
        if path == "/api/options":
            return self._send(200, OPTIONS)
        if path == "/api/runs":
            return self._send(200, runs.list())
        if path.startswith("/api/runs/"):
            run_id, _, view = path.removeprefix("/api/runs/").partition("/")
            run = runs.get(run_id)
            if run and view == "events":
                return self._stream(run_id)
            if run and view == "":
                return self._send(200, {k: v for k, v in run.items() if k != "events"})
            if run and view in ("export.json", "export.html") and run["status"] != "running":
                name = {"Content_Disposition": f'attachment; filename="retail-qe-{run_id}{view[6:]}"'}
                return self._send(200, run, **name) if view.endswith("json") else \
                    self._send(200, render_html(run), "text/html", **name)
        if path.startswith("/api/"):
            return self._send(404, {"error": "not found"})
        return self._static(path)

    def do_POST(self):
        if not self._trusted():
            return
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self._send(415, {"error": "send JSON"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 <= length <= MAX_BODY:
                return self._send(413, {"error": "request too large"})
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("send a JSON object")
            if self.path == "/api/runs":
                run = self.server.runs.start(body.get("depth", "deep"), body.get("mode", "mystery"),
                                             body.get("defects"), body.get("pace", "watch"))
                return self._send(201, {"id": run.id})
        except Busy as exc:
            return self._send(409, {"error": str(exc), "id": exc.run_id})
        except (ValueError, TypeError) as exc:
            return self._send(400, {"error": str(exc)})
        except OSError as exc:
            return self._send(500, {"error": f"The run could not be saved: {exc}"})
        if self.path.startswith("/api/runs/") and self.path.endswith("/stop"):
            ok = self.server.runs.stop(self.path.split("/")[3])
            return self._send(202 if ok else 404, {"stopping": ok})
        return self._send(404, {"error": "not found"})

    def _stream(self, run_id: str):
        try:
            after = max(0, int(self.headers.get("Last-Event-ID") or 0))
        except ValueError:
            after = 0
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            for ev in self.server.runs.follow(run_id, after):
                text = ": waiting\n\n" if ev is None else \
                    f"id: {ev['id']}\nevent: {ev['type']}\ndata: {json.dumps(ev['data'], default=str)}\n\n"
                self.wfile.write(text.encode())
                self.wfile.flush()
        except OSError:
            pass  # the page was closed

    def _static(self, path: str):
        root = self.server.web.resolve()
        file = (root / path.lstrip("/")).resolve()
        if not file.is_relative_to(root) or not file.is_file():
            file = root / "index.html"
        if not file.is_file():
            return self._send(503, "The dashboard has not been built yet. In the web folder, run: npm ci && npm run build",
                              "text/plain")
        return self._send(200, file.read_bytes(), mimetypes.guess_type(file.name)[0] or "application/octet-stream")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def __init__(self, port: int, runs_dir: Path, web: Path):
        super().__init__((HOST, port), Handler)
        self.runs, self.web = RunManager(runs_dir), Path(web)


def make_server(port: int, runs_dir, web=WEB) -> Server:
    return Server(port, Path(runs_dir), Path(web))


def serve(port: int, runs_dir, open_browser: bool = True) -> int:
    server = make_server(port, runs_dir)
    url = f"http://{HOST}:{server.server_address[1]}"
    print(f"Mission Control is running at {url}\nPress Ctrl+C to stop it.", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.")
    finally:
        server.runs.shutdown()
        server.server_close()
    return 0
