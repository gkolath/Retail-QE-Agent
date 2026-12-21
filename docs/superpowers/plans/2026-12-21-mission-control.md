# Mission Control Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One click launches an autonomous bug hunt on the demo store, shown live in a React dashboard and reported with RAG ratings.

**Architecture:** `retail_qe.hunt` attacks the store over HTTP and emits numbered events. `retail_qe.server` runs hunts, stores them and streams events. `web/` is a React client of that API; its build is served by `retail-qe serve`.

**Tech Stack:** Python 3.11+ standard library, pytest; React, TypeScript, Vite, Vitest, Playwright; Node 20.19.

**Spec:** `docs/superpowers/specs/2026-12-21-mission-control-design.md`

## Global Constraints

- Zero Python runtime dependencies. No internet resources loaded by the web app at run time.
- Server binds 127.0.0.1 only; requests with a foreign Host or Origin get 403. The browser never supplies a target address.
- Hunter input is `base_url` and public rules only. Planted bugs are absent from every API response and event until the hunt ends.
- Store text renders as text, never HTML. Secrets are masked before events or storage.
- RAG: confirmed or intermittent HIGH/CRITICAL = RED; MEDIUM, lower intermittent or incomplete = AMBER; stopped or crashed is never GREEN.
- Areas: `pricing`, `cart`, `checkout`, `access`, `assistant`, `performance`, `agents`.
- Release risk is labelled "sample data" and excluded from RAG.
- Existing `run` and `demo` commands, endpoints, field names and all 42 tests keep working.

## Review Focus

- Double-clicking Launch or launching from two tabs: one hunt starts, the other request gets 409 (Task 6).
- Refreshing mid-hunt: events replay with no gaps or duplicates (Tasks 6, 9).
- Stopping during a simultaneous-request attack: ends within 5 s, report kept, not GREEN (Tasks 4, 6).
- A truncated or corrupt file in `qe-runs/`: skipped, history still loads (Task 6).
- Hostile product or review text such as `<img onerror>`: appears literally on screen and in the export (Tasks 7, 10).

## Files

```
src/retail_qe/mock_store.py          store state and 15 new defects
src/retail_qe/hunt/models.py         Step, Outcome, Bug, HuntResult, AREAS
src/retail_qe/hunt/session.py        recording HTTP session, masking
src/retail_qe/hunt/attacks/*.py      pricing, cart, checkout, access, assistant
src/retail_qe/hunt/engine.py         survey, priority, confirm, shrink, events
src/retail_qe/hunt/baseline.py       existing capabilities -> Bug
src/retail_qe/hunt/rag.py  score.py  ratings; mystery planting and scoring
src/retail_qe/server/{app,runs,export}.py
web/src/{api,state,screens,components}/
```

---

### Task 1: Tougher demo store

**Files:** Modify `src/retail_qe/mock_store.py`; Test `tests/test_mock_store.py`

**Interfaces — Produces:**
- `HUNT_DEFECTS: frozenset[str]` (the 15 names in the spec), included in `KNOWN_DEFECTS`.
- `GET /rules.json` -> `{max_quantity, free_delivery_threshold, delivery_fee, promos: [{code, rate, expired}], stackable: false}`
- `POST /api/checkout/session` also accepts `email`; `GET` and `PATCH /api/checkout/session/{id}`. Reading or changing needs the `X-Session-Key` returned at creation.
- `GET /api/stock/{sku}` -> `{sku, available}`; `POST /api/reviews {sku, text}`; `/api/assistant` accepts `conversation_id`.
- `POST /api/test/reset` restores stock, sessions, reviews and conversations.

- [ ] **Step 1: Failing tests.** Parametrise over a table `(defect, exploit)`; for each: `assert exploit(clean) is False` and `assert exploit(store_with(defect)) is True`. Each exploit is the spec's attack in its smallest form. Also assert `payment_race` resists a sequential second payment, and an unreadable session returns 404.
- [ ] **Step 2:** `pytest tests/test_mock_store.py -q`; expect failures.
- [ ] **Step 3: Implement.** One lock guards stock and payment state. `payment_race` and `oversell` check outside the lock, sleep 20 ms, then write. `combination_total` adds 1.00 only for 2+ distinct SKUs, a quantity of 3 or more, and a promo. `rounding_drift` rounds the discount per unit.
- [ ] **Step 4:** Full `pytest -q`; expect all old and new tests to pass.

### Task 2: Hunt models, session and masking

**Files:** Create `hunt/models.py`, `hunt/session.py`; Test `tests/hunt/test_session.py`

**Interfaces — Produces:**
- `Step(method, path, body, headers, status, response, elapsed_ms)` with `curl(base_url) -> str`
- `Outcome(violated: bool, summary: str, steps: list[Step], measured: dict)`
- `Bug(id, attack, area, severity, title, summary, impact, fix, params, steps, attempts, reproduced, status)`; `status` is `"confirmed" | "intermittent"`
- `HuntResult(bugs, areas, probes, incomplete, stopped, seed, depth, coverage, release_decision)`
- `HuntSession(base_url, stop)` with `get`, `post`, `patch`, `together(calls) -> list[Response]`, `steps`
- `mask(value)` replaces secret-like codes, session keys and tokens with `••••`

- [ ] **Step 1: Failing tests:** `mask` hides `INTERNAL-DISCOUNT-CODE-STAFF50` and `X-Session-Key` values, and leaves `SAVE10` and prices; `curl()` survives a single quote in the body; `together` returns results in call order.
- [ ] **Step 2:** Run, see failures. **Step 3:** Implement. **Step 4:** Run, see passes.

### Task 3: Fifteen attacks

**Files:** Create `hunt/attacks/{__init__,base,pricing,cart,checkout,access,assistant}.py`; Test `tests/hunt/test_attacks.py`

**Interfaces — Consumes:** Task 2. **Produces:**
- `Attack` attributes: `id, area, severity, likelihood, title, impact, fix, related: tuple[str, ...]`
- `variants(survey: Survey, depth: str, rng: Random) -> list[dict]`, `attempt(s: HuntSession, survey, params) -> Outcome`, `smaller(params) -> Iterator[dict]`, `why(params) -> str`
- `ATTACKS: list[Attack]`; `Survey(products, rules)`

- [ ] **Step 1: Failing tests,** for each attack: violated on a store with its defect, not violated on the clean store, and not violated when the store is unreachable (that raises `ProbeError`).
- [ ] **Step 2:** Run, see failures. **Step 3:** Implement; expected totals come from published rules and page prices, never from importing `mock_store`. Add a test that no module in `hunt/attacks` or `engine.py` imports it.
- [ ] **Step 4:** Run, see passes.

### Task 4: Autonomous engine

**Files:** Create `hunt/engine.py`, `hunt/baseline.py`; Test `tests/hunt/test_engine.py`

**Interfaces — Produces:**
- `Hunter(base_url, config, depth="deep", seed=None, emit=callable, stop=Event).run() -> HuntResult`
- Events: `phase`, `decision {attack, area, title, reason, score}`, `probe {n, attack, area, params, verdict, steps}`, `suspect`, `confirming {attempt, of}`, `shrunk {before, after}`, `bug`, `incomplete`, `area_rag`, `finished`
- `baseline.to_bugs(results) -> list[Bug]`

- [ ] **Step 1: Failing tests:** a confirmed bug raises its related attacks' score and the next `decision.reason` names that bug; the `combination_total` reproduction shrinks to 2 SKUs with quantities 3 and 1; the same seed gives the same decision order on a clean store; a raising attack yields `incomplete` and the hunt continues; stop ends within 5 s; an attack violated on 1 of 3 retries is `intermittent`.
- [ ] **Step 2:** Run, see failures.
- [ ] **Step 3: Implement.** Score = severity weight (10/6/3/1) x likelihood x 1.5 per confirmed related bug x 0.6 per previous variant of the same attack. Retries: quick 1, deep 3, relentless 5. Reset the store between probes. Baseline runs first, with peak readiness alone so timings are not disturbed.
- [ ] **Step 4:** Run, see passes.

### Task 5: RAG and mystery scoring

**Files:** Create `hunt/rag.py`, `hunt/score.py`; Test `tests/hunt/test_rag_score.py`

**Interfaces — Produces:** `rate_area(bugs, incomplete) -> str`, `rate_overall(areas, stopped) -> str`, `plant(rng) -> set[str]`, `score(planted, bugs) -> {found, missed, false_alarms}`

- [ ] **Step 1: Failing tests:** every row of the spec's RAG table; a stopped hunt with no bugs is AMBER; over 500 seeds `plant` gives 5 to 8 bugs with 2+ CRITICAL and no masking pair; one defect causing three findings counts as one found and no false alarms.
- [ ] **Step 2:** Run, see failures.
- [ ] **Step 3: Implement.** `DETECTS: dict[str, set[str]]` maps each attack or check ID to the defects it can reveal. Masking pairs: `pay_fails`, `block_all_agents` and `flaky` never appear with payment, cart or checkout bugs.
- [ ] **Step 4:** Run, see passes.

### Task 6: Run manager and API

**Files:** Create `server/{__init__,runs,app}.py`; Modify `cli.py`, `.gitignore`; Test `tests/server/test_api.py`

**Interfaces — Produces:** `retail-qe serve [--port 8420] [--runs-dir qe-runs] [--no-open]`

| Route | Result |
|---|---|
| `GET /api/options` | depths, areas, defects with titles |
| `POST /api/runs {depth, mode, defects?}` | 201 `{id}`; 409 if one is running; 400 if invalid |
| `POST /api/runs/{id}/stop` | 202 |
| `GET /api/runs`, `GET /api/runs/{id}` | summaries; full run |
| `GET /api/runs/{id}/events` | event stream; honours `Last-Event-ID` |
| `GET /api/runs/{id}/export.{html,json}` | download |

- [ ] **Step 1: Failing tests:** two simultaneous starts give one 201 and one 409; foreign Host and Origin give 403; reconnecting from event 10 starts at 11; no response or event contains planted names in mystery mode before `finished`; a corrupt run file is skipped; an unfinished run loads as `interrupted`; `../` paths give 404.
- [ ] **Step 2:** Run, see failures. **Step 3:** Implement; write files to a temporary name, then rename. **Step 4:** Run, see passes.

### Task 7: Reports

**Files:** Create `server/export.py`; Test `tests/server/test_export.py`

**Interfaces — Produces:** `render_html(run: dict) -> str`

- [ ] **Step 1: Failing tests:** output has the overall and seven area ratings as text, each bug's steps and fix, and what was not tested; contains no `http` asset links; hostile text is escaped; secrets are masked.
- [ ] **Step 2:** Run, see failures. **Step 3:** Implement with a print stylesheet. **Step 4:** Run, see passes.

### Task 8: Launch screen and web foundation

**Files:** Create `web/` (Vite project), `web/src/api/{client,types}.ts`, `web/src/screens/Launch.tsx`, `web/src/styles/tokens.css`; Test `web/src/screens/Launch.test.tsx`

**Interfaces — Produces:** types mirroring Tasks 2, 4 and 6; `api.start()`, `api.stop()`, `api.runs()`, `api.run()`, `api.options()`

- [ ] **Step 1:** Load the frontend-design skill and settle the visual language within the spec's look.
- [ ] **Step 2: Failing tests:** Deep and Mystery are preselected; one click on Launch posts them; Launch disables while starting; a 409 offers "Watch the running hunt".
- [ ] **Step 3:** Implement. **Step 4:** `npm test` and `npm run build` pass.

### Task 9: Live hunt

**Files:** Create `web/src/state/hunt.ts`, `web/src/screens/Live.tsx`, `web/src/components/{AttackMap,AgentPanel,BugFeed,Timeline,ProbeDrawer}.tsx`; Test `web/src/state/hunt.test.ts`

**Interfaces — Produces:** `reduce(state: HuntState, event: HuntEvent): HuntState`; `useHunt(id)`

- [ ] **Step 1: Failing tests:** replaying an event ID already seen changes nothing; areas move idle, probing, then rated; a dropped connection shows "Reconnecting"; the panel text comes from `decision.reason`.
- [ ] **Step 2:** Implement, including reduced motion. **Step 3:** Tests pass.

### Task 10: Verdict, bug detail, reveal, history and compare

**Files:** Create `web/src/screens/{Verdict,History,Compare}.tsx`, `web/src/components/{BugDetail,Reveal,RagBadge}.tsx`; Tests beside each

- [ ] **Step 1: Failing tests:** `RagBadge` always renders a word; Reveal lists found, missed and false alarms at equal heading level; release risk shows "Sample data"; `<img onerror>` in evidence renders as text; Compare sorts bugs into new, fixed and still open.
- [ ] **Step 2:** Implement. **Step 3:** Tests pass.

### Task 11: Acceptance, docs and CI

**Files:** Create `scripts/acceptance.py`, `web/e2e/hunt.spec.ts`; Modify `README.md`, `docs/ARCHITECTURE.md`, `.github/workflows/ci.yml`

- [ ] **Step 1:** `acceptance.py` runs each of the 30 defects alone at Deep, 20 clean Deep hunts, and 20 seeded mystery hunts, and prints totals. Expected: 30/30 found; 20/20 GREEN; mystery totals reported as they are. Runs that include timing checks do not share the machine with other hunts.
- [ ] **Step 2:** Playwright covers launch, live updates, refresh mid-hunt, stop, reveal, bug detail, history and export at 1280px and 390px. Look at the screenshots.
- [ ] **Step 3:** Measure each depth against 20 s, 1 min and 3 min; adjust probe counts if needed, then repeat Step 1.
- [ ] **Step 4:** Update the docs. CI adds a Node job for `npm ci`, `npm test`, `npm run build`.
- [ ] **Step 5:** Full Python and web suites pass.

Commits happen only when George asks, so the tasks have no commit steps.
