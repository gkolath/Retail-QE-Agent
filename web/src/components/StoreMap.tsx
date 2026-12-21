import type { AreaState } from "../state/hunt";
import { AREAS, ragWord } from "../text";

/* The shop after closing time, drawn in isometric projection. Units are metres on the shop floor. */
const U = 54;
const iso = (x: number, y: number, z = 0): [number, number] => [(x - y) * 0.866 * U, ((x + y) * 0.5 - z) * U];
const pts = (...p: [number, number][]) => p.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");

type Box = [x: number, y: number, w: number, d: number, h: number];
interface Room { x: number; y: number; w: number; d: number; boxes: Box[] }

const ROOMS: Record<string, Room> = {
  pricing: { x: 0, y: 0, w: 5, d: 3.6, boxes: [[0.4, 0.3, 4.2, 0.4, 1], [0.4, 1.2, 4.2, 0.4, 1], [0.4, 2.1, 3, 0.4, 1]] },
  cart: { x: 5.3, y: 0, w: 4, d: 3.6, boxes: [[5.7, 0.4, 0.9, 0.9, 0.8], [6.9, 0.4, 0.9, 0.9, 1.2], [8.1, 0.4, 0.8, 0.9, 0.6], [5.7, 1.7, 0.9, 0.6, 0.5], [6.9, 1.7, 0.9, 0.6, 0.5]] },
  access: { x: 9.6, y: 0, w: 2.4, d: 3.6, boxes: [[9.9, 0.3, 0.6, 0.6, 1.5], [10.7, 0.3, 1, 0.6, 0.6], [9.9, 1.5, 0.6, 0.9, 0.9]] },
  assistant: { x: 0, y: 3.9, w: 3.4, d: 4.1, boxes: [[0.8, 4.5, 1.8, 0.5, 0.7], [0.8, 5, 0.5, 1, 0.7]] },
  performance: { x: 3.7, y: 3.9, w: 4.2, d: 4.1, boxes: [0, 1, 2, 3].flatMap((i) => [0, 1].map((j): Box => [4.2 + i * 0.9, 4.5 + j * 1.1, 0.28, 0.28, 0.75])) },
  checkout: { x: 8.2, y: 3.9, w: 3.8, d: 2.4, boxes: [[8.6, 4.2, 0.5, 1.3, 0.6], [9.7, 4.2, 0.5, 1.3, 0.6], [10.8, 4.2, 0.5, 1.3, 0.6]] },
  agents: { x: 8.2, y: 6.6, w: 3.8, d: 1.4, boxes: [[8.4, 6.8, 0.2, 0.2, 1.3], [11.6, 6.8, 0.2, 0.2, 1.3]] },
};
const centre = (id: string) => { const r = ROOMS[id]; return iso(r.x + r.w / 2, r.y + r.d / 2); };

function Block({ box: [x, y, w, d, h] }: { box: Box }) {
  return (
    <g className="block">
      <polygon className="left" points={pts(iso(x, y + d), iso(x + w, y + d), iso(x + w, y + d, h), iso(x, y + d, h))} />
      <polygon className="right" points={pts(iso(x + w, y), iso(x + w, y + d), iso(x + w, y + d, h), iso(x + w, y, h))} />
      <polygon className="top" points={pts(iso(x, y, h), iso(x + w, y, h), iso(x + w, y + d, h), iso(x, y + d, h))} />
    </g>
  );
}

const describe = (s: AreaState) => (s === "idle" ? "Not tested yet" : s === "probing" ? "Testing now" : ragWord[s]);

export function StoreMap({ states, bugs = {}, here }: {
  states: Record<string, AreaState>; bugs?: Record<string, number>; here: string | null;
}) {
  const [ax, ay] = here ? centre(here) : iso(12, 7.3);
  return (
    <figure className="map">
      <svg viewBox="-400 -100 1010 680" aria-hidden="true">
        <defs>
          <radialGradient id="torch"><stop offset="0" stopColor="#9db0ff" stopOpacity=".6" /><stop offset=".45" stopColor="#5c7cff" stopOpacity=".2" /><stop offset="1" stopColor="#5c7cff" stopOpacity="0" /></radialGradient>
          <linearGradient id="beam" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#dfe5ff" stopOpacity="0" /><stop offset="1" stopColor="#dfe5ff" stopOpacity=".95" /></linearGradient>
        </defs>
        <polygon className="slab" points={pts(iso(-0.3, 8.3), iso(12.3, 8.3), iso(12.3, 8.3, -0.35), iso(-0.3, 8.3, -0.35))} />
        <polygon className="slab" points={pts(iso(12.3, -0.3), iso(12.3, 8.3), iso(12.3, 8.3, -0.35), iso(12.3, -0.3, -0.35))} />
        <polygon className="ground" points={pts(iso(-0.3, -0.3), iso(12.3, -0.3), iso(12.3, 8.3), iso(-0.3, 8.3))} />
        {AREAS.map(({ id }) => {
          const r = ROOMS[id];
          return (
            <polygon key={id} className={`room ${states[id].toLowerCase()}`}
              points={pts(iso(r.x, r.y), iso(r.x + r.w, r.y), iso(r.x + r.w, r.y + r.d), iso(r.x, r.y + r.d))} />
          );
        })}
        <g className="agent" style={{ transform: `translate(${ax}px, ${ay}px)` }}><ellipse rx="190" ry="110" fill="url(#torch)" /></g>
        {AREAS.map(({ id }) => <g key={id} className={`stock ${states[id].toLowerCase()}`}>{ROOMS[id].boxes.map((b, i) => <Block key={i} box={b} />)}</g>)}
        <g className="agent" style={{ transform: `translate(${ax}px, ${ay}px)` }}>
          <rect x="-1.5" y="-120" width="3" height="120" fill="url(#beam)" />
          <ellipse className="ring" rx="17" ry="10" /><ellipse className="core" rx="6" ry="3.6" />
        </g>
        {AREAS.map(({ id, short }) => {
          const r = ROOMS[id], [x, y] = iso(r.x + r.w / 2, r.y + r.d - 0.45);
          return (
            <g key={id} className={`tag ${states[id].toLowerCase()}`} transform={`translate(${x} ${y})`}>
              <text textAnchor="middle" className="name">{short}</text>
              <text textAnchor="middle" y="19" className="state">
                {describe(states[id])}{bugs[id] ? `, ${bugs[id]} found` : ""}
              </text>
            </g>
          );
        })}
      </svg>
      <figcaption>
        <ul className="arealist">
          {AREAS.map(({ id, title }) => (
            <li key={id} className={states[id].toLowerCase()}><span>{title}</span><strong>{describe(states[id])}</strong></li>
          ))}
        </ul>
      </figcaption>
    </figure>
  );
}
