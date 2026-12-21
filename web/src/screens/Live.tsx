import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Bug, Probe } from "../api/types";
import { BugDetail } from "../components/BugDetail";
import { Panel } from "../components/Panel";
import { SeverityTag } from "../components/RagBadge";
import { Steps } from "../components/Steps";
import { StoreMap } from "../components/StoreMap";
import { areaStates, useHunt } from "../state/hunt";
import { areaTitle, plural } from "../text";

function Clock({ since }: { since: string }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);
  const s = Math.max(0, Math.floor((now - Date.parse(since)) / 1000));
  return <span className="num">{Math.floor(s / 60)}:{String(s % 60).padStart(2, "0")}</span>;
}

export function Live({ id, created, onDone }: { id: string; created: string; onDone: () => void }) {
  const hunt = useHunt(id);
  const [probe, setProbe] = useState<Probe | null>(null);
  const [bug, setBug] = useState<Bug | null>(null);
  const [stopping, setStopping] = useState(false);
  const [stopError, setStopError] = useState("");
  const { ended } = hunt;
  useEffect(() => {
    if (!ended || probe || bug) return; // don't pull the page away from someone reading a detail
    const t = setTimeout(onDone, 900);
    return () => clearTimeout(t);
  }, [ended, probe, bug, onDone]);

  const counts: Record<string, number> = {};
  for (const b of hunt.bugs) counts[b.area] = (counts[b.area] ?? 0) + 1;
  const stop = async () => {
    setStopping(true);
    setStopError("");
    try { await api.stop(id); } catch (e) { setStopError((e as Error).message); setStopping(false); }
  };

  return (
    <main className="live">
      <h1 className="sr">Live hunt</h1>
      <section className="stage" aria-label="Store map"><StoreMap states={areaStates(hunt)} bugs={counts} here={hunt.area} /></section>
      <section className={`agentnow ${hunt.tone}`} aria-label="What the agent is doing">
        <p className="phase">{hunt.phase}</p>
        <h2>{hunt.title}</h2>
        <p className="reason">{hunt.reason}</p>
        <p className="activity">{hunt.activity}</p>
      </section>
      <section className="found" aria-label="Bugs found">
        <h2>Bugs found <span className="num">{hunt.bugs.length}</span></h2>
        <p className="sr" role="status">{hunt.bugs.length ? `${plural(hunt.bugs.length, "bug")} found. Latest: ${hunt.bugs[hunt.bugs.length - 1].title}` : ""}</p>
        {hunt.bugs.length === 0 && <p className="muted">None yet. Confirmed bugs appear here as they're found.</p>}
        <ul>
          {[...hunt.bugs].reverse().map((b) => (
            <li key={b.id}><button onClick={() => setBug(b)}><SeverityTag severity={b.severity} /><strong>{b.title}</strong><span>{b.summary}</span></button></li>
          ))}
        </ul>
      </section>
      <section className="tape" aria-label="Every probe">
        <div className="tapehead">
          <span><strong className="num">{hunt.probes.length}</strong> probes in <Clock since={created} /></span>
          <span role="status" className="link">{hunt.link === "reconnecting" ? "Reconnecting" : hunt.link === "lost" ? "Connection lost. Refresh the page to continue." : ""}{stopError}</span>
          <button className="quiet" onClick={stop} disabled={stopping || !!ended}>{stopping ? "Stopping" : "Stop hunt"}</button>
        </div>
        <div className="ticks">
          {hunt.probes.map((p) => (
            <button key={p.n} className={p.verdict} onClick={() => setProbe(p)}
              title={p.title} aria-label={`Probe ${p.n}: ${p.title}, ${p.verdict === "held" ? "resisted" : "broke"}`} />
          ))}
        </div>
      </section>
      {probe && (
        <Panel title={probe.title} onClose={() => setProbe(null)}>
          <p>{areaTitle(probe.area)}. {probe.verdict === "held" ? "The store resisted this probe." : "This probe broke something."}</p>
          <Steps steps={probe.steps} />
        </Panel>
      )}
      {bug && <Panel title={bug.title} onClose={() => setBug(null)}><BugDetail bug={bug} /></Panel>}
    </main>
  );
}
