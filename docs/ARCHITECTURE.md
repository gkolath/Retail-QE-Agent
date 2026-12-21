# Architecture

```
cli.py ──► agent.QEAgent ──► capabilities/* ──► http.HttpClient ──► target
                │                  │
                │                  └── CapabilityResult (checks, findings, metrics)
                └── Report (JSON + Markdown)
```

## Flow

`QEAgent.run()` builds one `HttpClient` and runs the enabled capabilities in a fixed order:
commerce_integrity, agent_readiness, ai_assurance, peak_readiness, release_risk. Release risk runs
last because it reads the findings of the others: any prior CRITICAL finding forces HOLD, and a
prior HIGH finding lifts GO to GO_WITH_CONDITIONS.

Each capability gets a `Context` (base URL, HTTP client, its own config section, the full config,
the config's directory, and prior results) and returns a `CapabilityResult`. A capability that
raises is caught and recorded as a `capability_crashed` HIGH finding, so one failure never hides
the rest.

## Findings

`CapabilityResult.check(name, ok, severity, message, **evidence)` records every check and creates a
finding when `ok` is false. Severity is `INFO < LOW < MEDIUM < HIGH < CRITICAL`. A capability
`passed` when it has no HIGH or CRITICAL finding. `skipped` holds a reason string when a capability
declined to run (for example peak readiness without opt-in).

## Conventions

- Money is `Decimal` everywhere (`money.py`), rounded half up to 2 places.
- `HttpClient` never raises on HTTP errors. It returns a `Response` with `status` (0 on transport
  failure), so checks treat failures as data.
- Loopback hosts bypass proxies.

## Extension points

| Point | Where | Use |
|---|---|---|
| `JourneyDriver` | `agent_readiness.py` | Drive a real browser instead of HTTP |
| `Judge` callable | `ai_assurance.py` | Plug in any rubric grader. `anthropic_judge()` is one |
| Source adapters | `capabilities/_sources.py` | Read prices and stock from other page or feed shapes |
| Mock defects | `mock_store.py` | Add a seeded defect, then a test that proves it is caught |

## Adding a capability

1. Add `capabilities/<name>.py` with a class that has `name` and `run(ctx) -> CapabilityResult`.
2. Register it in `QEAgent._capabilities()` and `ORDER`.
3. Add a config section to `data/demo.toml`, seeded defects to the mock store, and tests that show
   the clean run passes and each defect is caught.
