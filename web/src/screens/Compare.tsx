import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Bug, Run } from "../api/types";
import { Link } from "../components/Link";
import { RagBadge, SeverityTag } from "../components/RagBadge";
import { compareBugs, when, word } from "../text";

function List({ title, bugs, empty }: { title: string; bugs: Bug[]; empty: string }) {
  return (
    <section>
      <h2>{title} <span className="num">{bugs.length}</span></h2>
      {bugs.length ? <ul className="plain">{bugs.map((b) => <li key={b.id}><SeverityTag severity={b.severity} /> {b.title}</li>)}</ul> : <p className="muted">{empty}</p>}
    </section>
  );
}

export function CompareView({ older, newer }: { older: Run; newer: Run }) {
  const d = compareBugs(older.result?.bugs ?? [], newer.result?.bugs ?? []);
  return (
    <main className="page">
      <h1>What changed between hunts</h1>
      <table>
        <thead><tr><th>Hunt</th><th>Depth</th><th>Rating</th></tr></thead>
        <tbody>{[older, newer].map((r, i) => <tr key={r.id}><td>{i ? "Later" : "Earlier"}, <Link href={`/hunt/${r.id}`}>{when(r.created)}</Link></td><td>{word(r.depth)}</td><td><RagBadge rating={r.result?.rating ?? null} /></td></tr>)}</tbody>
      </table>
      {older.depth !== newer.depth && <p className="notice">These hunts used different depths, so a missing bug may not be fixed.</p>}
      <div className="columns">
        <List title="New" bugs={d.appeared} empty="No new bugs." />
        <List title="No longer found" bugs={d.gone} empty="Nothing has gone away." />
        <List title="Still open" bugs={d.open} empty="Nothing in common." />
      </div>
    </main>
  );
}

export function Compare({ a, b }: { a: string; b: string }) {
  const [runs, setRuns] = useState<[Run, Run] | null>(null);
  const [error, setError] = useState("");
  useEffect(() => { Promise.all([api.run(a), api.run(b)]).then(setRuns).catch((e: Error) => setError(e.message)); }, [a, b]);
  if (error) return <main className="page"><h1>These hunts could not be compared</h1><p>{error}</p><Link href="/history">See past hunts</Link></main>;
  return runs ? <CompareView older={runs[0]} newer={runs[1]} /> : <main className="page"><p role="status">Loading</p></main>;
}
