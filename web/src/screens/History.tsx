import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { RunSummary } from "../api/types";
import { Link } from "../components/Link";
import { RagBadge } from "../components/RagBadge";
import { go } from "../state/route";
import { countText, statusWord, when, word } from "../text";

export function History() {
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [error, setError] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  useEffect(() => { api.runs().then(setRuns).catch((e: Error) => setError(e.message)); }, []);
  if (error) return <main className="page"><h1>Past hunts</h1><p role="alert">{error}</p></main>;
  if (!runs) return <main className="page"><h1>Past hunts</h1><p className="muted" role="status">Loading</p></main>;
  if (!runs.length) return <main className="page"><h1>Past hunts</h1><p>Finished hunts are kept here so you can compare them.</p><Link className="primary" href="/">Start your first hunt</Link></main>;
  const toggle = (id: string) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id].slice(-2)));
  const [older, newer] = [...picked].sort();
  return (
    <main className="page">
      <div className="titlerow">
        <h1>Past hunts</h1>
        <button className="primary" disabled={picked.length !== 2} onClick={() => go(`/compare?a=${older}&b=${newer}`)}>
          {picked.length === 2 ? "Compare these two" : "Pick two to compare"}
        </button>
      </div>
      <div className="scroll">
        <table>
          <thead><tr><th>Compare</th><th>Hunt</th><th>Rating</th><th>Bugs</th><th>Hidden bugs found</th><th>Status</th></tr></thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.id}>
                <td><input type="checkbox" aria-label={`Compare the hunt from ${when(r.created)}`} disabled={!r.rating} checked={picked.includes(r.id)} onChange={() => toggle(r.id)} /></td>
                <td><Link href={`/hunt/${r.id}`}>{when(r.created)}</Link><span className="sub">{word(r.depth)}, {r.mode}</span></td>
                <td><RagBadge rating={r.rating} /></td>
                <td>{r.rating ? countText(r.counts) : ""}</td>
                <td>{r.score?.planted ? `${r.score.found} of ${r.score.planted}` : ""}</td>
                <td>{statusWord[r.status]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </main>
  );
}
