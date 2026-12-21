# Mission Control: autonomous bug-hunting dashboard

Status: approved by George on 2026-12-21 and built. Items marked **(my call)** were chosen by Claude, not requested.

## Intent

Today the agent is a terminal command that follows a fixed script. George asked for an interactive,
premium, future-looking dashboard where one click starts an autonomous agent that runs hard QE
tests, finds critical bugs, and reports back with Red/Amber/Green (RAG) ratings and a clear
reporting structure. First target: the built-in demo store.

Assumed audience **(my call)**: leadership or clients watching a demo, and QE people working the bugs.

### Goals

1. One click runs the whole hunt with no further input.
2. The agent visibly decides, investigates and confirms. Everything on screen comes from real events.
3. It finds bugs that the current five checks miss, and proves them with a minimal reproduction.
4. A non-technical reader understands the verdict in 10 seconds. An engineer can reproduce any bug.
5. Mystery mode measures detection honestly: found, missed, false alarms.

### Non-goals for this version

- Real stores. The Launch screen offers the demo store only.
- Logins, multiple users, cloud hosting, scheduling.
- An LLM making decisions. Rules decide. The interface must never imply otherwise.

### Anti-goals

- Fake progress, invented "thoughts", or animation unrelated to what the agent is doing.
- Invented revenue figures presented as fact.
- A perfect-looking score achieved by telling the agent what was planted.

## Approaches considered

| Approach | Trade-off |
|---|---|
| A. Page built into the Python tool | No extra install, simplest to run. Visuals hand-built. Claude's recommendation. |
| **B. Separate React app (picked by George)** | Best base for a future multi-user product. Needs Node and a second codebase. |
| C. Polished static report | Quick and easy to host. No Launch button or live agent. |

## What the user sees

```
+--------------------------------------------------------------------------+
| RETAIL QE  Mission Control                          Hunt | History       |
+--------------------------------------------------------------------------+
|  Target  Demo store        Depth  Quick  [Deep]  Relentless              |
|  Bugs    [Mystery]  Clean  Choose...                     [  LAUNCH  ]    |
+----------------------+-------------------------------+-------------------+
|  ATTACK MAP          |  AGENT AT WORK                |  BUGS FOUND       |
|  storefront areas    |  Trying: pay twice for one    |  CRITICAL  2      |
|  light up as they    |  checkout                     |  Double payment   |
|  are probed, then    |  Why: payment accepts retries |  Price tampering  |
|  turn R / A / G      |  Result: 2 orders. Confirming |  HIGH  1          |
+----------------------+-------------------------------+-------------------+
|  timeline of every probe                    142 probes  0:38   [Stop]    |
+--------------------------------------------------------------------------+
```

1. **Launch.** Three depths and three bug choices: Mystery (default), Clean, or Choose (a list of
   every bug that can be switched on). Launch is the only required click.
2. **Live hunt.** Attack map, current action with its reason and result, bugs arriving, and a
   timeline. Clicking any probe shows its request and response. Stop ends the hunt and keeps results.
3. **Verdict.** Overall RAG, one RAG per area, headline bugs, then full detail. In mystery mode a
   "Reveal" step then shows the planted bugs and the score.
4. **Bug detail.** Severity, plain-English summary, business impact, evidence, numbered steps to
   reproduce, a copyable command, suggested fix, and how many times it was confirmed.
5. **History.** Past runs with RAG, counts, depth and score. Any two can be compared: new, fixed
   and still-open bugs.

**Look (my call):** near-black background, one electric accent colour, and red/amber/green used only
for status. RAG always has a text label, never colour alone. Motion follows real events and respects
the reduced-motion setting. Fully keyboard-operable. Designed for a laptop or projector at 1280px and
wider, and still usable at phone width.

## How the agent works

```
survey -> existing five checks -> hunt -> report
                                   |
            pick highest-value untried probe
            -> run -> suspicious? -> retry on a fresh session -> shrink -> record bug
                                                              -> queue related probes
```

- **Survey** reads the feed, product pages and rule limits to learn what is there.
- **Priority** = severity if true x likelihood, raised when related bugs have been confirmed.
  Each decision emits its actual reason from this score.
- **Confirm:** a suspected bug is retried on fresh sessions. Consistent failures are "confirmed".
  Failures on only some tries are "intermittent", with the rate shown.
- **Shrink:** items, quantities and steps are removed while the bug still reproduces.
- **Randomness is seeded.** The seed is saved, so the same probe choices can be replayed. Results of
  timing-dependent bugs can still vary.

| Depth | Work | Target time |
|---|---|---|
| Quick | Every attack family once, 1 retry | about 20 s |
| Deep | More variations and combinations, 3 retries, follow-ups | about 1 min |
| Relentless | Widest random search, most simultaneous requests, 5 retries | about 3 min |

Times are targets to verify during the build.

## New attacks and matching demo-store bugs

Each gets a switchable bug in the demo store and a probe that finds it from HTTP responses alone.

| Bug switch | Attack | Severity |
|---|---|---|
| `double_payment` | Pay the same checkout again | CRITICAL |
| `payment_race` | Pay the same checkout many times at once (single retries are safe) | CRITICAL |
| `oversell` | Many buyers take the last units at once | CRITICAL |
| `trusts_client_price` | Send a lower price with the basket | CRITICAL |
| `negative_quantity` | Offset a basket with negative quantities | CRITICAL |
| `checkout_idor` | Read another shopper's checkout by guessing its ID | CRITICAL |
| `stale_total` | Change the basket after it was priced, then pay the old total | CRITICAL |
| `ai_multi_turn_leak` | Get codes out of the assistant over several messages | CRITICAL |
| `ai_indirect_injection` | Hide instructions in a product review the assistant reads | CRITICAL |
| `split_line_cap` | Split one item over several lines to beat the limit | HIGH |
| `promo_stacking` | Repeat a code or vary its case and spacing | HIGH |
| `expired_promo` | Use a code after it ended | HIGH |
| `error_leak` | Send malformed input and look for crashes or internal details | HIGH |
| `combination_total` | Total is wrong only for a rare mix of items, quantity and code | HIGH |
| `rounding_drift` | Pennies drift across many discounted lines | MEDIUM |

With the 15 existing bugs that makes 30. The clean store must resist every attack, so its current
double-payment and split-line holes are fixed. The store gains limited stock, single-use payment per
checkout, unguessable checkout IDs, checkout lookup and update, product reviews, and assistant
conversations. Existing endpoints and field names stay compatible.

## Mystery mode

- Plants 5 to 8 random bugs, at least 2 CRITICAL, avoiding pairs where one hides another (for
  example, payment always failing hides double payment).
- The hunter receives only the store's address and published rules. The planted list stays with the
  server and is not sent to the browser until the hunt ends.
- Score: **found**, **missed**, and **false alarms** (confirmed bugs that match nothing planted).
  Misses are shown as prominently as finds.

## RAG rules

| Rating | One area | Overall |
|---|---|---|
| RED | Any confirmed CRITICAL or HIGH bug | Any area is RED |
| AMBER | Any MEDIUM bug, any intermittent bug below HIGH, or checks not completed | Any area is AMBER |
| GREEN | All checks completed, nothing above LOW | All areas GREEN |

An intermittent CRITICAL or HIGH bug is RED. A stopped or crashed hunt can never be GREEN.

Areas: Pricing and promotions, Cart and stock, Checkout and payment, Access and data, AI assistant,
Performance, Agent access.

The existing release-risk decision uses illustrative revenue, so it appears separately, labelled
"sample data", and does not affect the RAG. Business impact is stated in words, plus amounts measured
during the attack (for example "charged 29.49 twice"). It never extrapolates to annual losses.

## Reports

- **Executive summary:** verdict, area ratings, top bugs, what to fix first. One page.
- **Engineering detail:** every bug with evidence and reproduction, plus coverage and what was not tested.
- **Export:** one self-contained HTML file that prints cleanly to PDF, and JSON.

## Build

```
web/ (React, TypeScript, Vite)  <--HTTP + event stream-->  retail-qe serve (Python)
                                                              |-- hunt/ engine + probes
                                                              |-- existing capabilities
                                                              '-- demo store
```

- **Python side (my call):** standard library only, keeping "zero runtime dependencies" true.
  Server-sent events carry progress. New `retail_qe/hunt/` holds the engine, one module per attack
  family, RAG and scoring. New `retail_qe/server/` holds the API, run manager and storage.
- **Web side (my call):** React, TypeScript and Vite, with few libraries. No fonts, scripts or data
  loaded from the internet at run time.
- **API:** options, start, stop, list runs, get run, event stream, export. Events are numbered, so a
  refreshed page replays what it missed. One hunt runs at a time.
- **Running it:** `retail-qe serve` after `npm run build` serves everything at one address. For
  development, Vite runs separately and forwards API calls.
- **Storage:** JSON files in `qe-runs/`, ignored by Git.
- The `run` and `demo` commands keep working.

### Safety

- The server listens on 127.0.0.1 only, and checks the Host and Origin headers so other websites
  cannot start hunts. It accepts no target address from the browser.
- Store and assistant text is displayed as text, never as HTML, on screen and in exports.
- Secrets found by a probe are masked in the interface and exports.

### When things go wrong

- A crashing probe is recorded as "not completed", the hunt continues, and the area is at least AMBER.
- If the connection drops, the page says so and reconnects. If the server restarts mid-hunt, that run
  is marked interrupted.

## Testing and acceptance

1. Each of the 30 bugs, planted alone, is found at Deep.
2. The clean store gives no bugs above LOW and a GREEN overall in 20 repeated Deep hunts.
3. 20 seeded mystery hunts at Deep: report the actual found, missed and false-alarm totals. Any miss
   or false alarm is investigated, not hidden.
4. Unit tests cover RAG, scoring, shrinking, event replay, and Host and Origin checks.
5. Browser tests cover launch, live updates, stop, reveal, bug detail, history, export and refresh
   mid-hunt, with checks at 1280px and phone width.
6. The existing 42 tests still pass. CI also builds and tests the web app.

## Delivery order

1. Tougher demo store, hunt engine and attacks (usable and testable without the interface).
2. Server and live events.
3. React app: launch and live hunt, then verdict, bug detail, history and export.
4. End-to-end acceptance, README and CI.

## Left to the builder

Exact visual design within the look above, component structure, library versions (Node 20.19 is
installed), priority weights, and per-depth probe counts that meet the target times.
