export type Rating = "RED" | "AMBER" | "GREEN";
export type Severity = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | "INFO";
export type Depth = "quick" | "deep" | "relentless";
export type Mode = "mystery" | "clean" | "choose";
export type Pace = "watch" | "fast";
export type Status = "running" | "finished" | "stopped" | "interrupted" | "failed";

export interface Named { id: string; title: string }
export interface Options {
  depths: (Named & { text: string })[];
  areas: Named[];
  defects: (Named & { severity: Severity })[];
}
export interface Step {
  method: string; path: string; body: unknown; status: number; response: string; elapsed_ms: number; curl: string;
}
export interface Bug {
  id: string; attack: string; area: string; severity: Severity; title: string; summary: string; impact: string;
  fix: string; params: Record<string, unknown>; steps: Step[]; script: string; attempts: number; reproduced: number;
  status: "confirmed" | "intermittent"; measured: Record<string, unknown>;
}
export interface Coverage {
  attack: string; area: string; title: string; tries: number; result: "held" | "broken" | "incomplete" | "not run";
}
export interface Result {
  depth: Depth; seed: number; bugs: Bug[]; areas: Record<string, Rating>; rating: Rating; probes: number;
  stopped: boolean; coverage: Coverage[]; not_tested: string[];
  release: { decision: string; revenue_at_risk: number; sample_data: boolean } | null;
}
export interface Score { planted: Named[]; found: Named[]; missed: Named[]; false_alarms: Named[] }
export interface Run {
  id: string; created: string; depth: Depth; mode: Mode; status: Status; seconds: number | null;
  error: string | null; result: Result | null; score: Score | null;
}
export interface RunSummary {
  id: string; created: string; depth: Depth; mode: Mode; status: Status; seconds: number | null;
  rating: Rating | null; counts: Record<string, number>; probes: number;
  score: Record<"planted" | "found" | "missed" | "false_alarms", number> | null;
}
export interface Probe {
  n: number; attack: string; area: string; title: string; verdict: "held" | "broken"; steps: Step[];
}
interface Tag { attack: string; area: string; title: string }
export type HuntEvent = { id: number } & (
  | { type: "phase"; data: { name: string; text: string } }
  | { type: "survey"; data: { products: number; promos: number; max_quantity: number } }
  | { type: "decision"; data: Tag & { reason: string; score: number | null } }
  | { type: "probe"; data: Probe }
  | { type: "suspect"; data: Tag & { summary: string } }
  | { type: "confirming"; data: Tag & { attempt: number; of: number } }
  | { type: "shrunk"; data: Tag & { before: unknown; after: unknown } }
  | { type: "bug"; data: { attack: string; area: string; bug: Bug } }
  | { type: "incomplete"; data: Tag & { error: string } }
  | { type: "area_rag"; data: { area: string; rating: Rating } }
  | { type: "finished"; data: { rating: Rating; stopped: boolean } }
  | { type: "complete"; data: { status: Status; error: string | null } }
);
export const EVENT_TYPES: HuntEvent["type"][] = [
  "phase", "survey", "decision", "probe", "suspect", "confirming", "shrunk", "bug", "incomplete", "area_rag",
  "finished", "complete",
];
