# OnePiece World — v1.3.0 Requirements
## Observability, Runtime Monitoring, Usage & Cost Reporting

| Field | Value |
| --- | --- |
| Status | Proposed implementation specification |
| Target version | v1.3.0 |
| Prerequisite | Accepted v1.2.0 adapter registry, normalized events and handover |
| Suggested branch | `feature/observability-and-usage` from `develop` |

## 1. Objective

Make multi-agent development observable from OnePiece World. Give the owner a reliable view of mission progress, runtime health, agent activity, token usage and estimated costs, with enough context to diagnose failures and bottlenecks.

All analytics are local by default and derived from canonical orchestration events or explicit provider/runtime usage metadata. Avoid equating subscription consumption, token counts, market prices and actual billed amounts. Unknown data must be reported as unknown, not zero.

## 2. Scope and priorities

### MUST

- Runtime health, session/run status, last event and actionable errors.
- Mission timeline and agent activity, linked to assignments, reviews, approvals and Captain handovers.
- Normalized usage ingestion with provenance, deduplication and availability flags.
- Token/request metrics by workspace, mission, member, runtime, model and date where attribution exists.
- Versioned user-configurable rate cards and clearly labeled cost estimates, with partial/unknown states.
- Local monitoring dashboard, filtering, privacy controls and audit-safe exports.
- Preserve responsive world/UI, local storage, security, role boundaries and prior releases.

### SHOULD

- Owner-configured usage/cost warning thresholds; optional task-boundary pause requiring review.
- Runtime diagnostic summaries and mission timing breakdowns.
- Budget alerts in Command Deck or Captain's Call without confusing them with actual approval states.

### Out of scope

Provider billing reconciliation, payment/account management, automatic plan changes, scraping private dashboards, purchasing credits, mandatory telemetry, remote monitoring server, guaranteed real-time hard spending caps, multi-currency conversion, arbitrary vendor usage estimation from terminal text, auto-killing runs based on cost, world redesign.

## 3. Architecture

```mermaid
flowchart LR
    R[Runtime adapters] --> E[Normalized event store]
    O[Orchestration and handover] --> E
    E --> M[Metrics projection and usage ingestion]
    M --> S[(Local metrics and usage records)]
    P[Versioned local rate cards] --> C[Cost estimation]
    S --> C
    S --> A[Monitoring API]
    C --> A
    A --> D[Dashboard / Mission timeline]
    A --> X[CSV / JSON export]
```

Use a local projection/read model rather than reading terminal text for every dashboard refresh. Preserve event identity and projection cursor; support idempotent replay after restart. Keep analytics optional/bounded; failure to compute metrics must not cause mission dispatch or approval to fail. Do not create new scheduling authority in the monitoring layer.

## 4. Functional requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| R13-01 | Show readiness, current runtime/model, active runs, last event and provider errors. | Missing executable, stale/unavailable connection and actual run failure are distinguishable. |
| R13-02 | Show mission and task timeline, retries, reviews, approvals, dependencies and Captain handovers. | Timeline matches canonical events and displays responsible agent/runtime. |
| R13-03 | Measure queue time, run duration, review wait and approval wait where timestamps permit. | Known fixture produces exact durations; missing timestamps reported unknown. |
| R13-04 | Ingest explicit usage metadata through a versioned adapter contract. | Fixtures for Claude/Codex/OpenCode and reference adapter; unavailable fields remain null. |
| R13-05 | Deduplicate cumulative/delta usage events and support corrections. | Replaying or reconnecting cannot double-count a run. |
| R13-06 | Aggregate usage by workspace, mission, member, runtime, model and time window. | Group totals reconcile for known records; unattributed amounts kept separate. |
| R13-07 | Configure versioned rate cards and estimate costs transparently. | Rate selection, units, rounding, currency, component rules and missing prices tested. |
| R13-08 | Show known/partial/unknown usage and estimated cost separately from actual billed cost. | No rate or unsupported subscription produces no fabricated spend. |
| R13-09 | Expose local summary dashboard with filters, drill-down and accessible tables. | User can inspect one task/agent and trace totals to records. |
| R13-10 | Export scoped usage/timeline data as CSV or JSON. | Export respects filters, consent, timezone and redaction; no spreadsheet formula injection. |
| R13-11 | Configure retention and opt-in/opt-out for optional analytics. | Disable stops optional capture, existing records handled by explicit owner selection. |
| R13-12 | Surface projection health and recover from analytics failures. | Restart/backfill rebuilds metrics without duplicate usage or blocking orchestration. |

## 5. Runtime health and mission timeline

### 5.1 Health model

Distinguish runtime readiness from individual run state. Suggested statuses: ready, unavailable, auth-required (when known), incompatible, degraded and unknown. Do not infer a dead runtime solely from quiet output. Use bounded, non-billable probes where possible, and distinguish last observed event from verified heartbeat.

Display runtime/version, configured vs resolved model (when reported), workspace, agent, session/run IDs, last update, error category and recovery guidance. Never display tokens, credentials or unrestricted raw logs.

### 5.2 Timeline and metrics

Include owner request, task dispatch, run start/end, status transitions, tool activity summaries, review/accept/reject, retry/cancel, approval request/decision and Captain handover. Do not expose private reasoning or hidden provider data.

Calculate metrics from canonical timestamps:
- Queue time: dispatch-ready to actual run start.
- Run time: start to terminal state (elapsed wall duration, not model compute time).
- Review wait: result ready to accepted/rejected.
- Approval wait: approval requested to resolved; open wait shown separately.
- Mission elapsed: registered owner request to mission completion/current time, with incomplete missions clearly labeled.
- Attempts/revisions, failed and canceled runs, and completed/accepted tasks.

Use UTC internally and explicit selected local timezone for presentation and reporting. Avoid summing overlapping task durations as mission elapsed; display parallel work correctly. Unknown durations and legacy sessions without required events remain unknown.

## 6. Usage collection and accounting

### 6.1 Normalized usage record

```json
{
  "schemaVersion": 1,
  "usageId": "stable-usage-id",
  "sourceEventId": "event-id",
  "workspaceId": "office",
  "missionId": "mission-id",
  "taskId": "task-id",
  "memberId": "1",
  "sessionId": "session-id",
  "runId": "run-id",
  "runtime": "codex",
  "provider": null,
  "model": null,
  "observedAt": "2026-12-31T00:00:00Z",
  "aggregation": "delta",
  "counterScope": "run",
  "tokens": {
    "input": null,
    "output": null,
    "cachedInput": null,
    "cacheWrite": null,
    "reasoning": null,
    "total": null
  },
  "requestCount": null,
  "source": "runtime_reported",
  "completeness": "partial",
  "rateCardId": null
}
```

Illustrative envelope: finalize event and usage schema with v1.2.0 adapters. Use nullable nonnegative counts, source/provenance and explicit counter scope (run/session/request as supported). Record provider/model only when reported or explicitly confirmed; do not infer model from agent role or provider from CLI name. Distinguish runtime-reported, user-imported (if supported) and unknown data. Native billing totals, if available in a future verified integration, must be stored separately and attributed with source.

### 6.2 Deduplication and normalization

- Use stable event/source counter identities plus scope and cursor; persist projection watermark transactionally with updates.
- Convert cumulative samples into nonnegative increments within their documented counter scope and generation; do not add a final cumulative total to already-ingested deltas. Handle resets, out-of-order events, duplicates and corrections explicitly. Flag inconsistent samples rather than guessing.
- Keep semantic definitions of cache and reasoning counts per provider/model. Some are subsets of input/output, not additional tokens; avoid double counting. If semantics cannot be verified, leave affected totals/cost unknown.
- Count retries and failed attempts when usage is actually reported; do not invent zero usage for aborted runs. Shared or session-level values that cannot be safely attributed remain in an unattributed group; do not proportionally allocate by guess.
- Do not estimate provider-billed tokens from visible character count, stderr, terminal transcript or hidden reasoning. Optional local token estimates (if later added) must be separately labeled and not used for cost claims.
- Support unknown, partial and complete coverage per metric. Completeness depends on applicable counters and all relevant runs; aggregate known subtotal plus missing run count. Never silently drop unsupported runtimes from the coverage denominator.

## 7. Cost estimation and budget UX

### 7.1 Rate cards

Maintain local versioned rates by provider, exact model identifier, effective-from/to time, applicable billing mode, currency, unit and token category. Suggested unit is currency per 1,000,000 tokens. Require provenance (user-entered or verified rate source), timestamp and revision ID. Do not ship guessed or stale vendor pricing as current. Do not use a rate card for subscription or unknown billing mode unless the user explicitly selects a clearly labeled API-equivalent comparison. Subscription cost is not a per-token charge.

Rates may include uncached input, cached input, cache creation, output or other documented billable components. Select the correct version for the usage time; store chosen rate revision with estimate. Rate changes must not silently rewrite historical estimates. Allow explicit recalculation with audit and clear display.

### 7.2 Calculation example

Illustrative fictional USD rates only (not real provider prices):

| Component | Billable tokens | USD per million | Estimated USD |
| --- | ---: | ---: | ---: |
| Uncached input | 100,000 | 2.00 | 0.20 |
| Cached input | 50,000 | 0.50 | 0.025 |
| Output | 20,000 | 8.00 | 0.16 |
| Total | 170,000 | — | 0.385 |

Formula: sum of mutually exclusive billable component counts multiplied by their respective rate divided by 1,000,000. Here total estimate is USD 0.385 (display rounding may show USD 0.39). Use Decimal or integer fixed-point arithmetic; round totals only for display. If input counts include cached tokens, subtract verified cached subset before pricing uncached input. Do not separately charge reasoning already included in billed output or any other overlapping counter. If required components/rates are missing, show known subtotal plus missing components, or unknown when a subtotal cannot be safely computed.

Keep currency-specific totals separate; do not sum currencies numerically. Distinguish zero from missing rate or unknown usage. Clearly label estimates as not an invoice, excluding taxes, subscription fees, credits and discounts unless explicitly documented and accounted for.

### 7.3 Optional budget warnings (SHOULD)

Let owner set a workspace or mission threshold in a single currency. Show percentage only if meaningful and identify partial coverage. Emit one alert per threshold crossing (e.g. 80%, 100%); deduplicate on replay. Optional pause applies only before further managed dispatch and requires explicit owner instruction/configuration. Do not terminate an active runtime, approve spending or promise a hard cap: reporting can be delayed and some providers may never report usage. Budget status must not replace permission/approval controls.

## 8. Dashboard UX and data export

### 8.1 Dashboard sections

- Overview: active/running/blocked tasks, mission progress, estimated spend, reported tokens and coverage.
- Runtime health: readiness, model, adapter version, latest error, current runs and last observed heartbeat/event.
- Usage: selectable date range and grouped table/chart by workspace, mission, agent, runtime or model; input/output/cache categories only when data semantics are comparable.
- Timeline: chronological mission events with task and approval links and runtime handover boundaries.
- Cost configuration: versioned rate card editor, billing-mode label, data provenance and warnings.
- Detail view: original recorded usage, source identity, run attribution, rate applied and missing fields.

Use existing design language and navigation. Do not replace the world canvas or chat. Non-color status indicators, keyboard navigation, reduced motion and accessible tables must remain available. Use sensible defaults, empty states and clear unknown/partial indicators. Chart axes and export headers include unit/currency/timezone. Dashboard should not claim current runtime state when last observation is stale.

### 8.2 Export

Provide user-triggered CSV and JSON export of current authorized filters, with schema version, export timestamp, timezone, units, currency, coverage and rate-card provenance. Escape CSV formula-leading cells and sanitize filenames. Exclude prompt bodies, attachments, raw tool results, environment variables, auth secrets and sensitive paths by default. Export must not bypass workspace scope/history consent. Do not upload or share automatically.

## 9. Security, persistence and performance

- Preserve all v1.1.0/v1.2.0 execution, authorization, approval and Captain fencing checks. Monitoring never grants authority or invokes provider actions.
- Local-only metrics by default. Respect existing history persistence settings and add explicit optional-analytics consent/retention controls. Separate mission-critical records from deletable analytics; deleting metrics must not corrupt mission history or approvals. Do not reconstruct deleted opt-out analytics by background replay.
- Add versioned SQLite tables/indices for usage, rates and projections or equivalent additive schema. Use transactions, bounded retention, cursor pagination, bounded batch aggregation and responsive incremental UI updates. Avoid duplicate projections on retry.
- Suggested test target (measure on documented local reference hardware): for 10 active agents and 100,000 synthetic events, paginated dashboard summary p95 under 1 second after projection, without starving managed runs. Treat as engineering acceptance target, not an existing performance claim.
- Redact errors and protect local exports. Treat adapter usage fields as untrusted, bounded input; reject negative, nonfinite or excessively large counts, timestamps or rates as appropriate.
- Keep local backup/restore procedures. Explicitly document which metrics may be rebuilt and which original usage records require backup. Migrate from v1.2.0 without deleting conversations, tasks or handover history.

## 10. Implementation phases

| Phase | Work | Exit gate |
| --- | --- | --- |
| 1 | Event/health audit, usage semantics and versioned data contract | Fixtures and compatibility matrix defined |
| 2 | Usage ingestion, projections, deduplication and diagnostics | Retry/replay/unknown data tests pass |
| 3 | Rate card management, estimates and optional budget warnings | Decimal calculations and provenance verified |
| 4 | Dashboard, timeline, filters and export | Browser and accessibility checks pass |
| 5 | Real runtime usage verification, migration, load and security tests | Mandatory release acceptance met |

## 11. Testing and release acceptance

- [ ] Full previous-release backend, frontend, browser, security and orchestration regression suites pass.
- [ ] Test mixed runtimes, parallel tasks, retries, handovers, approvals, stale health and restart/replay.
- [ ] Exercise provider-reported usage from each available supported CLI in a disposable, owner-approved real run. Record versions, available fields, model/plan limitations and evidence. Where no usage is exposed, demonstrate explicit unknown behavior; never claim provider usage support without evidence.
- [ ] Deterministic fixtures verify deltas/cumulative counters, duplicate events, counter reset, out-of-order samples, missing fields, provider/model identity, retries, attribution and completeness.
- [ ] Rate tests cover fictional example, cached subset, reasoning subset, missing rates, zero, rounding, version changes and separate currencies. Optional budget warning tests cover partial data and duplicate alerts.
- [ ] Dashboard totals reconcile to detailed records/export; verify timeframe/timezone filtering, missing/partial indicators, CSV escaping, accessibility and pagination.
- [ ] Verify opt-out, retention, redaction, cross-workspace isolation, malformed input and no outbound telemetry.
- [ ] Verify load target on documented machine and report actual measurements; analytics failure cannot prevent dispatch/approval.
- [ ] Upgrade representative v1.2.0 DB copy, verify historical data, restart projection and restore backup.
- [ ] Update README, CHANGELOG, version identifiers, monitoring guide, usage/cost methodology, capability matrix and known limitations.

Do not tag v1.3.0 until mandatory tests pass. Real provider usage limitations are acceptable if accurately documented and represented as unknown; fabricated cost or misleading billing claims are not.
