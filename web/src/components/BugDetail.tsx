import type { Bug } from "../api/types";
import { areaTitle } from "../text";
import { SeverityTag } from "./RagBadge";
import { Copy, Steps } from "./Steps";

const label = (k: string) => { const s = k.replace(/_/g, " "); return s.charAt(0).toUpperCase() + s.slice(1); };

export function BugDetail({ bug }: { bug: Bug }) {
  const facts = Object.entries(bug.measured).filter(([, v]) => typeof v !== "object");
  const evidence = bug.measured.evidence;
  const also = Array.isArray(bug.measured.also) ? bug.measured.also : [];
  return (
    <div className="bugdetail">
      <p className="lead"><SeverityTag severity={bug.severity} /> {bug.summary}</p>
      <dl>
        <div><dt>Impact</dt><dd>{bug.impact}</dd></div>
        <div><dt>Suggested fix</dt><dd>{bug.fix}</dd></div>
        <div><dt>Area</dt><dd>{areaTitle(bug.area)}</dd></div>
        <div><dt>Certainty</dt><dd>{bug.status === "confirmed" ? "Confirmed" : "Intermittent"}. Happened {bug.reproduced} of {bug.attempts} times.</dd></div>
        {facts.map(([k, v]) => <div key={k}><dt>{label(k)}</dt><dd>{String(v)}</dd></div>)}
      </dl>
      {also.length > 0 && <><h3>Also seen</h3><ul>{also.map((a, i) => <li key={i}>{String(a)}</li>)}</ul></>}
      {bug.steps.length > 0 && <><h3>Steps to reproduce</h3>{bug.script && <div><Copy text={bug.script} /></div>}<Steps steps={bug.steps} /></>}
      {evidence != null && <><h3>Evidence</h3><pre>{JSON.stringify(evidence, null, 2)}</pre></>}
    </div>
  );
}
