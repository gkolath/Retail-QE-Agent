import { useEffect, useReducer } from "react";
import { EVENT_TYPES, type Bug, type HuntEvent, type Probe, type Rating, type Status } from "../api/types";
import { AREAS } from "../text";

export type AreaState = "idle" | "probing" | Rating;
export interface HuntState {
  lastId: number;
  link: "connecting" | "live" | "reconnecting" | "lost";
  phase: string;
  area: string | null;
  title: string;
  reason: string;
  activity: string;
  tone: "working" | "held" | "broken" | "incomplete";
  rated: Record<string, Rating>;
  probes: Probe[];
  bugs: Bug[];
  incomplete: number;
  ended: Status | null;
  error: string | null;
}
export type Action = HuntEvent | { type: "link"; link: HuntState["link"] };

export const initial: HuntState = {
  lastId: 0, link: "connecting", phase: "Starting", area: null, title: "Getting ready", reason: "Opening the demo store.",
  activity: "", tone: "working", rated: {}, probes: [], bugs: [], incomplete: 0, ended: null, error: null,
};

export function reduce(s: HuntState, e: Action): HuntState {
  if (e.type === "link") return s.ended ? s : { ...s, link: e.link };
  // Reconnecting can repeat events. Only the final event is accepted twice, as a restarted server renumbers it.
  if (e.id <= s.lastId && e.type !== "complete") return s;
  const n: HuntState = { ...s, lastId: Math.max(s.lastId, e.id), link: "live" };
  switch (e.type) {
    case "phase":
      return { ...n, phase: e.data.text, ...(e.data.name === "survey" && {
        title: "Looking around the store", reason: "I'm reading the product pages, stock levels and published rules." }) };
    case "survey":
      return { ...n, activity: `Found ${e.data.products} products and ${e.data.promos} promo codes.` };
    case "decision":
      return { ...n, area: e.data.area, title: e.data.title, reason: e.data.reason, activity: "Trying it now", tone: "working" };
    case "probe":
      return { ...n, area: e.data.area, probes: [...s.probes, e.data], tone: e.data.verdict,
        activity: e.data.verdict === "held" ? "The store resisted" : "Something broke" };
    case "suspect":
      return { ...n, activity: e.data.summary, tone: "broken" };
    case "confirming":
      return { ...n, activity: `Checking it's real: repeat ${e.data.attempt} of ${e.data.of}`, tone: "broken" };
    case "shrunk":
      return { ...n, activity: "Found a simpler way to reproduce it", tone: "broken" };
    case "bug":
      return { ...n, bugs: [...s.bugs, e.data.bug], tone: "broken",
        activity: e.data.bug.status === "confirmed" ? "Bug confirmed" : "Bug recorded. It only happens sometimes" };
    case "incomplete":
      return { ...n, incomplete: s.incomplete + 1, tone: "incomplete", activity: `Could not finish this check: ${e.data.error}` };
    case "area_rag":
      return { ...n, rated: { ...s.rated, [e.data.area]: e.data.rating } };
    case "finished":
      return { ...n, phase: "Writing the report", area: null, activity: "" };
    case "complete":
      return { ...n, ended: e.data.status, error: e.data.error };
  }
}

export function areaStates(s: HuntState): Record<string, AreaState> {
  return Object.fromEntries(AREAS.map(({ id }) =>
    [id, s.area === id && !s.ended ? "probing" : s.rated[id] ?? "idle"]));
}

export function useHunt(id: string): HuntState {
  const [state, dispatch] = useReducer(reduce, initial);
  useEffect(() => {
    const source = new EventSource(`/api/runs/${encodeURIComponent(id)}/events`);
    source.onopen = () => dispatch({ type: "link", link: "live" });
    source.onerror = () => dispatch({ type: "link", link: source.readyState === EventSource.CLOSED ? "lost" : "reconnecting" });
    for (const type of EVENT_TYPES) {
      source.addEventListener(type, (m) => {
        const msg = m as MessageEvent<string>;
        dispatch({ id: Number(msg.lastEventId), type, data: JSON.parse(msg.data) } as HuntEvent);
        if (type === "complete") source.close();
      });
    }
    return () => source.close();
  }, [id]);
  return state;
}
