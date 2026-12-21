import { useState } from "react";
import type { Mode, Named, Score } from "../api/types";
import { plural } from "../text";

function Column({ title, items, empty }: { title: string; items: Named[]; empty: string }) {
  return (
    <section>
      <h3>{title} <span>{items.length}</span></h3>
      {items.length ? <ul>{items.map((d, i) => <li key={d.id + i}>{d.title}</li>)}</ul> : <p className="muted">{empty}</p>}
    </section>
  );
}

export function Reveal({ score, mode, reported }: { score: Score; mode: Mode; reported: number }) {
  const [open, setOpen] = useState(mode !== "mystery");
  if (!open) {
    return (
      <section className="reveal closed">
        <div><h2>How well did the agent do?</h2>
          <p>The store was hiding {plural(score.planted.length, "bug")}. The agent wasn't told which.</p></div>
        <button className="primary" onClick={() => setOpen(true)}>Reveal hidden bugs</button>
      </section>
    );
  }
  return (
    <section className="reveal">
      <h2>{mode === "clean" ? "Nothing was hidden in this store" : `Found ${score.found.length} of ${score.planted.length} hidden bugs`}</h2>
      <div className="columns">
        <Column title="Found" items={score.found} empty="None" />
        <Column title="Missed" items={score.missed} empty="None. Every hidden bug was found." />
        <Column title="False alarms" items={score.false_alarms} empty="None. Every report was a real bug." />
      </div>
      {reported > score.found.length && score.false_alarms.length === 0 && (
        <p className="muted">The report lists {plural(reported, "bug")} because some hidden bugs also break something else.</p>
      )}
      {score.planted.length > 0 && (
        <div className="replay">
          <h3>Replay it yourself</h3>
          <p>The hunted store has closed. Start the same one in a terminal, then open a bug below, copy its replay script and paste it into another terminal.</p>
          <pre>retail-qe store --defects {score.planted.map((d) => d.id).join(",")}</pre>
        </div>
      )}
    </section>
  );
}
