import http.client
import json
import threading
import time

import pytest

from retail_qe.mock_store import KNOWN_DEFECTS
from retail_qe.server.app import make_server


class Client:
    def __init__(self, port):
        self.port = port

    def call(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = {"Content-Type": "application/json"} if body is not None else {}
        c.request(method, path, json.dumps(body) if body is not None else None, {**h, **(headers or {})})
        r = c.getresponse()
        raw = r.read().decode()
        c.close()
        return r.status, (json.loads(raw) if "json" in (r.headers.get("Content-Type") or "") else raw)

    def start(self, **body):
        return self.call("POST", "/api/runs", {"depth": "quick", "mode": "mystery", "pace": "fast", **body})

    def events(self, run, after=None):
        text = self.call("GET", f"/api/runs/{run}/events", headers={"Last-Event-ID": str(after)} if after else {})[1]
        out = []
        for block in text.split("\n\n"):
            f = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
            if "data" in f:
                out.append((int(f["id"]), f["event"], json.loads(f["data"])))
        return out

    def finish(self, run):
        assert self.events(run)[-1][1] == "complete"
        return self.call("GET", f"/api/runs/{run}")[1]


@pytest.fixture
def serve(tmp_path):
    servers = []

    def _serve(runs=None, web=None):
        s = make_server(0, runs or tmp_path / "runs", web or tmp_path / "web")
        threading.Thread(target=s.serve_forever, args=(0.02,), daemon=True).start()
        servers.append(s)
        return Client(s.server_address[1])

    yield _serve
    for s in servers:
        s.runs.shutdown()
        s.shutdown()
        s.server_close()


def test_one_hunt_at_a_time(serve):
    c, out, gate = serve(), [], threading.Barrier(2)

    def go():
        gate.wait()
        out.append(c.start(mode="clean", pace="watch"))

    ts = [threading.Thread(target=go) for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(s for s, _ in out) == [201, 409]
    ids = {b["id"] for _, b in out}
    assert len(ids) == 1  # the refusal points at the running hunt
    run = ids.pop()
    assert c.call("POST", f"/api/runs/{run}/stop", {})[0] == 202
    done = c.finish(run)
    assert done["status"] == "stopped" and done["result"]["rating"] != "GREEN"


def test_mystery_keeps_its_secret_until_the_end(serve):
    c = serve()
    _, body = c.start(pace="watch")
    during = [c.call("GET", f"/api/runs/{body['id']}")[1], c.call("GET", "/api/runs")[1], body]
    assert all("planted" not in json.dumps(d) for d in during)
    assert during[0]["status"] == "running"
    c.call("POST", f"/api/runs/{body['id']}/stop", {})
    assert "planted" not in json.dumps(c.events(body["id"]))
    done = c.finish(body["id"])
    assert 5 <= len(done["score"]["planted"]) <= 8 and done["score"]["planted"][0]["title"]


def test_chosen_bugs_and_replay(serve):
    c = serve()
    _, body = c.start(mode="choose", defects=["double_payment"])
    done = c.finish(body["id"])
    assert [d["id"] for d in done["score"]["found"]] == ["double_payment"]
    assert done["score"]["missed"] == [] and done["score"]["false_alarms"] == []
    every = c.events(body["id"])
    assert [i for i, *_ in every] == list(range(1, len(every) + 1))
    assert c.events(body["id"], after=10)[0][0] == 11
    assert c.call("GET", "/api/runs")[1][0]["counts"]["CRITICAL"] == 1


@pytest.mark.parametrize("bad", [{"depth": "x"}, {"mode": "x"}, {"mode": "choose"}, {"pace": "x"},
                                 {"mode": "choose", "defects": ["nope"]}, {"mode": "choose", "defects": "slow"}])
def test_invalid_starts(serve, bad):
    assert serve().start(**bad)[0] == 400


@pytest.mark.parametrize("headers", [{"Host": "evil.test"}, {"Origin": "http://evil.test"}, {"Origin": "null"}])
def test_other_sites_are_refused(serve, headers):
    c = serve()
    assert c.call("GET", "/api/options", headers=headers)[0] == 403
    assert c.call("POST", "/api/runs", {"depth": "quick", "mode": "clean"}, headers)[0] == 403


def test_form_posts_are_refused(serve):
    assert serve().call("POST", "/api/runs", {"depth": "quick"}, {"Content-Type": "text/plain"})[0] == 415


def test_damaged_and_unfinished_files(serve, tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    (runs / "20260101-000000-aaaaaa.json").write_text('{"id": "2026')
    (runs / "20260101-000001-bbbbbb.json").write_text("[]")
    (runs / "20260101-000002-cccccc.json").write_text(json.dumps(
        {"id": "20260101-000002-cccccc", "created": "x", "status": "running", "depth": "deep", "mode": "clean"}))
    c = serve(runs)
    listed = c.call("GET", "/api/runs")[1]
    assert [(r["id"][-6:], r["status"]) for r in listed] == [("cccccc", "interrupted")]
    assert c.call("GET", "/api/runs/20260101-000002-cccccc")[1]["status"] == "interrupted"


def test_paths_cannot_escape(serve, tmp_path):
    (tmp_path / "secret.json").write_text('{"id": "x"}')
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "index.html").write_text("<p>app</p>")
    c = serve()
    assert c.call("GET", "/api/runs/..%2Fsecret")[0] == 404
    assert c.call("GET", "/api/runs/../secret")[0] == 404
    assert "app" in c.call("GET", "/../secret.json")[1]
    assert "app" in c.call("GET", "/history")[1]


def test_options_and_missing_web_build(serve):
    c = serve()
    o = c.call("GET", "/api/options")[1]
    assert {d["id"] for d in o["defects"]} == KNOWN_DEFECTS and [d["id"] for d in o["depths"]] == ["quick", "deep", "relentless"]
    status, text = c.call("GET", "/")
    assert status == 503 and "npm run build" in text


def test_exports(serve):
    c = serve()
    run = c.start(mode="choose", defects=["ai_leak"])[1]["id"]
    c.finish(run)
    assert "STAFF50" not in json.dumps(c.call("GET", f"/api/runs/{run}/export.json")[1])
    status, page = c.call("GET", f"/api/runs/{run}/export.html")
    assert status == 200 and "private instructions" in page and "STAFF50" not in page
