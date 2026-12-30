# One Piece World — Dynamic Crew Orchestration Requirements

## 1. Objective

Implement persistent, workspace-aware, role-based multi-agent orchestration in `onepiece-world-herdr`. The owner must be able to submit an ordinary task to the Captain without repeatedly describing delegation policies, naming an assignee, or managing the team manually.

The Captain analyzes the request, selects appropriate enabled crew members using their current configuration, dispatches tasks through One Piece World, monitors their execution, reviews results, and reports the outcome. Crew members must execute through their own registered runtime/session, not be represented by anonymous native subagents.

## 2. Problem statement

Observed behavior: when the owner requested a Go backend endpoint change, the Captain's Claude Code session displayed `Agent(Implement resend verification link)` and a background implementer subagent. The World dashboard showed only one working crew member (the Captain), although Franky was enabled as Backend Engineer.

This indicates a likely gap between the runtime's native delegation and the application's registered crew orchestration. Inspect the actual code and runtime integration before attributing the problem to a specific component.

The existing Crew Builder allows workspace-specific customization of Name, Role, Runtime, Model, Instructions, and Enabled. A fixed mapping between role names and prompt files would contradict this design and fail for custom roles.

## 3. Scope and constraints

- Preserve the existing Crew Builder, workspace isolation, Herdr integration, supported runtimes, visual world and existing project architecture.
- Reuse the existing persistence layer (SQLite if confirmed by repository inspection), task APIs, event mechanisms, session lifecycle and runtime adapters wherever possible. Do not create a parallel orchestration system unnecessarily.
- Do not create a mandatory YAML registry, a separate configuration source of truth, or a prompt file for every character or role.
- Do not hardcode character names, standard role names, tasks, language, repository paths, or a fixed role-to-assignee mapping.
- Keep role selection dynamic: any non-empty custom role supported by the Crew Builder must work, even if no matching prompt file or preset exists.
- Keep ordinary owner requests unchanged. No special delegation syntax is required.
- Preserve model selection semantics: an empty model uses the applicable workspace/runtime default.
- Support every already-supported runtime through its actual integration capabilities; do not silently substitute a different provider or model.
- Do not redesign the UI beyond changes needed for orchestration, configuration, status and visibility.
- This specification describes target behavior; filenames, schemas and interface names are illustrative unless already present in the repository.

## 4. Architecture

```mermaid
flowchart TD
    A[Owner request] --> B[Captain / registered orchestrator]
    C[(Workspace crew configuration)] --> D[Dynamic prompt builder]
    E[Base policy] --> D
    F[Orchestration policy] --> D
    D --> B
    B --> G[Crew dispatch interface]
    G --> H[Orchestration service]
    H --> C
    H --> I[(Tasks and events)]
    H --> J[Herdr / runtime adapter]
    J --> K[Registered crew session]
    K --> H
    I --> L[World / dashboard]
    H --> B
    B --> M[Owner report]
```

The AI decides task decomposition and the appropriate crew members. The application enforces identity, authorization, dispatch, runtime selection, lifecycle, dependencies and observable task state.

## 5. Functional requirements

### FR-01 — Dynamic crew registry

- Use the existing persisted workspace crew configuration as the single source of truth.
- Retrieve stable member ID, workspace ID, display name, free-text role, instructions, enabled state, runtime, effective model, availability and orchestration authority.
- Resolve current configuration at dispatch time; never select a worker solely by a cached name or role.
- Expose only relevant workspace members to an orchestrator. Disabled members are ineligible for new dispatches.
- Optional capabilities/skills may be added if the existing model benefits from them, but must not be mandatory for custom roles.
- Preserve stable member IDs when display names, roles, prompts or runtime settings change.
- Support multiple crew members with the same role and choose based on suitability, availability and task constraints.

### FR-02 — Persistent and dynamic prompt builder

Introduce or extend a centralized prompt builder invoked automatically on agent/session initialization and relevant configuration changes.

The builder combines:

1. Application-level base policy (persistent, shared by all crew).
2. Trusted identity and effective workspace context, including the configured role.
3. The member's persisted Instructions field.
4. Orchestration policy and current enabled crew registry, only for authorized orchestrators.
5. Current task context, acceptance criteria, relevant dependencies, and applicable project instructions.

Suggested static policy files:

```text
config/prompts/
  base.md
  orchestration.md
```

Equivalent existing application resources are acceptable. No per-role file is required. Default role instructions may be provided as editable presets/seeds, not as runtime dependencies or an authoritative second registry. An empty Instructions field uses a neutral shared base policy combined with the configured role and task (unless existing validation requires it).

Example: changing Zoro's role to Database Engineer and instructions to "Design schemas, optimize queries, and manage migrations" must generate a suitable agent prompt without creating database-engineer.md or modifying source code.

- Do not interpret arbitrary role names as filesystem paths.
- Mandatory application policies and authorization constraints cannot be overridden by editable instructions, task text, project files or worker outputs.
- Separate trusted policy/metadata from untrusted task content and worker results.
- Use the strongest supported instruction mechanism of each runtime; verify how prompts are applied rather than assuming UI text is a system prompt.
- Track configuration revision/fingerprint and refresh or safely replace stale sessions before assigning new work. A task already running retains a consistent configuration snapshot; do not terminate it silently.
- Apply changes independently within each workspace.

### FR-03 — Orchestration authority

- Represent orchestrator authority separately from editable display name and free-text role; reuse existing Captain identity/authority if already modeled.
- Existing Captain should retain orchestration authority after migration.
- Only authorized orchestrators may dispatch and coordinate other crew members by default.
- Changing a role to "Captain" does not automatically grant permissions to dispatch; renaming the existing Captain's role does not remove authority accidentally.
- The owner retains control over configuration and explicit approvals.

### FR-04 — Captain delegation policy

Automatically provide persistent instructions to the authorized orchestrator:

- Analyze owner requirements and clarify material ambiguities.
- Obtain the latest workspace crew registry before dispatch.
- Select one or more suitable enabled crew members based on actual role, instructions, task needs and availability, not a fixed character map.
- Decompose tasks and establish dependencies only where useful; do not involve every member by default.
- Use the application's crew dispatch mechanism for registered crew work.
- Do not substitute anonymous native runtime agents for registered workers.
- Respect the existing Captain restriction against source-code modification by default. If no appropriate worker is available, request an owner decision or report the blocker instead of self-implementing silently.
- Monitor task results, handle failures, request follow-up work if needed, verify completion and present a consolidated report.
- Simple informational requests may be answered directly when no worker execution is necessary.

### FR-05 — Crew dispatch interface

Expose a callable, runtime-compatible interface to the Captain. Prefer extending an existing API/CLI/tool bridge. MCP, CLI or another actual runtime-supported method is acceptable; a prompt asking the AI to pretend to dispatch is not.

Required operations (illustrative names):
- list_crew: return eligible workspace crew configuration and availability.
- dispatch_task: assign a structured task to a registered member.
- get_task_status: retrieve state and dependencies.
- get_task_result: retrieve outputs, test evidence and blockers.
- send_crew_message: send follow-up requests to the registered session/task if supported.
- cancel_task: request cancellation with explicit lifecycle handling.

Dispatch input: stable assignee ID, task title, requirements, acceptance criteria, parent task ID, dependencies, optional execution constraints, idempotency key; derive/validate workspace and caller identity in the application. Return a durable task ID, target crew ID, state and any relevant session reference. Validate authorization, workspace membership, enabled state, runtime availability, dependency cycles and duplicate dispatch. Reject invalid requests with actionable errors; do not claim dispatch succeeded if session start failed.

### FR-06 — Native runtime delegation enforcement

- Verify the Captain can actually invoke the application dispatcher for each supported runtime.
- Prevent native generic subagents from bypassing the crew workflow for delegated implementation tasks, using runtime-supported tool permissions/restrictions where available.
- Do not disable unrelated runtime functionality globally or invent unsupported flags.
- If strict native-tool restriction is not supported, use an application-controlled orchestration loop or other verified enforcement path. If that is unavailable, surface a clear unsupported/degraded state; prompt guidance alone is not sufficient to claim enforcement.
- Native helper activity, if explicitly allowed by policy, must never be counted as registered crew assignment without real application mapping and execution evidence.
- Do not silently fall back to an anonymous implementer or the Captain when dispatch fails.

### FR-07 — Herdr and crew execution

- Start or reuse the correct registered crew session using existing Herdr/runtime adapters and the target workspace working directory.
- Apply the assignee's resolved runtime, effective model, current prompt, task context and access constraints.
- Preserve identity end-to-end: workspace ID, crew ID, task ID, parent task ID and runtime/session ID.
- Support a mixed-runtime crew where already supported: a Captain on one runtime may dispatch a worker on another.
- Handle unavailable executables, authentication failures, invalid model configuration, disconnected sessions and nonzero exits explicitly.
- Never show a crew member as working merely because a dispatch was requested; require confirmed execution/activity from the corresponding session.
- Prevent simultaneous writes to overlapping files through existing locks/worktree strategy or serialize potentially conflicting tasks. Do not automatically overwrite, merge, commit or push unrelated user changes.

### FR-08 — Task lifecycle and dependencies

Persist parent/child assignments and associated events using the existing task model, extending minimally as needed. Logical states (map to existing equivalents):

| State | Meaning |
| --- | --- |
| queued | Accepted, waiting for execution |
| blocked | Waiting for dependencies or preconditions |
| running | Confirmed worker execution |
| needs_input | Awaiting owner/captain input or approval |
| completed | Worker delivered a verifiable result |
| failed | Execution or validation failed |
| cancelled | Cancellation recorded and execution confirmed stopped, where applicable |

- Start dependent tasks only after required predecessors complete successfully; expose dependency failure rather than start silently.
- Parallelize independent tasks only when safe; avoid redundant workers.
- Handle retry with bounded policy, explicit attempt tracking and idempotency; never duplicate work after an uncertain dispatch.
- Recover persisted state after application restart and reconcile against actual runtime/session status. Mark uncertain state as such; do not fabricate completion or blindly restart a running task.
- Captain waits for required results and can review, request corrections, or report blockers. Parent completion must not precede required child results.
- Record worker summary, changed files/diff reference where available, tests attempted and their results, blockers and final task outcome. Distinguish untested work from verified work.

### FR-09 — UI and activity tracking

Keep the existing visual presentation and Crew Builder interaction. Expose:
- Current crew task and lifecycle state, based on persisted events and runtime evidence.
- Parent Captain task and assigned crew member(s), including queued/blocked/failed states.
- Activity feed with dispatch, start, completion, failure and relevant follow-up events.
- Captain activity distinguishes coordinating/waiting/reviewing from worker implementation.
- Dashboard counts reflect actual crew activity, without double-counting one member for multiple tasks.
- When a role or instructions change, show the updated configuration; if a worker is currently running under an older revision, indicate that subsequent tasks will use the new settings.
- Preserve existing names and role labels; custom roles display normally.

### FR-10 — Security, validation and isolation

- Validate workspace scope, stable IDs, caller authority, active member eligibility and available runtime server-side.
- Do not trust AI-emitted metadata alone for authorization or working-directory access.
- Escape/structure dynamic configuration and task content safely; avoid shell interpolation of untrusted names, roles, model parameters or instructions.
- Keep provider credentials and tokens outside prompt text, dispatch payloads returned to agents, and logs.
- Retain existing owner approval controls. Do not authorize destructive changes, production deployments, commits/pushes or sensitive operations beyond existing user permissions merely because an agent requested them.
- Redact sensitive runtime logs and support auditability with task/crew/session IDs.

## 6. Example workflow

Owner request: "Adjust the resend verification endpoint in the Go backend."

Given the current workspace has Luffy as Captain and Franky as an enabled Backend Engineer:

1. Luffy retrieves the current workspace crew configuration and understands the task.
2. Luffy dispatches implementation to Franky's stable crew ID through One Piece World.
3. The application persists the assignment and starts Franky's registered session with configured runtime, model, workspace and instructions.
4. Dashboard shows Franky running and Luffy coordinating/waiting. A generic Claude Code Agent invocation is not evidence of Franky activity.
5. Franky implements the endpoint change and returns evidence/results.
6. Luffy may dispatch QA to an appropriate enabled crew member (e.g. currently configured as QA Engineer) and request architecture/security review only if justified.
7. Luffy verifies results and reports changed behavior, compatibility implications, tests and any blockers.

If Franky is now configured as Data Engineer and another enabled member has the suitable backend role/instructions, select the suitable member instead. If nobody is suitable, ask the owner for a decision. No prompt-file creation is necessary for any custom role.

## 7. Acceptance criteria

| ID | Given / When | Expected |
| --- | --- | --- |
| AC-01 | Owner gives ordinary Go endpoint task to Captain | Actual registered backend-suitable crew receives task without extra owner delegation rules. |
| AC-02 | Existing Franky configured as Backend Engineer | Franky's real session runs task; dashboard assignment references his stable ID. |
| AC-03 | Franky renamed or role changed; another member is backend-suitable | Selection follows current configuration, not character name. |
| AC-04 | Zoro role changed to a previously unknown custom role with instructions | Prompt builds and task executes without new Markdown/YAML/code. |
| AC-05 | Instructions changed while idle or between tasks | Next task uses latest revision; stale session cannot silently continue with obsolete instructions. |
| AC-06 | Instructions changed during running task | Existing task remains consistent; next task uses new revision. |
| AC-07 | Crew disabled before dispatch | Dispatch rejected; suitable alternative or clear blocker. |
| AC-08 | No suitable worker or runtime unavailable | Explicit blocker/owner decision; no invisible generic fallback. |
| AC-09 | Different workspace defines same member with different settings | Correct workspace configuration, directory and effective model used; no cross-workspace access. |
| AC-10 | Captain and worker use different supported runtimes | Dispatch invokes configured worker runtime independently. |
| AC-11 | Worker has blank model | Existing workspace runtime default is honored. |
| AC-12 | Captain attempts native generic delegation | Runtime-supported restriction or application-controlled path prevents bypass; unsupported state visible. |
| AC-13 | Worker completes implementation; QA has dependency | QA starts only after predecessor succeeds; Captain reports verified results. |
| AC-14 | Worker errors/disconnects | Actual failed/uncertain state appears and Captain does not claim success. |
| AC-15 | Duplicate dispatch/retry or application restart | No duplicate unintended worker execution; state reconciles from durable records. |
| AC-16 | Ordinary member role renamed Captain | No automatic privilege elevation. |
| AC-17 | User asks ordinary informational question | Captain may answer directly without unnecessary worker execution. |
| AC-18 | Concurrent tasks have conflicting file scope | Serialize or isolate work; no uncontrolled overwriting. |
| AC-19 | Untrusted task or role text tries to bypass authorization | Server rejects invalid calls; no cross-workspace or unauthorized operation. |
| AC-20 | Existing workspace and direct crew workflows | Existing behavior remains functional; no destructive migration or UI regression. |

## 8. Testing requirements

- Unit: prompt composition, custom roles, empty/updated instructions, role-independent authority, effective model resolution, registry filtering, workspace scoping, state transitions, dependency checks and idempotency.
- Integration: database migration/backward compatibility, dispatch bridge, fake runtime/session adapters, independent worker launch, prompt refresh, failure handling and restart reconciliation.
- Runtime smoke tests: verify supported adapters can invoke dispatch and launch a real registered worker; explicitly document unavailable runtimes or enforcement limitations.
- End-to-end: owner submits sample backend task through existing UI; verify task records, actual worker session/identity, effective configuration, dashboard status and Captain report. Repeat after role reassignment and with a custom role.
- Regression: run the repository's existing tests, lint/build commands and installer checks. Report executed commands and exact pass/fail results. Do not claim a test passed if not executed.

## 9. Implementation sequence

1. Inspect existing repository documentation, AGENTS.md if present, configuration storage, Crew Builder, Captain prompt injection, task dispatch APIs, Herdr and runtime adapters. Identify actual cause and reusable components.
2. Define minimal schema/model changes with backward-compatible migration and defaults; preserve existing workspace data.
3. Centralize dynamic prompt building and registry; implement config revision/session refresh.
4. Expose the real dispatch mechanism and authorization; integrate Captain orchestration policy and enforce native delegation behavior per runtime.
5. Wire task lifecycle, dependencies, session events and result reporting.
6. Connect dashboard to actual crew/task state; retain existing visual design.
7. Add automated tests and perform end-to-end validation, including arbitrary custom roles.
8. Update repository documentation with setup, supported runtime behavior, example workflow, troubleshooting and known limitations.

## 10. Definition of done

- Owner can request work naturally and Captain delegates to the appropriate registered crew without repeating rules.
- Crew roles and instructions are editable per workspace and can be arbitrary; no role-specific prompt file or manual hardcoded mapping is needed.
- Application-enforced dispatch, identity and workspace boundaries work; no untracked generic subagent silently replaces a registered worker.
- Each actual worker uses the configured session/runtime/model and current prompt.
- Tasks and dashboard status reflect confirmed execution and results.
- Existing workflows and data are preserved; migrations, tests and documentation are provided.
- Deliver an implementation summary listing actual files changed, schema changes, runtime enforcement strategy, test results, and any unresolved limitations. Do not mark the implementation complete if delegation works only as a prompt suggestion or has not been validated.
