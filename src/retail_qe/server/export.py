"""A single-file HTML report. No scripts and nothing loaded from elsewhere, so it can be emailed or printed."""

from __future__ import annotations

import json
from html import escape

from ..hunt.models import AREAS, mask

CSS = """
:root{color-scheme:light}*{box-sizing:border-box}
body{font:16px/1.55 ui-sans-serif,system-ui,sans-serif;color:#14171c;background:#fff;margin:0 auto;max-width:900px;padding:48px 28px}
h1{font-size:34px;line-height:1.15;margin:0 0 8px;letter-spacing:-.02em}h2{font-size:22px;margin:44px 0 12px}h3{font-size:18px;margin:0 0 6px}
p{margin:0 0 10px}.muted{color:#5b6472}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:9px 8px;border-bottom:1px solid #dfe3e8}
.rag{display:inline-block;min-width:64px;text-align:center;font-weight:650;font-size:14px;padding:2px 10px;border-radius:4px}
.red{background:#b3261e;color:#fff}.amber{background:#ffc247;color:#2b1d00}.green{background:#146c43;color:#fff}
article{border:1px solid #dfe3e8;border-radius:8px;padding:20px;margin:0 0 16px}
pre{background:#f4f6f8;padding:12px;border-radius:6px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}
@media print{body{padding:0}article,tr{break-inside:avoid}.detail{break-before:page}}
"""
STATUS = {"finished": "Finished", "stopped": "Stopped early", "interrupted": "Interrupted", "failed": "Failed",
          "running": "Running"}


def e(value) -> str:
    return escape(str(mask(value)))


def rag(rating: str) -> str:
    return f'<span class="rag {rating.lower()}">{rating.title()}</span>'


def verdict(result: dict) -> str:
    n = {s: sum(b["severity"] == s for b in result["bugs"]) for s in ("CRITICAL", "HIGH")}
    if result["rating"] == "RED":
        return f"Not ready to release: {n['CRITICAL']} critical and {n['HIGH']} high-severity bugs."
    if result["stopped"]:
        return "No serious bugs so far, but the hunt was stopped early."
    if result["rating"] == "AMBER":
        return "No serious bugs, but some points need attention."
    return "Every attack in this hunt was resisted."


def _bug(b: dict) -> str:
    steps = "".join(f"<li><pre>{e(s['curl'])}</pre><p class=muted>HTTP {e(s['status'])}</p><pre>{e(s['response'])}</pre></li>"
                    for s in b["steps"][:12])
    more = len(b["steps"]) - 12
    evidence = b["measured"]
    parts = [
        f"<article><h3>{e(b['title'])}</h3>",
        f"<p class=muted>{e(b['severity'].title())} &middot; {e(AREAS[b['area']])} &middot; {e(b['status'].title())}, "
        f"reproduced {e(b['reproduced'])} of {e(b['attempts'])} times</p>",
        f"<p>{e(b['summary'])}</p><p><strong>Impact:</strong> {e(b['impact'])}</p><p><strong>Fix:</strong> {e(b['fix'])}</p>",
        f"<p><strong>Steps to reproduce</strong></p><ol>{steps}</ol>" if steps else "",
        f"<p><strong>Replay script</strong></p><pre>{escape(b['script'])}</pre>" if b.get("script") else "",
        f"<p class=muted>{more} more similar requests are in the JSON export.</p>" if more > 0 else "",
        f"<p><strong>Evidence</strong></p><pre>{e(json.dumps(mask(evidence), indent=2, default=str))}</pre>" if evidence else "",
        "</article>"]
    return "".join(parts)


def render_html(run: dict) -> str:
    head = (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'>"
            f"<title>Retail QE report {e(run['id'])}</title><style>{CSS}</style><body>")
    info = (f"<p class=muted>Demo store &middot; {e(run['created'])} &middot; {e(run['depth'].title())} hunt &middot; "
            f"{e(STATUS.get(run['status'], run['status']))}</p>")
    r = run.get("result")
    if not r:
        return f"{head}<h1>This hunt did not finish</h1>{info}<p>There are no results to report.</p></body></html>"
    areas = "".join(f"<tr><td>{e(name)}</td><td>{rag(r['areas'][a])}</td><td>{sum(b['area'] == a for b in r['bugs'])}</td></tr>"
                    for a, name in AREAS.items())
    top = "".join(f"<li><strong>{e(b['title'])}.</strong> {e(b['impact'])} <em>{e(b['fix'])}</em></li>" for b in r["bugs"][:5])
    out = [head, f"<h1>{e(verdict(r))}</h1>", info, f"<p>Overall {rag(r['rating'])}</p>",
           f"<table><thead><tr><th>Area</th><th>Rating</th><th>Bugs</th></tr></thead><tbody>{areas}</tbody></table>",
           f"<h2>Fix first</h2><ol>{top}</ol>" if top else ""]
    s = run.get("score")
    if s and s["planted"]:
        def names(k):
            return "; ".join(e(d["title"]) for d in s[k]) or "None"
        out.append(f"<h2>Detection score</h2><p>{len(s['planted'])} bugs were hidden in the store.</p><table><tbody>"
                   + "".join(f"<tr><th>{label}</th><td>{len(s[k])}</td><td>{names(k)}</td></tr>" for label, k in
                             (("Found", "found"), ("Missed", "missed"), ("False alarms", "false_alarms")))
                   + "</tbody></table><p>To replay a bug, start the same store with this command, then paste that "
                     f"bug's replay script into another terminal.</p><pre>retail-qe store --defects {e(','.join(d['id'] for d in s['planted']))}</pre>")
    if r.get("release"):
        out.append(f"<h2>Release risk</h2><p><strong>Sample data.</strong> {e(r['release']['decision'].replace('_', ' ').capitalize())}, "
                   f"based on illustrative revenue figures. This does not affect the ratings above.</p>")
    out.append("<section class=detail><h2>Bugs in detail</h2>" + ("".join(map(_bug, r["bugs"])) or "<p>No bugs found.</p>") + "</section>")
    result_text = {"held": "Resisted", "broken": "Bug found", "incomplete": "Not completed", "not run": "Not run"}
    rows = "".join(f"<tr><td>{e(c['title'])}</td><td>{e(AREAS[c['area']])}</td><td>{e(c['tries'])}</td>"
                   f"<td>{e(result_text.get(c['result'], c['result']))}</td></tr>" for c in r["coverage"])
    out.append(f"<h2>What was tested</h2><table><thead><tr><th>Looked for</th><th>Area</th><th>Tries</th><th>Result</th></tr></thead>"
               f"<tbody>{rows}</tbody></table><h2>What was not tested</h2><ul>"
               + "".join(f"<li>{e(x)}</li>" for x in r["not_tested"])
               + f"</ul><p class=muted>{e(r['probes'])} probes. Seed {e(r['seed'])}.</p></body></html>")
    return "".join(out)
