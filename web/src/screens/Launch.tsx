import { useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type { Depth, Mode, Options, Pace } from "../api/types";
import { StoreMap } from "../components/StoreMap";
import { SeverityTag } from "../components/RagBadge";
import { go } from "../state/route";
import { AREAS } from "../text";

const IDLE = Object.fromEntries(AREAS.map((a) => [a.id, "idle" as const]));
const DEPTHS: { id: Depth; title: string; text: string }[] = [
  { id: "quick", title: "Quick", text: "Every attack once, with one retry" },
  { id: "deep", title: "Deep", text: "More variations, follow-ups and three retries" },
  { id: "relentless", title: "Relentless", text: "Widest random search, most simultaneous buyers" },
];
const MODES: { id: Mode; title: string; text: string }[] = [
  { id: "mystery", title: "Mystery", text: "Hides 5 to 8 bugs, then scores the agent" },
  { id: "clean", title: "Clean", text: "Nothing hidden. It should come back Green" },
  { id: "choose", title: "Choose", text: "Pick the bugs to hide yourself" },
];
const PACES: { id: Pace; title: string; text: string }[] = [
  { id: "watch", title: "Easy to follow", text: "Pauses briefly between attacks" },
  { id: "fast", title: "Full speed", text: "No pauses" },
];

function Choice<T extends string>({ legend, name, value, options, onChange }: {
  legend: string; name: string; value: T; options: { id: T; title: string; text: string }[]; onChange: (v: T) => void;
}) {
  return (
    <fieldset className="choice">
      <legend>{legend}</legend>
      <div className="segments">
        {options.map((o) => (
          <label key={o.id}>
            <input type="radio" name={name} value={o.id} checked={value === o.id} onChange={() => onChange(o.id)} />
            <span>{o.title}</span>
          </label>
        ))}
      </div>
      <p>{options.find((o) => o.id === value)?.text}</p>
    </fieldset>
  );
}

export function Launch() {
  const [depth, setDepth] = useState<Depth>("deep");
  const [mode, setMode] = useState<Mode>("mystery");
  const [pace, setPace] = useState<Pace>("watch");
  const [picked, setPicked] = useState<string[]>([]);
  const [options, setOptions] = useState<Options | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  useEffect(() => { api.options().then(setOptions).catch(setError); }, []);

  const launch = async () => {
    setStarting(true);
    setError(null);
    try {
      const { id } = await api.start({ depth, mode, pace, ...(mode === "choose" && { defects: picked }) });
      go(`/hunt/${id}`);
    } catch (e) {
      setError(e as ApiError);
      setStarting(false);
    }
  };
  const toggle = (id: string) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  return (
    <main className="launch">
      <div className="intro">
        <h1>The shop is closed. Send in the agent.</h1>
        <p>It tries to cheat the prices, oversell the stock, charge twice and talk the assistant out of its secrets. You get a rated report with proof.</p>
      </div>
      <StoreMap states={IDLE} here={null} />
      <div className="console">
        <Choice legend="Depth" name="depth" value={depth} options={DEPTHS} onChange={setDepth} />
        <Choice legend="Hidden bugs" name="mode" value={mode} options={MODES} onChange={setMode} />
        <Choice legend="Pace" name="pace" value={pace} options={PACES} onChange={setPace} />
        <button className="primary launchbtn" disabled={starting || (mode === "choose" && !picked.length)} onClick={launch}>
          {starting ? "Launching" : "Launch"}
        </button>
      </div>
      {error && (
        <p className="notice" role="alert">
          {error.status === 409 ? "A hunt is already running." : error.message}{" "}
          {error.runId && <button className="quiet" onClick={() => go(`/hunt/${error.runId}`)}>Watch the running hunt</button>}
        </p>
      )}
      {mode === "choose" && (
        <fieldset className="picker">
          <legend>Bugs to hide in the store</legend>
          {options?.defects.map((d) => (
            <label key={d.id}>
              <input type="checkbox" checked={picked.includes(d.id)} onChange={() => toggle(d.id)} />
              <span>{d.title}</span><SeverityTag severity={d.severity} />
            </label>
          ))}
        </fieldset>
      )}
    </main>
  );
}
