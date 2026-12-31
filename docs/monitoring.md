# Observatory — v1.3.0-rc.1 implementation candidate

## Start and inspect

1. Back up the SQLite database/attachment storage using the existing backup workflow. Test on an isolated copy.
2. Launch World normally, select a workspace with **Enable workspace history** on, then open **Observatory**.
3. Review runtime readiness (local CLI checks, not provider authentication), current session states, mission status, timeline and recent run duration.
4. To collect optional usage, enable collection and select retention (1–365 days). Saving settings or rates requires the local Owner credential. Nothing is sent to an external service.
5. Choose report time window, IANA timezone (e.g. Asia/Jakarta), grouping and optional mission ID. Select Apply. The report uses day boundaries in the selected timezone. Export the current page as JSON or CSV; the JSON page includes timeline and rate provenance.
6. Disable collection to keep (subject to retention) or delete records. Turning workspace history off removes usage and settings/rates for that workspace. Existing canonical mission records remain governed by prior history settings.

## Usage contract and capability matrix

| Adapter | Candidate source | Known limitations |
| --- | --- | --- |
| Claude Code | structured result usage | input/cache semantics are candidate mappings; exact provider/model/billing identity absent unless reported |
| Codex | structured turn.completed usage | cached tokens treated as a subset of input; no inferred billing mode |
| OpenCode | step finish explicit part tokens with ID | unknown input/cache semantics; no cost inferred for overlapping counters |
| Local-process SDK | explicit usage event with schemaVersion 1 | adapter author must supply truthful provenance and counter semantics |
| Interactive/legacy sessions | none | unknown, never zero |

No live provider CLI has been verified by this development run. Fixture evidence is not provider acceptance. There is no terminal-text estimation. Native subscription/quota/actual cost is unknown. Counts can be missing independently; grouped values are known subtotals with missing record counts, and coverage stays partial. Current observations show last event, not a verified heartbeat.

The SDK accepts a line before completion: `{"kind":"usage","id":"usage-1","usage":{"schemaVersion":1,"counterScope":"run","counterId":"generation-1","aggregation":"cumulative","sequence":0,"tokens":{"input":12,"output":3}}}`. Counts must be nonnegative bounded integers or null. Scope must be run, request or session. Use a distinct counter ID for a reset/generation, monotonically increasing sequence for corrections; a cumulative group chooses latest unique sequence, conflicting or mixed modes are marked unknown. Replayed stable IDs are ignored. A session counter is unattributed. Local processes remain pinned and sandboxed; the optional event does not grant authority. The offline role probe must still produce the original probe message and completion only.

## Cost methodology

Rate cards are immutable, owner-entered revisions. Set exact reported provider/model, currency, UTC effective interval, per-million-token prices and API or API-equivalent mode. API rates apply only to reported API billing mode; comparison rates are explicitly labeled. Rate selection happens on capture and the chosen revision is preserved. Older records are not automatically repriced. Verified input/cache semantics determine uncached input. Reasoning is not separately billed. Unknown counters/rates yield partial or unknown estimates. Currencies and comparison modes are never combined. No taxes, subscription charges, credits, discounts or actual billing reconciliation.

## Persistence and limitations

Usage tables are additive to schema 2, initialized on open without changing core mission schema version. The local report projects bounded records, up to 100,000, then paginates details; canonical events are read without prompt or report bodies. No external telemetry. Usage capture failures cannot be allowed to affect dispatch; original usage records need backup and cannot be reconstructed from deleted data. CSV escapes formula-leading data; both exports intentionally omit prompts, paths, raw tool output and credentials.

Known gaps before stable v1.3.0: a persistent cursor/incremental projection and measured 100k-event load acceptance; more exact run coverage across legacy/worker sessions, scope/reset semantics and timing across retries; broader filter/export drill-down (CSV currently covers usage only); explicit rate recalculation, budget alerts, and automatic retention cleanup while the dashboard is closed; native provider and full macOS browser/accessibility acceptance. Do not tag stable. See the proposed requirements for complete acceptance criteria.
