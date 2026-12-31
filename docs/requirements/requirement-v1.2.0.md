# OnePiece World — v1.2.0 Requirements
## Extensible Runtime Integration & Captain Handover

| Field | Value |
| --- | --- |
| Status | Proposed implementation specification |
| Target version | v1.2.0 |
| Prerequisite | Accepted v1.1.0 runtime abstraction, shared tools and durable state |
| Suggested branch | `feature/extensible-runtimes` from `develop` |
| Next release | v1.3.0 — Observability, usage and cost reporting |

## 1. Objective

Turn the runtime adapter architecture from v1.1.0 into an extensible integration framework. Provide a documented way to add compatible AI agents without modifying the orchestration core, and allow the owner to transfer Captain authority between eligible agents safely while preserving mission continuity.

The project must remain local-first, with an explicit compatibility boundary: **any compatible agent can serve as Captain or Crew**, not every arbitrary CLI automatically qualifies.

## 2. Scope and priorities

### MUST

- Versioned adapter SDK/contract and registry extension mechanism.
- Trusted local custom adapter onboarding, validation, diagnostics and disable/unregister controls.
- Capability-based eligibility for Captain and Crew, without hard-coded runtime name allowlists (except explicit owner policy).
- Canonical mission context export/import to a new Captain session.
- Owner-controlled Captain handover with single-authority fencing, durable transition records, recovery and audit.
- Preserve existing sessions, in-flight workers, approvals, task results, dependencies and rich dialogue during transfer.

### SHOULD

- Demonstrate one additional real compatible runtime beyond the initial three, if enforceable and verified; otherwise ship a documented working reference adapter plus a recorded real-runtime feasibility gap.
- Provide read-only runtime health/status view and safe onboarding wizard.
- Support a versioned external adapter process transport where it genuinely reduces coupling.

### Out of scope

Automatic installation or execution of arbitrary downloaded code, public plugin marketplace, unsigned remote plugins, remote agents/hosting, multi-owner tenancy, autonomous Captain failover, copying opaque native session histories between providers, usage/cost dashboards (v1.3.0), world artwork redesign.

## 3. Target architecture

```mermaid
flowchart LR
    UI[Owner settings and handover UI] --> OR[Orchestration engine]
    OR --> REG[Versioned adapter registry]
    REG --> B[Built-in adapters]
    REG --> X[Trusted local custom adapters]
    OR --> H[Handover coordinator]
    H --> S[(Canonical mission state and audit)]
    H --> A[Old Captain]
    H --> N[New Captain]
    OR --> W[Existing Crew runs]
```

The registry is an extension point, not a replacement for permission enforcement. The core owns authority, task assignment, scheduling and policy. Adapters translate runtime behavior only. A custom adapter has no right to mutate the database directly or grant itself additional privileges.

## 4. Extensible runtime integration

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| R12-01 | Publish versioned runtime contract, manifest schema, compatibility rules and adapter author guide. | A developer implements the reference adapter from the guide without core edits. |
| R12-02 | Implement trusted local runtime registration, discovery, validation and disable/remove. | Missing, duplicate, incompatible or malformed manifests are rejected with reasons. |
| R12-03 | Validate capabilities through contract/probe results and enforce policy. | Claiming Captain capability without actual integration cannot grant access. |
| R12-04 | Support custom configuration and model selection without storing provider secrets in plaintext. | Secrets omitted from manifest, UI logs, context and export. |
| R12-05 | Support lifecycle, structured events and shared tools through versioned contracts. | Custom runtime passes applicable v1.1.0 contract tests. |
| R12-06 | Keep existing built-in adapters backward compatible and independently testable. | Claude, Codex and OpenCode remain usable with no config rewrite. |
| R12-07 | Handle runtime removal, crash, protocol mismatch and unavailable binary safely. | Active missions are not orphaned; disable is blocked or deferred until safe. |

### 4.1 Manifest example

```json
{
  "manifestVersion": 1,
  "adapterApiVersion": "1.0",
  "id": "example-agent",
  "displayName": "Example Agent",
  "adapterVersion": "0.1.0",
  "transport": "local-process",
  "executable": "/absolute/path/to/trusted-adapter",
  "arguments": [],
  "declaredCapabilities": {
    "toolCalling": true,
    "scopedPermissions": true,
    "structuredEvents": true,
    "cancellation": true,
    "sessionResume": false,
    "usageReporting": false
  }
}
```

Illustrative schema: finalize in Phase 1. Use an allowlisted trusted directory or explicitly owner-selected executable and immutable identity/version metadata. Store argument vectors, never shell snippets. Validate paths, arguments, schema size and version; prevent name collision with built-ins. No auto-loading from the configured project directory or uploaded SKILL.md.

Declared capabilities are hints only. Runtime readiness and eligible roles must use verified capabilities plus workspace policy. Document the compatible core/adapter version range and deprecation process. If external-process integration is implemented, use a bounded, versioned protocol (e.g. local stdio JSON messages), correlated request IDs, timeouts, strict schemas and isolated failure handling.

### 4.2 Adapter SDK deliverables

- Minimal reference adapter using deterministic fake-agent output and shared tools.
- Adapter contract fixtures for normal results, errors, cancellation, partial/duplicate events, unavailable usage, invalid permissions and restart.
- Developer guide describing registration, configuration, runtime session behavior, tool transport, security boundary, tests and diagnostics.
- Document the compatibility matrix with tested versions and roles. An example/fake adapter is not proof of support for a production provider.

## 5. Captain handover

### 5.1 Functional requirements

| ID | Requirement | Acceptance evidence |
| --- | --- | --- |
| R12-08 | Let owner select a new eligible Captain runtime/member for an existing mission. | UI blocks incompatible or unavailable target with reason. |
| R12-09 | Preflight, confirm and persist a handover transaction. | Target capability, workspace permission and current mission/authority checked before switch. |
| R12-10 | Generate a bounded, versioned canonical context snapshot. | New Captain sees owner requirements, plan, tasks, results, reviews and pending decisions. |
| R12-11 | Fence old Captain from all mutating tools after authority transfer. | Late old-session tool call is rejected, including after restart. |
| R12-12 | Preserve running workers and dependency gates. | No duplicate assignments, no implicit acceptance and no re-execution of completed tasks. |
| R12-13 | Recover failed, canceled or interrupted transfers safely. | At most one Captain with authority at every observable point. |
| R12-14 | Record handover history and expose active Captain identity in all relevant screens. | Mission, dialogue, approval queue and audit records identify source/target. |
| R12-15 | Preserve original conversation history and start a separate target runtime session. | Owner can read both histories; new session contains canonical context, not fabricated native history. |

### 5.2 Handover workflow

```mermaid
flowchart TD
    A[Owner selects target Captain] --> B[Preflight eligibility and mission]
    B --> C[Explicit owner confirmation]
    C --> D[Freeze old Captain mutations and reconcile in-flight calls]
    D --> E[Persist context snapshot and transition]
    E --> F[Start target in read-only preparation mode]
    F --> G{Target acknowledges context?}
    G -->|Yes| H[Atomic authority switch and epoch increment]
    H --> I[Resume mission; old Captain fenced]
    G -->|No| J[Record failure; restore old authority if safe or remain paused]
```

1. Request handover with mission ID, current Captain, desired target and expected authority epoch.
2. Preflight target availability, permissions, tool integration and context budget. Show owner what will transfer, costs/limitations if known, and any pending work. Require explicit owner confirmation.
3. Freeze **new Captain mutations** and reconcile outstanding tool calls to known outcomes. Existing workers may continue reporting. Unknown side effects block the switch until reconciled.
4. Capture snapshot plus durable event high-water mark. Start target in read-only preparation mode; it must acknowledge the mission and snapshot identity.
5. Replay or re-read events after the snapshot cursor and revalidate task/approval state. Commit active Captain identity and increment authority epoch within a transaction; every mutating Captain call checks the epoch and session identity atomically with its state change.
6. After switch, target can delegate, review and finish; old Captain can be retained for history but cannot mutate the mission. Never depend only on terminating the old process to revoke authority.
7. On failure before switch, revoke provisional target and restore old authority only after reconciliation and validation; otherwise pause for owner. After switch, recovery is a new owner-approved handover, not automatic rollback of authority.

Concurrent requests, server crashes, target startup failure and duplicate callbacks must be recoverable. Persist transitions with idempotency keys and expected version checks. If state is ambiguous, remain paused rather than enabling two Captains.

### 5.3 Canonical context snapshot

```json
{
  "schemaVersion": 1,
  "snapshotId": "snapshot-id",
  "missionId": "mission-id",
  "workspaceId": "office",
  "sourceCaptainSessionId": "old-session",
  "authorityEpoch": 3,
  "eventCursor": 120,
  "ownerRequest": {"id": "request-id", "requirements": "Original scope"},
  "plan": [],
  "tasks": [],
  "dependencies": [],
  "reviews": [],
  "pendingApprovals": [],
  "decisions": [],
  "artifactReferences": [],
  "summary": "Context summary with source references"
}
```

Illustrative only; align with v1.1.0 canonical state. Include task owner, runtime, attempt, checkout, status, result/review references, test evidence, known blockers, policy constraints and current approval validity. Canonical records are authoritative; summaries are non-authoritative data. Keep original owner instructions verbatim when possible. For large context, send bounded summary plus scoped retrieval tools for full records; make omissions explicit. Never include authentication tokens, private adapter credentials or protected internal reasoning. Existing history consent and workspace scope remain in effect.

### 5.4 Authority and approval semantics

- Exactly one active Captain authority per mission, not necessarily one process. During handover, zero active mutation authorities is valid.
- Session identity and authority epoch must be validated by backend on every mutation, including review, dispatch and finish.
- Pending approvals remain visible and unresolved. Revalidate approvals against action, task, checkout, scope and expiry; approvals tied to the old session/authority must be invalidated or requested again unless their policy explicitly permits transfer.
- Handover itself never implies approval of a code change or Git operation. Existing worker permissions remain unchanged unless separately confirmed.
- No cross-workspace handover in this release. No autonomous failover or automatic role escalation.

## 6. UX requirements

- Runtime settings: list built-in/custom runtime, installed/version state, eligible roles, capability status, model configuration and actionable validation errors.
- Add/validate/disable custom adapter with explicit trust confirmation; show executable path and declared permissions. Custom adapter code is trusted local code with account-level risk unless isolated.
- Captain handover action available in Mission Board or Captain dialogue; show current and target Captain/runtime, active worker count, pending approvals, and whether mission can transfer.
- Confirmation, progress and failure messages are durable and accessible. A blocked mission offers retry/reconcile/cancel as permitted; never claim success before authority changes.
- Preserve current rich dialogue, minimized/game-mode controls and animations. Update the authoritative Captain label without replacing the user's existing artwork or layout.

## 7. Security, migration and resilience

- Keep loopback-only service and execution OFF by default. No remote plugin downloads or hidden commands. Treat manifests, adapter protocol output, context snapshots and SKILL.md as untrusted input.
- Maintain v1.1.0 enforceable role/project permissions, scoped tool identities, workspace isolation, explicit owner approvals and redacted diagnostics.
- Local extension does not automatically sandbox malicious code; clearly communicate this trust boundary, and do not grant managed Captain eligibility when permissions cannot be enforced.
- Bound event/message sizes, timeouts, restart attempts and process resource use where feasible; do not allow failed adapters to freeze the UI.
- Version SQLite migrations for adapter registry and handover records; additive where feasible. Preserve existing active mission authority on upgrade and initialize epoch consistently. Backup, verify restored copy and document downgrade via compatible backup, not destructive schema reversal.
- Preserve v1.1.0 event schemas and API behavior; version extensions explicitly. Retain all normalized events needed for task history; v1.3.0 consumes them for analytics.

## 8. Implementation phases

| Phase | Work | Exit gate |
| --- | --- | --- |
| 1 | Registry extension contract, manifest, threat model and SDK | Contract fixtures pass |
| 2 | Local registration, eligibility, diagnostics and UI | Reference adapter works without core changes |
| 3 | Durable handover transaction, authority fencing and context | Concurrency and restart tests pass |
| 4 | Handover UX, cross-runtime mission continuity | Owner-approved real handover passes |
| 5 | Compatibility matrix, migration and documentation | Mandatory release acceptance met |

## 9. Testing and release acceptance

- [ ] All v1.1.0 unit, browser, security and relevant runtime regression tests pass.
- [ ] Add a reference custom adapter as both Captain and Crew without editing orchestration engine source.
- [ ] Reject duplicate runtime IDs, unsupported protocol versions, malicious paths, oversized/malformed output, unavailable binaries and unsafe capabilities.
- [ ] Real handover scenario on disposable repo: Claude -> Codex while workers are running; Codex reads prior results and completes remaining review and reporting. Exercise OpenCode as handover source or destination in a second real mission.
- [ ] Test old Captain mutations before/during/after switch, late events, two concurrent transfers, approval invalidation, target errors and crashes at each durable stage.
- [ ] Verify new Captain sees exact mission/task identity, pending approvals, test results and decisions; no duplicated assignments or unauthorized commit/push.
- [ ] Verify restart recovery, cancellation, large context truncation markers, privacy/redaction, history integrity and workspace isolation.
- [ ] Migrate a representative v1.1.0 database copy and verify backup restore.
- [ ] README, CHANGELOG, version constants, SDK docs, compatibility matrix and user handover guide updated with tested versions, evidence and limitations.

Do not claim arbitrary agent support. Advertise verified integrations and a documented compatibility contract. Release via RC if mandatory handover or security gates are not met.
