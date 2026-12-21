import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import type { Bug, Rating, Run } from "../api/types";
import { RagBadge } from "../components/RagBadge";
import { AREAS } from "../text";
import { CompareView } from "./Compare";
import { Verdict } from "./Verdict";

afterEach(cleanup);
const EVIL = '<img src=x onerror="alert(1)">';
const bug = (attack: string, title = attack): Bug => ({
  id: attack, attack, area: "pricing", severity: "HIGH", title, summary: EVIL, impact: "Costly", fix: "Mend it", params: {},
  steps: [{ method: "POST", path: "/x", body: null, status: 200, response: EVIL, elapsed_ms: 1, curl: "curl x" }],
  script: "BASE=x", attempts: 4, reproduced: 4, status: "confirmed", measured: {},
});
const run = (bugs: Bug[], extra: Partial<Run> = {}): Run => ({
  id: "r" + bugs.length, created: "2026-12-21T00:00:00Z", depth: "deep", mode: "mystery", status: "finished", seconds: 5, error: null,
  result: { depth: "deep", seed: 1, bugs, rating: "RED", probes: 9, stopped: false, coverage: [], not_tested: ["Refunds"],
    areas: Object.fromEntries(AREAS.map((a) => [a.id, "GREEN" as Rating])), release: { decision: "HOLD", revenue_at_risk: 1, sample_data: true } },
  score: { planted: [{ id: "a", title: "A" }, { id: "b", title: "B" }], found: [{ id: "a", title: "A" }], missed: [{ id: "b", title: "B" }], false_alarms: [] },
  ...extra,
});

it("always says the rating in words", () => {
  render(<>{(["RED", "AMBER", "GREEN"] as Rating[]).map((r) => <RagBadge key={r} rating={r} />)}</>);
  for (const w of ["Red", "Amber", "Green"]) expect(screen.getByText(w)).toBeTruthy();
});
it("shows store text as text and labels sample data", () => {
  const { container } = render(<Verdict run={run([bug("a")])} />);
  expect(container.querySelector("img")).toBeNull();
  expect(screen.getAllByText(EVIL).length).toBeGreaterThan(0);
  expect(screen.getByText("Sample data.")).toBeTruthy();
});
it("reveals found, missed and false alarms with equal weight", () => {
  render(<Verdict run={run([bug("a")])} />);
  expect(screen.queryByText("Missed")).toBeNull();
  expect(screen.queryByText(/retail-qe store/)).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Reveal hidden bugs" }));
  expect(screen.getByText("retail-qe store --defects a,b")).toBeTruthy();
  for (const name of [/^Found 1$/, /^Missed 1$/, /^False alarms 0$/]) expect(screen.getByRole("heading", { level: 3, name })).toBeTruthy();
});
it("explains a hunt with no report", () => {
  render(<Verdict run={run([], { result: null, score: null, status: "interrupted" })} />);
  expect(screen.getByRole("heading", { name: "This hunt did not finish" })).toBeTruthy();
});
it("sorts bugs into new, gone and still open", () => {
  render(<CompareView older={run([bug("old"), bug("both")])} newer={run([bug("both"), bug("fresh"), bug("extra")])} />);
  const inside = (h: RegExp) => within(screen.getByRole("heading", { name: h }).parentElement!);
  expect(inside(/^New/).getByText(/fresh/)).toBeTruthy();
  expect(inside(/^No longer found/).getByText(/old/)).toBeTruthy();
  expect(inside(/^Still open/).getByText(/both/)).toBeTruthy();
});
