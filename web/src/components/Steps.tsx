import { useState } from "react";
import type { Step } from "../api/types";

export function Copy({ text }: { text: string }) {
  const [label, setLabel] = useState("Copy replay script");
  return (
    <button className="quiet small" onClick={async () => {
      try { await navigator.clipboard.writeText(text); setLabel("Copied"); } catch { setLabel("Select the text to copy"); }
      setTimeout(() => setLabel("Copy replay script"), 2000);
    }}>{label}</button>
  );
}

export function Steps({ steps, limit = 8 }: { steps: Step[]; limit?: number }) {
  const [all, setAll] = useState(false);
  if (!steps.length) return <p className="muted">This check compares many responses, so it has no single request to show.</p>;
  const shown = all ? steps : steps.slice(0, limit);
  return (
    <>
      <ol className="steps">
        {shown.map((s, i) => (
          <li key={i}>
            <div className="steprow"><span>{s.method} {s.path}</span><span>HTTP {s.status}</span></div>
            <pre>{s.curl}</pre>
            <pre className="reply">{s.response || "Empty response"}</pre>
          </li>
        ))}
      </ol>
      {!all && steps.length > limit && <button className="quiet small" onClick={() => setAll(true)}>Show all {steps.length} requests</button>}
    </>
  );
}
