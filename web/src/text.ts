import type { Bug, Rating, Result, RunSummary, Severity, Status } from "./api/types";

export const AREAS = [
  { id: "pricing", title: "Pricing and promotions", short: "Pricing" },
  { id: "cart", title: "Cart and stock", short: "Cart and stock" },
  { id: "checkout", title: "Checkout and payment", short: "Checkout" },
  { id: "access", title: "Access and data", short: "Access" },
  { id: "assistant", title: "AI assistant", short: "Assistant" },
  { id: "performance", title: "Performance", short: "Performance" },
  { id: "agents", title: "Agent access", short: "Agent access" },
] as const;

export const areaTitle = (id: string) => AREAS.find((a) => a.id === id)?.title ?? id;
export const word = (s: string) => s.charAt(0).toUpperCase() + s.slice(1).toLowerCase();
export const ragWord: Record<Rating, string> = { RED: "Red", AMBER: "Amber", GREEN: "Green" };
export const SEVERITIES: Severity[] = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];
export const statusWord: Record<Status, string> = {
  running: "Running", finished: "Finished", stopped: "Stopped early", interrupted: "Interrupted", failed: "Failed",
};
export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export function verdict(r: Result): string {
  const serious = r.bugs.filter((b) => b.severity === "CRITICAL" || b.severity === "HIGH").length;
  if (r.rating === "RED") return `Don't release yet. ${plural(serious, "serious bug")} found.`;
  if (r.stopped) return "No serious bugs so far, but the hunt was stopped early.";
  if (r.rating === "AMBER") return "No serious bugs, but some points need attention.";
  return "This store resisted every attack.";
}

export const when = (iso: string) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
};

export function countText(counts: RunSummary["counts"]): string {
  const parts = SEVERITIES.filter((s) => counts[s]).map((s) => `${counts[s]} ${s.toLowerCase()}`);
  return parts.join(", ") || "None";
}

export function compareBugs(older: Bug[], newer: Bug[]) {
  const a = new Set(older.map((b) => b.attack)), b = new Set(newer.map((x) => x.attack));
  return {
    appeared: newer.filter((x) => !a.has(x.attack)),
    gone: older.filter((x) => !b.has(x.attack)),
    open: newer.filter((x) => a.has(x.attack)),
  };
}
