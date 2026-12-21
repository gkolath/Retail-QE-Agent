import { describe, expect, it } from "vitest";
import type { HuntEvent } from "../api/types";
import { areaStates, initial, reduce } from "./hunt";

const tag = { attack: "a", area: "cart", title: "Limit" };
const ev = (id: number, type: string, data: object) => ({ id, type, data }) as HuntEvent;

describe("hunt state", () => {
  it("ignores events it has already seen", () => {
    const probe = ev(1, "probe", { ...tag, n: 1, verdict: "held", steps: [] });
    const once = reduce(initial, probe);
    expect(reduce(once, probe)).toBe(once);
    expect(once.probes).toHaveLength(1);
  });
  it("moves an area from idle to probing to rated", () => {
    expect(areaStates(initial).cart).toBe("idle");
    let s = reduce(initial, ev(1, "decision", { ...tag, reason: "Because", score: 3 }));
    expect(areaStates(s).cart).toBe("probing");
    s = reduce(s, ev(2, "area_rag", { area: "cart", rating: "RED" }));
    s = reduce(s, ev(3, "decision", { ...tag, area: "access", reason: "Next", score: 2 }));
    expect(areaStates(s)).toMatchObject({ cart: "RED", access: "probing" });
  });
  it("shows the agent's own reason", () => {
    expect(reduce(initial, ev(1, "decision", { ...tag, reason: "The limit is per product", score: 1 })).reason).toBe("The limit is per product");
  });
  it("reports a dropped connection and recovers", () => {
    const s = reduce(initial, { type: "link", link: "reconnecting" });
    expect(s.link).toBe("reconnecting");
    expect(reduce(s, ev(1, "phase", { name: "hunt", text: "Hunting" })).link).toBe("live");
  });
  it("accepts the final event from a restarted server even with a low number", () => {
    expect(reduce({ ...initial, lastId: 90 }, ev(1, "complete", { status: "interrupted", error: null })).ended).toBe("interrupted");
  });
});
