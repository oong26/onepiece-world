# OnePiece World — v1.1.0 Requirements

## Runtime-Agnostic Captain & Crew Orchestration

| Field            | Value                                                                |
| ---------------- | -------------------------------------------------------------------- |
| Status           | Proposed implementation specification                                |
| Target version   | v1.1.0                                                               |
| Baseline         | v1.0.0 (verify against the actual release tag before implementation) |
| Suggested branch | `feature/multi-runtime-orchestration` from `develop`             |
| Next release     | v1.2.0 — Extensible runtimes and Captain handover                   |

## 1. Background and objective

OnePiece World is a local-first, multi-agent orchestration platform using Python, SQLite, a browser-based world and dialogue UI, and Herdr-backed runtime sessions. In the preceding README, Claude Code is the only managed Captain runtime; Codex and OpenCode are registered workers. Some workspaces have a hard-coded Claude-only restriction. Rich dialogue currently relies partly on recovering text from terminal screens.

The goal is to separate **agent role** from **runtime/provider** so that any compatible AI agent can act as Captain or Crew. The first release must demonstrate this with Claude Code, Codex and OpenCode, while preserving existing orchestration guarantees.

The precise implementation, file names, CLI versions and capabilities must be verified against the checked-out v1.0.0 code. Examples below describe target contracts, not existing APIs.

## 2. Scope and priorities

### MUST (release blockers)

- Runtime adapter abstraction and explicit capability negotiation.
- Managed Captain support for Claude Code, Codex and OpenCode, subject to verified runtime requirements and safe execution.
- Mixed-runtime workspaces and role-independent runtime/model configuration.
- Shared Captain tools, durable mission state, permission enforcement and explicit owner approvals.
- Reliable normalized dialogue events for managed runs where native structured events exist; honest fallback otherwise.
- Migration, compatibility, regression and real-runtime acceptance tests.

### SHOULD

- Discover models where the runtime exposes an appropriate supported interface; otherwise accept validated manual model configuration.
- Display runtime availability, capability and authentication diagnostics without exposing credentials.
- Reconnect to an existing run where supported.

### Out of scope

Third-party adapter installation, cross-runtime Captain handover during an active mission (v1.2.0); cost dashboards and billing analytics (v1.3.0); remote/multi-user hosting; automatic commits, pushes or deployments; redesign of the ship, sprites or animation.

## 3. Architecture

```mermaid
flowchart TD
    O[Owner / World UI] --> API[Local HTTP API]
    API --> OR[Orchestration engine]
    OR --> P[Policy and approval engine]
    OR --> S[(SQLite mission and event store)]
    OR --> T[Shared Captain tools]
    T --> OR
    OR --> R[Runtime registry]
    R --> C[Claude adapter]
    R --> X[Codex adapter]
    R --> Q[OpenCode adapter]
    C --> H[Runtime execution / Herdr where appropriate]
    X --> H
    Q --> H
    H --> E[Normalized events]
    E --> OR
```

- The core owns role assignment, scheduling, dependencies, results and authorization.
- An adapter owns provider-specific invocation, session lifecycle, tool transport and event translation.
- A registry resolves adapters by stable runtime ID. No provider-specific branching in business logic.
- Keep Herdr for live terminal integration where applicable; structured adapters may use other existing supported execution paths. Do not introduce a second independent mission scheduler.
- Preserve the current local Python/SQLite/native JS workflow and existing CLI flags. Any dependency change requires justification and documentation.

### 3.1 Proposed adapter contract

```python
class RuntimeAdapter(Protocol):
    def probe(self, config) -> RuntimeCapabilities: ...
    def start(self, request: RunRequest) -> RunHandle: ...
    def send(self, handle: RunHandle, message: Message) -> None: ...
    def events(self, handle: RunHandle, after_cursor=None): ...
    def cancel(self, handle: RunHandle) -> None: ...
    def close(self, handle: RunHandle) -> None: ...
```

Optional resume and model discovery operations must be explicitly advertised. Adapter errors must be normalized (missing executable, unsupported version, auth required, model unavailable, permission denied, transient failure, unknown delivery, cancellation, malformed output). Use typed contracts or equivalent interfaces and test doubles. Never retry an uncertain side-effecting delivery automatically.

### 3.2 Capability model

Separate installed, configured, authenticated (or unknown), version compatibility, integration capability and policy eligibility. Suggested capabilities: structured output, tool calling/transport, scoped permissions, cancellation, session resume, model discovery, native event cursor, usage reporting. Unknown is not equivalent to supported. Probe safely without executing arbitrary project code or making a billable call without approval.

For Managed Captain eligibility require the tested shared-tool integration, role enforcement and reliable observable execution. A runtime may be eligible as a worker but not as a Captain; explain why. MCP is a preferred integration path, not a mandatory provider feature if an equivalent authenticated and policy-enforced tool bridge is implemented.

## 4. Functional requirements

| ID     | Requirement                                                                                                         | Acceptance evidence                                                                              |
| ------ | ------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| R11-01 | Introduce registry and common adapter contract for all existing runtimes.                                           | Fake fourth adapter registers without changing orchestration code.                               |
| R11-02 | Configure role, runtime, model and instructions independently per member and workspace. Preserve optional SKILL.md. | Captain can use any eligible runtime; switching saved config does not replace an active session. |
| R11-03 | Implement Managed Captain integration for Claude, Codex and OpenCode.                                               | Each executes the same real mission acceptance scenario with shared tools.                       |
| R11-04 | Remove hard-coded Office Claude-only restriction; continue honoring explicit user workspace policies.               | Mixed-runtime Office workspace works; explicit allow/deny policy still enforced.                 |
| R11-05 | Keep existing worker behavior, scoped execution and scheduling.                                                     | All pairings of supported Captain and worker runtimes pass contract tests.                       |
| R11-06 | Expose shared tools with stable schemas and authorization.                                                          | Unauthorized calls rejected at dispatcher; duplicate calls do not repeat side effects.           |
| R11-07 | Persist owner requests, missions, results, dependencies, reviews and approvals using canonical IDs.                 | Restart restores mission without silently dispatching twice.                                     |
| R11-08 | Normalize dialogue and runtime lifecycle events.                                                                    | No duplicated structured messages on reconnect; full supported assistant turns survive reload.   |
| R11-09 | Support explicit cancellation and failure recovery.                                                                 | Provider failure is visible; uncertain delivery requires owner reconciliation.                   |
| R11-10 | Show runtime readiness, model, eligibility and reasons in Crew setup, diagnostics and active sessions.              | Missing CLI/auth/capability and disabled execution produce actionable states.                    |
| R11-11 | Keep existing Captain's Call, Mission Board, Shipyard, Game Mode, chat panel, upload and file preview.              | Existing UI/regression suite remains green; no artwork or animation changes required.            |

### 4.1 Configuration example

```json
{
  "workspaceId": "office",
  "members": [
    {"memberId": "0", "role": "captain", "runtime": "codex", "model": null},
    {"memberId": "1", "role": "architect", "runtime": "claude", "model": null},
    {"memberId": "2", "role": "backend", "runtime": "opencode", "model": null}
  ],
  "persistHistory": true
}
```

Illustrative IDs only; use current persisted IDs and map legacy values rather than renaming them arbitrarily. Null model means runtime default. Maintain one active managed Captain authority per mission. Configuration changes apply to new sessions; active mission reassignment waits for v1.2.0.

### 4.2 Shared orchestration tools

Map current dispatcher operations to these semantic actions. Preserve existing external tool names or provide backward-compatible aliases; do not create redundant tools solely to match the names in this document.

| Tool / action                            | Responsibility                                                              |
| ---------------------------------------- | --------------------------------------------------------------------------- |
| `list_crew`                            | Return authorized workspace workers, roles and availability.                |
| `assign_task`                          | Register task, target worker, requirements, dependencies and allowed scope. |
| `get_task_status`, `get_task_result` | Read canonical task state and result.                                       |
| `send_crew_message`                    | Send task-scoped guidance; never bypass the scheduler.                      |
| `accept_result`, `reject_result`     | Record review, unlock dependencies or request revision.                     |
| `request_owner_approval`               | Create explicit owner decision request.                                     |
| `finish_request`                       | Finish only when required work/reviews are resolved.                        |

Every mutating tool validates authenticated session identity, workspace, role, mission, task and applicable approval. Use idempotency keys and transactional state changes. Model-provided role or workspace claims are not trusted identity. The Captain plans, delegates, reviews and reports; direct project modifications are denied for the managed Captain role.

### 4.3 Mission lifecycle

Logical lifecycle (map to existing enums): created -> planning -> running -> reviewing -> completed. Waiting for approval, blocked, failed or canceled are explicit outcomes or intermediate states as appropriate. Dependencies must form an acyclic graph. Worker completion is not acceptance. A rejected result retains history and returns to bounded revision flow. Overlapping checkout writes must use existing serialization or explicit isolated worktrees. Preserve retry limits and ask the owner about unknown delivery.

Mission persistence must be enabled before accepting a managed owner request; provide a clear action in the UI when disabled. Do not quietly turn on history without consent. Raw terminal input is not a registered owner request.

### 4.4 Normalized runtime events

Proposed versioned envelope:

```json
{
  "schemaVersion": 1,
  "eventId": "unique-id",
  "workspaceId": "office",
  "missionId": "mission-id",
  "sessionId": "session-id",
  "runId": "run-id",
  "taskId": null,
  "runtime": "codex",
  "type": "assistant.message.completed",
  "sequence": 42,
  "occurredAt": "2026-12-31T00:00:00Z",
  "payload": {"messageId": "message-id", "text": "Task assigned."}
}
```

Event types cover assistant/user messages, deltas, tool calls/results, run status, approval requests/resolutions, errors and optional usage events. Persist complete messages using native structured output when available. Use stable IDs/cursors, deduplication, ordered replay and explicit completeness indicators. A terminal-derived excerpt must be marked as partial or best-effort; do not claim lossless history where native output is unavailable. Keep legacy dialogue intact, including code blocks, tables and file references. Sanitize rendered content.

## 5. Security and non-functional requirements

- Bind to loopback; execution remains OFF by default. `--enable-exec` is required for real execution.
- No automatic trust confirmation or commit/push/merge/deploy/destructive operations; approval is owner-controlled, specific to an action, auditable and expires or is invalidated when scope changes.
- Runtime adapters must establish enforceable Captain read-only project access and task-scoped worker permissions. Test native permissions or a real isolation boundary; a prompt, regex or MCP restriction alone is insufficient. If safe enforcement is not available, fail closed and report incompatibility. Local processes outside the managed runtime remain outside this guarantee.
- Validate resolved canonical paths, worktree boundaries and tool inputs, including traversal and symlink escapes. Never pass untrusted input into a shell string. Prevent role impersonation and cross-workspace data access.
- Skills, retrieved files, attachments, terminal output and task results are untrusted content, not policy overrides. Do not record secrets intentionally; redact credentials from diagnostics.
- Preserve responsive UI, reduced-motion settings, status-driven world animations and existing accessibility behavior. Streaming must batch updates and not block rendering.
- No external telemetry or mandatory provider API keys introduced by the orchestration core. Provider authentication remains user-managed.

## 6. Migration and compatibility

1. Inspect actual v1.0.0 tag, README, orchestration spec, tests and database schema. Inventory provider commands and version support from current official documentation and local CLI behavior.
2. Add versioned, additive SQLite migrations with transactions and schema validation; preserve IDs, old runtime preferences, history, attachments, approvals and mission data.
3. Back up SQLite and separately back up attachments/worktrees as appropriate before migration. Never assume a DB backup covers all local data. Test upgrade on a copy and restore from backup.
4. Never run incompatible server versions against the same DB. Existing sessions must be preserved or explicitly marked legacy/reconnect-required; do not silently restart them.
5. Retain `scripts/start.sh`, `--port`, `--data`, `--enable-exec`, `opw` shell workflow and current API compatibility where feasible. Document any unavoidable changes.
6. Update README matrix only after evidence; update CHANGELOG, version constants, diagnostics help and migration instructions.

## 7. Implementation phases

| Phase | Work                                                                           | Exit gate                                         |
| ----- | ------------------------------------------------------------------------------ | ------------------------------------------------- |
| 1     | Source audit, capability matrix and contract tests; refactor existing adapters | Claude baseline unchanged; fake adapter passes    |
| 2     | Shared tools, identity/policy, persistence and scheduler                       | Permission and idempotency tests pass             |
| 3     | Codex and OpenCode managed Captain integration                                 | Both pass real delegation/review scenarios safely |
| 4     | Normalized events, rich dialogue, configuration UI                             | Reconnect/replay and UI regression tests pass     |
| 5     | Mixed-runtime acceptance, migration, documentation and release                 | All mandatory gates met                           |

## 8. Testing and release acceptance

- [ ] Backend unit suite: `python3 -m unittest discover -s tests`.
- [ ] Frontend unit suite: `node --test web/tests/*.test.js` (adapt only if scripts changed).
- [ ] Browser suite with isolated data directory and port; verify existing animation, chat, game mode and approvals.
- [ ] Contract tests for all 3 x 3 Captain/worker runtime combinations using doubles; real tests for each Captain with a different worker and each worker runtime at least once.
- [ ] Real scenario: owner requests harmless change in a disposable repo; Captain delegates, worker reports, reviewer approves or rejects once, dependent task runs, Captain reports actual changes and test results; nothing pushed/deployed.
- [ ] Claude baseline unchanged; missing/broken CLI, auth/model failures, cancellation, restart, reconnect, duplicate events, malformed output and slow tools tested.
- [ ] Negative tests: Captain direct file write, unauthorized commit, cross-workspace access, invalid tool identity, dependency cycle, history disabled and path escape.
- [ ] Migrate representative v1.0.0 data copy, verify existing content, then test documented backup restore.
- [ ] Real-runtime evidence lists exact CLI versions, OS, outcomes and known limitations; skipped tests are not passes.

Do not tag v1.1.0 or advertise all three managed Captain runtimes as supported until the real-runtime and safety gates pass. Use release candidates while gaps remain. No implementation is claimed by this specification.
