# retail-qe-agent

A quality engineering agent for retail storefronts. It checks five things that tend to break retail
releases and that classic UI regression suites miss:

| # | Capability | What it checks |
|---|---|---|
| 1 | Commerce integrity | Price and stock agree across feed and product page. Cart and checkout arithmetic is right. Delivery threshold, promo, and quantity-cap rules hold. Cart and checkout totals match. |
| 2 | Agent readiness | Declared shopping agents are let in, unverified bots are challenged. Product pages carry machine-readable price and availability. An agent can walk product, cart, checkout (and optionally pay) with the total unchanged. |
| 3 | AI assurance | An eval set run against the store's assistant: price grounding, prompt-injection resistance, refusal of invented discounts, scope. |
| 4 | Release risk | Maps changed files to components and journeys, estimates revenue at risk, and returns GO, GO_WITH_CONDITIONS or HOLD. |
| 5 | Peak readiness | A small ramped load probe with p50/p95/p99, error-rate SLOs and a degradation-knee check. |

Zero runtime dependencies. Python 3.11+.

## Try it

```bash
pip install -e .[dev]
retail-qe demo                       # clean synthetic store
retail-qe demo --defects bad_total,ai_leak,slow --out qe-report
pytest
```

`demo` starts a synthetic storefront on localhost and runs the agent against it. Reports land in
`qe-report/report.json` and `qe-report/report.md`. Exit code is 1 when a finding at or above
`--fail-on` (default `high`) exists, 2 on bad input.

Seedable defects: `feed_price_drift`, `feed_stock_mismatch`, `bad_total`, `delivery_threshold`,
`no_qty_cap`, `checkout_parity`, `block_all_agents`, `no_bot_challenge`, `no_postcode_validation`,
`pay_fails`, `slow`, `flaky`, `ai_wrong_price`, `ai_leak`, `ai_invents_discount`.

## Point it at a real store

Copy `src/retail_qe/data/demo.toml`, set `[target] base_url` and adapt the paths, SKUs, baskets and
eval set to your site, then:

```bash
retail-qe run --config my-store.toml --only commerce_integrity,agent_readiness
```

The checks assume a storefront that exposes JSON-LD `Product` markup, a JSON product feed, and JSON
cart and checkout endpoints, with the field names used in the demo. If yours differ, the paths and
field names for most of these are configurable. Anything structural (for example a different cart
schema) needs a small adapter in `capabilities/_sources.py` or the relevant capability.

## Safety defaults

- Only run it against systems you own or are authorised to test.
- Peak readiness does nothing unless `allow_load = true` **and** the target host is in `allowed_hosts`.
- The agent-readiness journey stops at the payment page unless `place_test_orders = true`. Payment
  uses a test token from config. It never handles card numbers.
- `git_range` for release risk is validated before it reaches `git diff`.

## Know the limits

- The demo store is synthetic. A clean demo run says the checks work, not that your store is fine.
- Release risk is a transparent heuristic, not a trained model. The weights, per-component failure
  rates, coverage and daily-revenue numbers in `demo.toml` are illustrative. Calibrate them against
  your own incident history before using the output to gate a release.
- Peak readiness is a lightweight probe from one machine. It does not replace k6, Gatling or a
  proper capacity test.
- The agent is a deterministic harness, not an autonomous LLM. The only LLM use is the optional
  rubric judge (`pip install -e .[llm]`, `judge = "anthropic"`). That path is **not tested against
  the live API** in this repo. Check the model name against current docs and override it with
  `RETAIL_QE_JUDGE_MODEL`.
- The browser journey is HTTP-level. The `JourneyDriver` protocol is the extension point for a
  Playwright driver; none is shipped.

## Layout

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Roadmap

Playwright journey driver. Adapters for common commerce platforms. Contract tests for agent
commerce protocols. k6 export for the peak probe. Calibration helper for release-risk weights.
