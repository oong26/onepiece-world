# Managed adapter API 1.0 and Captain handover (RC)

The service uses its existing local single-owner HTTP boundary. Only use a trusted local account. Host and Origin checks protect browser requests but cannot authenticate a person against other programs on that account. Never pass the owner API to a runtime. Execution stays off by default.

## Local client migration

Each server process generates a fresh Owner token. Startup prints the path of a temporary `.owner-*` file in the World data directory. Read it privately and paste its contents into the trusted local UI's Owner prompt. Normal shutdown removes the file. Restart invalidates the token even after a crash. Keep it in memory only, out of URLs, logs, browser storage, fixtures and agent inputs.

API GETs require an allowed Host (127.0.0.1 or localhost with the listening port) and `X-OPW-Client: 1`. They need no Owner token. Update the shared client for **every Owner POST**, including history reads and project validation. Send a JSON object with these headers, replacing the placeholders. Browsers supply Host and Origin.

```http
Host: 127.0.0.1:<port>
Origin: http://127.0.0.1:<port>
X-OPW-Client: 1
Content-Type: application/json
Authorization: Bearer <owner-token>
```

After Host, client and Origin checks pass, missing, duplicate or incorrect Authorization returns 403. Clear the cached credential and obtain the current token before resubmitting. Invalid Origin or malformed input can return 400.

Only POST `/api/crew` uses `Authorization: Bearer <bridge-capability>` with the runtime's scoped grant. Use an allowed Host and JSON content type, omit Origin and skip the client header. Never forward the Owner token. An authorized Captain can send this body.

```json
{"action":"list_crew","arguments":{}}
```

## Register the deterministic example

Send the following JSON to POST `/api/runtimes` with the Owner headers above. Register only after reviewing the host driver. The service never loads code from a manifest.

```json
{
  "action": "register",
  "trusted": true,
  "manifest": {
    "manifestVersion": 1,
    "adapterApiVersion": "1.0",
    "adapterVersion": "1.0.0",
    "driver": "reference",
    "id": "example-agent",
    "permissions": ["list_crew"],
    "roles": ["worker", "captain"]
  }
}
```

The worker-only variant requires `roles=["worker"]` and `permissions=[]`. IDs match `[a-z][a-z0-9-]{1,39}`. Every field and version must match the contract. Unknown fields, arguments, executable paths, environment variables and credentials are rejected. Future versions require explicit host support. No automatic conversion is performed.

Registration returns `{"id":"example-agent","action":"register"}`. Built-in and duplicate IDs are rejected. The verifier checks the exact worker reply and completion, silence after cancellation and either the Captain list_crew request and completion or refusal to start a Captain. Catalog lookup repeats verification and checks the stored ID. Verification is automatic.

GET `/api/runtimes` lists built-ins and enabled registrations. Check ID, version and reason. With execution off, diagnostics override both role flags to false. Add the ID to the workspace allowed runtimes before use. For disable, enable or remove, post the corresponding action with the ID and `trusted=true`. Remove policy references before disabling or removing. Complete active missions first. SQLite stores the manifest and the worker receives a pinned copy in its private attempt input. The standalone worker verifies it again before execution.

## Driver development

Implement the managed lifecycle in `backend/adapter_sdk.py` against `RunRequest` and `Event` in `backend/runtimes.py`. Provide start, send, events, cancel, close and probe. Return stable message identities, one completion and bounded text. A missing completion means delivery is uncertain. Verify the driver against host-owned fixtures before admitting it. A new driver requires host code review and explicit integration in the SDK verifier. Never accept dynamic imports or commands from task input.

| Integration | Scope of evidence |
| --- | --- |
| Reference 1.0.0 | In-process deterministic worker and Captain. Only list_crew is permitted. No external commands or provider calls. |
| Claude, Codex, OpenCode | Existing CLI transports. Cross-runtime tests use fixtures. Live provider authentication, model compatibility, macOS sandbox and live handover remain release gates. |

The reference Captain uses the structured JSON turn protocol. The dispatcher enforces the registered tool scope. The worker returns a fixture report for review without performing project work. Credentials belong in the existing provider authentication mechanism. Avoid secrets in dialogue and reports. Pattern-based redaction is incomplete.

## Mission POST fields

Refresh `GET /api/missions?workspace=office` using the actual workspace ID. For `POST /api/missions` actions `approve`, `deny`, `reconcile` and `cancel`, send `action`, `workspace`, `repo`, target `id` and integer `epoch`. Strings and booleans fail validation. The HTTP check includes queued legacy mission cancellation.

For assignments, match `parent` to the root request ID. Keep the assignment ID but use the **current root epoch**. Optional crew `source` must match the root address. For approval or denial include the target's pending `decision` ID. For example, a child created at epoch 1 may need this denial after handover.

```json
{"action":"deny","workspace":"office","repo":"repo","id":"33333333333333333333333333333333","decision":"44444444444444444444444444444444","epoch":2}
```

Reconcile only interrupted, uncertain Captain requests after inspecting delivery. Resolve active children before canceling a request. On stale scope, refresh and review the new state before resubmitting. Never increment epochs locally or replay approvals automatically.

## Owner handover

After Owner review, enable execution with `--enable-exec`. Require workspace `persistHistory=true`, an idle bound managed Captain at the configured directory and a root request in `coordinating`, `approval`, `needs_input`, `waiting` or `reviewing`. Wait for dispatching children and reconcile uncertain ones. The allowed target must report `captain`, `tools`, `structured`, `isolation` and `cancellation` all true.

Use POST `/api/missions` with the current request ID, workspace, repo, source conversation address, integer epoch, target runtime and model. Use an explicit empty model string for a blank model. Retrieve current state and transfer history from GET `/api/missions?workspace=...`.

Example preview using the registration above. Replace the sample scope with the root request fields, mapping its address to source. Use the same local headers as registration.

```json
{
  "action": "handover_preview",
  "workspace": "office",
  "repo": "repo",
  "id": "11111111111111111111111111111111",
  "source": "captain-22222222222222222222222222222222",
  "epoch": 1,
  "runtime": "example-agent",
  "model": ""
}
```

1. Use action `handover_preview`. Inspect the returned context and target before confirming. Preparation may incur provider costs.
2. Only after explicit Owner approval, repeat the scope with the returned model and ticket, action `handover_confirm` and boolean `confirm=true` within five minutes. The source must have finished its current turn. Cancel with `handover_cancel` and the same ticket and scope. Cancellation prevents authority transfer. An already submitted preparation may finish.
3. The target runs without the tool bridge and must acknowledge the snapshot digest. The service re-reads canonical state under the SQLite writer lock. Context or configuration changes require a fresh preview. Workers remain independent. The server preserves task approvals and reissues pending Captain questions.
4. After commit, continue Dialogue at the returned address. New turns rebuild context from scoped records. Earlier conversations retain their own histories. Older dialogue may be omitted with a marker. Oversized task or decision sets block preparation. Repeating a committed ticket returns its original outcome.

The ticket binds the target fingerprint, context digest and configuration revision. The final check must also pass within 300 seconds of preview. During `preparing`, only one transfer holds the mission and Captain tool mutations are suspended. The target must echo the supplied SHA-256 digest and complete. A timer requests cancellation after 45 seconds. The echo alone cannot prove understanding.

If a response is lost, inspect the root's `transfers` by ticket ID before retrying. Check status, source epoch, runtime, model and destination address. Cancellation cannot undo a committed transfer. After expiry or drift, cancel any remaining pending ticket and request a fresh preview and approval. On commit the transaction revokes the source session and increments the epoch. Refresh pending root `owner_decision` IDs before answering.

## Snapshot, replay and audit

`backend/handover.py` builds sorted-key UTF-8 JSON with `schemaVersion=1` for the root and direct children in the same workspace and repo. Tasks and decisions each have a 500-row limit. The snapshot includes the epoch and latest owner/message sequence (`eventCursor`, zero if absent). It drops oldest dialogue until at most 100 entries and 72,000 bytes remain or dialogue is empty, setting `olderDialogueOmitted` when trimmed. More than 96,000 bytes after trimming blocks transfer. The confirmed snapshot is stored in `transfers.snapshot`. At epoch above one, each new turn rebuilds context from current records.

For history, POST `/api/session` with the actual Captain address in `conversation`.

```json
{"action":"events","workspace":"office","repo":"repo","worker":0,"conversation":"captain-22222222222222222222222222222222","after":0}
```

Read `events` in ascending order, up to 100 per response. Pass the last `seq` as the next exclusive `after` until empty. Keep a separate cursor per address. Reading events launches no work.

Captain tool authorization checks mission, epoch, workspace and repo in the mutation transaction. Open a protected SQLite copy read-only and bind `:mission` to the root ID.

```sql
SELECT seq, created, address, epoch, action
FROM captain_audit WHERE mission = :mission ORDER BY seq;
```

Match the ticket ID after `preview:`, `confirm:`, `cancel:`, `failed:`, `interrupted:` or `committed:`. Compare turn and tool actions against address and epoch. Rolled-back writes leave no durable audit entry. Deleting a mission also deletes its transfer and audit rows. This log cannot establish Owner identity.

Look for `owner_approve`, `owner_deny`, `owner_reconcile` and `owner_cancel` under the root ID. These entries do not prove worker completion. Audit and snapshot TTL, purge policy and routine backup schedule and retention remain undecided. Ticket expiry does not purge history. The migration copy below covers the schema upgrade only.

## Sandbox limits

Managed CLI runs require a verified macOS sandbox. Captains write to scratch space. Workers can also write the approved checkout with Git metadata protected. Keep World data outside the checkout. The profile restricts reads of private data while allowing the run's scratch and designated bridge file. It blocks inbound networking but permits outbound provider traffic. Review checkout contents and credentials before execution. A passing probe cannot prevent disclosure through model input. The in-process reference driver does not exercise CLI isolation.

## SQLite upgrade from v1.1.0 and recovery

With Owner authorization, quiesce writers and preserve an independent SQLite backup. Locate `world.sqlite3` under `--data` or `OPW_DATA` (default `~/.local/share/onepiece-world`). Rehearse on a private disposable copy. Set DB to its existing absolute path before checking the schema. A missing path could cause the application to create a fresh database.

```sh
sqlite3 -readonly "$DB" 'PRAGMA integrity_check; PRAGMA user_version;'
```

Expect `ok` and `1` before opening a v1 copy with the RC. Ensure sufficient disk space and directory write access. Versions above 2 are rejected. The v2 transaction adds mission epoch (default 1), session grants, adapters, transfers, audit and associated triggers and indexes. Repeat the check after upgrade on the database (expect `ok`, `2`) and recovery copy (expect `ok`, `1`). Compare mission IDs, addresses and configuration with the baseline. On failure preserve all files and verify the recovery point before retrying. Never force a version change.

Opening schema 1 creates a private sibling recovery copy named `<database>.v1-<uuid>.bak` and checks its integrity before upgrading to schema 2. Protect that copy as sensitive history. Start only one server per database. Restart marks transfers in `preparing` interrupted and invalidates prior turn credentials. Check mission address, epoch and transfer history. Inspect actual worker activity in Herdr and project changes before reconciling. A committed switch requires a new owner-approved transfer to reverse.

For downgrade, stop the service with owner authorization, preserve the current database, and restore the verified v1 backup into a new private data directory as `world.sqlite3` using SQLite backup. Check SQLite integrity and user_version 1 before selecting that copy with v1.1.0. Later activity remains in the newer database. Never replay worker launches from the recovery copy without reconciling actual work.

Run `python3 -m unittest discover -s tests -p test_handover.py` for temporary-database fixtures. The migration test uses synthetic v1 state with the v2 migration mocked out. Before release, rehearse upgrade and restore with a representative v1.1.0 backup and verify the Owner flow in a browser alongside live provider and isolation checks.
