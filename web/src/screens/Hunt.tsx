import { useCallback, useEffect, useState } from "react";
import { api, type ApiError } from "../api/client";
import type { Run } from "../api/types";
import { Link } from "../components/Link";
import { Live } from "./Live";
import { Verdict } from "./Verdict";

export function Hunt({ id }: { id: string }) {
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const load = useCallback(() => { api.run(id).then(setRun).catch(setError); }, [id]);
  useEffect(load, [load]);
  if (error) {
    return (
      <main className="page">
        <h1>{error.status === 404 ? "This hunt doesn't exist" : "The hunt could not be opened"}</h1>
        <p>{error.status === 404 ? "It may have been deleted from the runs folder." : error.message}</p>
        <Link className="primary" href="/history">See past hunts</Link>
      </main>
    );
  }
  if (!run) return <main className="page"><p className="muted" role="status">Opening the hunt</p></main>;
  return run.status === "running" ? <Live id={id} created={run.created} onDone={load} /> : <Verdict run={run} />;
}
