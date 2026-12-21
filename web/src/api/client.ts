import type { Depth, Mode, Options, Pace, Run, RunSummary } from "./types";

export class ApiError extends Error {
  constructor(message: string, public status: number, public runId?: string) {
    super(message);
  }
}

async function call<T>(path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, body === undefined ? undefined : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Can't reach the server. Check that retail-qe serve is still running, then try again.", 0);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(data.error ?? `The server returned an error (${res.status}).`, res.status, data.id);
  return data as T;
}

export interface StartRequest { depth: Depth; mode: Mode; pace: Pace; defects?: string[] }

export const api = {
  options: () => call<Options>("/api/options"),
  runs: () => call<RunSummary[]>("/api/runs"),
  run: (id: string) => call<Run>(`/api/runs/${encodeURIComponent(id)}`),
  start: (req: StartRequest) => call<{ id: string }>("/api/runs", req),
  stop: (id: string) => call<unknown>(`/api/runs/${encodeURIComponent(id)}/stop`, {}),
};
