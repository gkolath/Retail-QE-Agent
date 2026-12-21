import type { Run } from "../api/types";
import { BugDetail } from "../components/BugDetail";
import { Link } from "../components/Link";
import { RagBadge, SeverityTag } from "../components/RagBadge";
import { Reveal } from "../components/Reveal";
import { StoreMap } from "../components/StoreMap";
import { AREAS, areaTitle, plural, statusWord, verdict, when, word } from "../text";

const RESULT = { held: "Resisted", broken: "Bug found", incomplete: "Not completed", "not run": "Not run" };

export function Verdict({ run }: { run: Run }) {
  const r = run.result;
  if (!r) {
    return (
      <main className="page">
        <h1>This hunt did not finish</h1>
        <p>{run.error ?? "The server stopped before the report was written, so there are no results to show."}</p>
        <Link className="primary" href="/">Start a new hunt</Link>
      </main>
    );
  }
  const counts = Object.fromEntries(AREAS.map((a) => [a.id, r.bugs.filter((b) => b.area === a.id).length]));
  return (
    <main className="page verdict">
      <header className="hero">
        <div>
          <RagBadge rating={r.rating} large />
          <h1>{verdict(r)}</h1>
          <p className="muted">Demo store, {when(run.created)}. {word(run.depth)} hunt with {plural(r.probes, "probe")} in {run.seconds} seconds. {statusWord[run.status]}.</p>
          <p className="actions">
            <a className="primary" href={`/api/runs/${run.id}/export.html`} download>Download report</a>
            <a className="quiet" href={`/api/runs/${run.id}/export.json`} download>Download JSON</a>
            <Link className="quiet" href="/">New hunt</Link>
          </p>
        </div>
        <StoreMap states={r.areas} bugs={counts} here={null} />
      </header>

      <section>
        <h2>Rating by area</h2>
        <table>
          <thead><tr><th>Area</th><th>Rating</th><th>Bugs</th></tr></thead>
          <tbody>{AREAS.map((a) => <tr key={a.id}><td>{a.title}</td><td><RagBadge rating={r.areas[a.id]} /></td><td className="num">{counts[a.id]}</td></tr>)}</tbody>
        </table>
      </section>

      {r.bugs.length > 0 && (
        <section>
          <h2>Fix first</h2>
          <ol className="fixfirst">{r.bugs.slice(0, 3).map((b) => <li key={b.id}><strong>{b.title}</strong><span>{b.impact}</span><span className="fix">{b.fix}</span></li>)}</ol>
        </section>
      )}

      {run.score && <Reveal score={run.score} mode={run.mode} reported={r.bugs.length} />}

      <section>
        <h2>{r.bugs.length ? "Every bug, with proof" : "No bugs found"}</h2>
        {r.bugs.map((b) => (
          <details key={b.id} className="bug">
            <summary><SeverityTag severity={b.severity} /><strong>{b.title}</strong><span className="muted">{areaTitle(b.area)}</span></summary>
            <BugDetail bug={b} />
          </details>
        ))}
      </section>

      <section>
        <h2>What was tested</h2>
        <table>
          <thead><tr><th>Looked for</th><th>Area</th><th>Tries</th><th>Result</th></tr></thead>
          <tbody>{r.coverage.map((c) => <tr key={c.attack}><td>{c.title}</td><td>{areaTitle(c.area)}</td><td className="num">{c.tries}</td><td>{RESULT[c.result]}</td></tr>)}</tbody>
        </table>
        <h3>Not tested</h3>
        <ul>{r.not_tested.map((x) => <li key={x}>{x}</li>)}</ul>
      </section>

      {r.release && (
        <section>
          <h2>Release risk</h2>
          <p><strong>Sample data.</strong> {word(r.release.decision.replace(/_/g, " "))}, using made-up revenue figures from the demo settings. This doesn't affect the ratings above.</p>
        </section>
      )}
    </main>
  );
}
