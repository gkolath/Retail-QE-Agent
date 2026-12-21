import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api, ApiError } from "../api/client";
import { Launch } from "./Launch";

beforeEach(() => {
  window.scrollTo = vi.fn();
  vi.spyOn(api, "options").mockResolvedValue({ depths: [], areas: [], defects: [{ id: "slow", title: "Slow cart", severity: "HIGH" }] });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });
const button = () => screen.getByRole("button", { name: /launch/i }) as HTMLButtonElement;

it("launches a deep mystery hunt with one click, and only once", async () => {
  const start = vi.spyOn(api, "start").mockReturnValue(new Promise(() => {}));
  render(<Launch />);
  fireEvent.click(button());
  fireEvent.click(button());
  expect(start).toHaveBeenCalledTimes(1);
  expect(start).toHaveBeenCalledWith({ depth: "deep", mode: "mystery", pace: "watch" });
  expect(button().disabled).toBe(true);
});
it("offers the running hunt when one is already going", async () => {
  vi.spyOn(api, "start").mockRejectedValue(new ApiError("busy", 409, "run-1"));
  render(<Launch />);
  fireEvent.click(button());
  fireEvent.click(await screen.findByRole("button", { name: "Watch the running hunt" }));
  await waitFor(() => expect(location.pathname).toBe("/hunt/run-1"));
});
it("needs at least one bug in Choose mode", async () => {
  const start = vi.spyOn(api, "start").mockReturnValue(new Promise(() => {}));
  render(<Launch />);
  fireEvent.click(screen.getByLabelText("Choose"));
  expect(button().disabled).toBe(true);
  fireEvent.click(await screen.findByLabelText(/Slow cart/));
  fireEvent.click(button());
  expect(start.mock.calls[0][0].defects).toEqual(["slow"]);
});
