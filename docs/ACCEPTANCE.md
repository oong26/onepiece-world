# MacBook acceptance checklist

- [ ] Start server, open world and verify all ten original sprites and navigation.
- [ ] Follow [Owner authentication](adapter-sdk.md#local-client-migration). Verify the first POST prompts for the token, a restart rejects the old token with 403 and the next submission prompts again. After handover, check that a child decision rejects the previous epoch and accepts the current root epoch.

The Playwright clients in `tests/browser.cjs`, `tests/browser-crew.cjs`, `tests/browser-managed-log.cjs` and `tests/browser-terminal.cjs` still need to handle the Owner prompt before navigation. Supply a disposable server's credential only to that prompt on the expected origin. Keep it out of logs and traces. Until then, browser checks that require POST may fail.

- [ ] Migrate existing v0.2.4 same-origin workspace setup; reload to check SQLite persistence.
- [ ] Configure a disposable Git checkout; verify Shipyard read-only status.
- [ ] Run doctor; validate hc 0.1.23 and installed CLI versions.
- [ ] Find and bind an existing session whose cwd matches repo; read screen.
- [ ] With execution enabled, launch each configured runtime/model separately and read its screen; verify session identity and cwd.
- [ ] Send harmless prompt and verify it reaches the correct CLI, including whether submission requires an additional Enter. Respond manually to any CLI approval.
- [ ] Test queue dispatch, manual completion, cancel before dispatch and stale-binding handling.
- [ ] Switch workspace/repository with different crew mappings; verify no cross-binding.
- [ ] Stop server; verify original Herdr App and terminal sessions remain running.
- [ ] Backup SQLite. Verify locally manually before confidential office use.

Do not declare final release ready until actual target checks pass. Remaining roadmap items include broader Captain runtime coverage, larger world map, PR/write worktree management, structured provider-specific telemetry and richer terminal control.

## RC.2 character-first acceptance
- [ ] Back up RC.1, start RC.2 using the same data path, confirm prior bound terminal is in the conversation picker.
- [ ] Click Luffy, use + Project and choose a folder directly from the dialogue.
- [ ] Click + New conversation twice in a disposable repository; verify unique terminal IDs, both sessions stay live and selectable.
- [ ] Submit a harmless prompt to one conversation, switch to the other, inspect actual CLI to ensure only the selected one received it.
- [ ] Verify compact dialogue shows real screen excerpt; expand optional raw screen; test blocked approval and clear-waiting state without auto approval.
- [ ] Close and reopen dialogue; project and selected conversation survive refresh. A different project never shows the first project's terminal.

## RC.3 Command Deck
- [ ] Existing Office, Personal, Freelance rooms appear without migration or manually adding them.
- [ ] Add room with name, runtime policy and existing folder.
- [ ] Click Launch agent in a different room; choose crew and project; verify correct new terminal and model (use disposable repo).
- [ ] Click its slot and confirm existing conversation displayed in the right dock.
- [ ] Launch two sessions for same room/project; verify both appear independently and input goes only to selected session.
- [ ] Exit one CLI normally; verify slot shows closed, not working. Archive one workspace; its room disappears but existing agent is not stopped.
- [ ] With hc unavailable, room statuses are unknown (not closed), and no fake work is displayed.

## RC.4 Interactive terminal controls

- [ ] Open a newly launched Claude session waiting for folder trust. Check the real path and warning. Confirm normal Send is disabled, and Terminal controls appear.
- [ ] Click Down; verify selected item changes but the prompt remains, with no automatic Enter.
- [ ] Explicitly click Enter only after reviewing the selection. Check the terminal status and ability to send a normal prompt when ready.
- [ ] Test Esc and text answers using a non-sensitive test prompt; Ctrl+C requires an extra confirmation and may interrupt work.
- [ ] Switch sessions and verify keys go only to the selected conversation.
- [ ] Check no terminal interaction is possible without execution enabled.
- Browser regression fixture (disposable fake Core, not actual Claude): from the project root, run `python3 tests/browser_terminal_fixture.py` in one terminal and `TEST_URL=http://127.0.0.1:18784/#/world node tests/browser-terminal.cjs` in another with Playwright and Chromium installed. Stop fixture with Ctrl+C. This browser test could not execute in the build environment because the Chromium executable was missing; Python/HTTP and JS unit tests passed.

## RC.5 Dual-mode conversations
- [ ] Click Crew setup on World and Edit crew on Crew Members. Change a role/default runtime/model, save, reopen and reload.
- [ ] In a non-Office workspace select a different allowed runtime for New conversation. Verify correct actual process/model and defaults stay unchanged. Check that Office offers exactly the runtimes in its saved policy.
- [ ] Launch from Command Deck with a runtime override; reload and verify the saved session label. Older records display unknown model if not recorded.
- [ ] Install pinned xterm.js using scripts/install-terminal.sh. Open a disposable CLI session; use Live terminal > Connect, type a harmless prompt, use keyboard arrows and explicit approval. Compare actual CLI to browser. Return to Dialogue and confirm same conversation, no new launch.
- [ ] Detach and switch workspaces; verify original core session stays live. Confirm no keys reach an old session after switching. Test unsupported hc and missing vendor asset error.
- [ ] Test real Herdr on macOS and browser rendering. Backend real-PTY test uses a fake hc binary and does not verify actual hc attach protocol or xterm assets.

## RC.6 Living crew
- [ ] Start a real task in Claude Code using Dialogue; close dialogue. Check roster and avatar transition from idle to working within a few seconds. Working crew reaches its station and shows animated monitor. Herdr status is authoritative.
- [ ] When status changes to done/idle, check crew walks to lounge; no automatic task completion is inferred.
- [ ] Trigger a legitimate permission prompt in a disposable repo. Check character changes to blocked, gathers around Captain's Call, and queue shows workspace/project/runtime/address. Select the queue row and verify exact session opened. Confirm or deny manually.
- [ ] Start two sessions for same worker; check blocked wins over working and both are listed independently in Command Deck/attention queue as relevant.
- [ ] Send two prompts in Dialogue, close/reopen after replies. Check Owner bubbles and identifiable agent excerpts, no duplicated terminal footers. Verify role instructions and live terminal remain usable. Legacy history is marked Imported.
- [ ] Stop or disconnect Core; check Unknown status, not idle/done. Check scene across workspace changes.
- [ ] Browser visual/actual Herdr acceptance is pending. Automated tests cover status aggregation, attention queue selection records, pathfinding on shipped maps, dialogue filter/legacy conversion and backend scope guards.

## RC.7 manual Mac/browser acceptance
- Start on port 8788 with execution enabled. Confirm header RC.7, server configuration and Herdr mappings survive using the same data directory; browser-local history is origin-specific.
- Launch real work for each available crew member. When Core reports working, the sprite travels to its distinct working position and emits its signature effect; verify idle/blocked transitions and Shanks movement.
- Disable an idle crew member from Crew Members and re-enable it. Ensure no new launch/prompt while disabled, existing conversation returns, terminal still runs. Confirm disabled blocked session is visible in Captain's Call.
- Queue a mission, dispatch to a bound terminal, mark complete; check three lanes and history opt-in. Verify narrow screens.
- Attach two harmless local files and verify names, removal, combined size limit, send confirmation, and agent access to local paths. Check direct terminal controls and runtime-specific command menu after installing xterm.
- Select a temporary committed Git repo; modify staged/unstaged and untracked files; inspect diffs. Create a new worktree with an unused branch and register as project. Launch an agent there; check main checkout unchanged.
- Check layout visually in Chrome at desktop and narrow widths; no real Mac/Chrome acceptance claimed in packaged unit tests.

## Registered crew acceptance

Use a disposable Git project and workspace with persistent history and execution enabled. Launch a managed Captain from the first crew slot. Check eligibility and provider authentication before sending the request. Assign a custom engineering role to an enabled worker and leave its model blank to exercise default resolution.

Run the browser check with `TEST_URL` pointing to the disposable local World server, `TEST_PROMPT` containing the ordinary owner request, and `TEST_WORKER` set to the expected zero-based slot. Set `PLAYWRIGHT_MODULE` and `CHROMIUM_PATH` if using an existing Playwright and Chrome installation.

```sh
node tests/browser-crew.cjs
```

The check submits the request through dialogue, verifies parent and worker identities, waits for review and a persisted final report, and checks the rendered Mission Board. For an endpoint change, independently invoke the changed handler and assert its response. Repeat after moving the suitable role to a different enabled slot. Change the worker to Codex to check mixed-runtime dispatch. Approve each worker launch explicitly in Mission Board. Check the checkout and criteria before approving.

`bash scripts/install.sh` runs the backend and migration regressions, MCP transport test and scheduler tests. `npm --prefix web test` runs frontend unit tests. A fresh authenticated OpenCode worker run remains an outstanding runtime acceptance check.

## v1.1.0-rc.1 runtime verification

Local macOS checks used Herdr 0.1.23, Claude Code 2.1.358, Codex 0.180.0 and OpenCode 2.2.5. The CLI probes and filesystem isolation checks passed. Offline startup showed Claude crew tools, Codex authentication requirements and OpenCode structured model errors. Standalone OpenCode MCP discovery returned no configured servers. The candidate uses an authenticated JSON turn bridge for OpenCode.

The adapter doubles exercise the nine runtime pairings. Browser tests use disposable data. A representative database created by the v1.0.0 store was migrated and restored from backup. These checks leave authenticated provider delegation pending.

Before release, use a disposable Git checkout with harmless data and explicit authorization for provider usage.

- [ ] Run Claude Captain with Codex worker, Codex Captain with OpenCode worker and OpenCode Captain with Claude worker. Record CLI versions, models, OS, test evidence and limitations.
- [ ] Approve each worker attempt, reject one result, approve the revision, accept the result and verify the dependent task starts only after acceptance.
- [ ] Verify a direct Captain write and worker writes outside the checkout or into Git metadata fail. Inspect the checkout and ensure no commit, push or deployment occurred.
- [ ] Verify interrupted turns require reconciliation and restarting restores the conversation and review history without duplicate dispatch.
- [ ] Check the final report against actual test results and changed files. Keep the release candidate designation until all mandatory checks pass.


## RC.2 scoped reads and live run log regression

- With an authenticated real managed Captain in a configured disposable repository, ask it to use the crew `read_project_file` tool on a relative UTF-8 document path. Verify it reads the expected content without elevating permissions, changing directory or modifying the file. Repeat with an owner-selected Markdown attachment using `read_attachment`. Reattach for subsequent turns.
- Verify a project-external path, another configured checkout, symlink, Git metadata and an unselected attachment are refused. Verify a managed Captain cannot obtain an interactive terminal via the terminal API.
- In a structured conversation in Personal or Freelance, open Live run log and verify ordered live events and read-only controls. Return to Dialogue. Existing interactive Office terminals should still show Live terminal. Confirm scope switching never displays another conversation's log.
- If a standalone Captain returns without closing the request, verify the mission becomes `needs_input`; send a clarification or cancel through Missions. Uncertain delivery and active assignments must retain their reconciliation/approval gates.
- Automated disposable browser fixture (requires Playwright and Chromium):

  ```sh
  python3 tests/browser_managed_fixture.py
  # separate terminal
  node tests/browser-managed-log.cjs
  ```

  This fixture checks UI behavior with fake adapters, not authenticated macOS provider execution.


## v1.2.0-rc.1 release gate

- [x] Local-process manifest, pinned executable, bounded protocol and rejection tests (test-only subprocess wrapper, not macOS isolation).
- [x] Frontend unit tests for custom catalog persistence, verified target selection and exact preview scope.
- [ ] Browser workflow: register a reference adapter, disable/enable, allow in workspace, reload, preview/cancel/confirm handover, verify new Captain and history. Fixture: start `python3 tests/browser_v120_fixture.py /path/to/private-test-token-file` and run `node tests/browser-v120.cjs` with TEST_URL=http://127.0.0.1:18786, TEST_OWNER_TOKEN read privately from that file, Playwright and Chromium. This environment's Chromium launcher lacks its executable; the test has not passed here.
- [ ] Real macOS sandbox verification and local SDK example as Captain and worker; verify executable changes/unavailable driver fail safely.
- [ ] Authenticated Claude → Codex handover with an active worker; then OpenCode as source or destination. Verify late mutations, pending approvals, old/new histories and final result.
- [ ] Rehearse migration and restore using a representative actual v1.1.0 backup.
- [ ] Verify UI on desktop and narrow viewport, including handover cancellation, lost response, expired preview, stale scope, retry and restart.
- [ ] Record tested native CLI versions and actual provider/SDK compatibility. The example is deterministic, not another live provider.

Do not tag stable v1.2.0 until the outstanding release gates pass.

## v1.3.0 RC acceptance

- Run `python -m unittest discover -s tests` and `cd web && npm test`.
- Verify Observatory workspace selection, history consent, collection toggle, rate version, dates, timezone, grouping, page exports and deletion in an isolated database.
- Confirm native provider usage on macOS with authorized disposable runs; distinguish unavailable data from zero. No stable release until the mandatory v1.3.0 requirements are met.


## v1.3.1 workflow acceptance (TDW-001–003)

- Enter Game Mode from World; Mission Board button shows workspace pending decisions. Open board, approve or deny a test assignment, see the count refresh, close with Back to World or Escape. World and Game Mode remain active. Repeat with handover preview/cancel.
- Open long dialogue, scroll upward, receive a new message; the reading position stays in place and Go to Latest appears. Click it and verify new messages follow. Switch conversations, minimize/restore and expand/restore. Check keyboard scrolling.
- Test one workspace with history and automation off (manual approval), then explicitly enable automation and dispatch routine local work. Confirm an automatic decision in the Mission Board, exactly one launch per attempt, dependent work waits for accepted results, retries are bounded.
- Disable while a dependent task is blocked: previously auto-approved unlaunched assignments return to approval, active runs are unaffected. Re-enable; previously manual pending items remain manual. Confirm separate workspace/default/import/duplicate isolation.
- Explicit Owner decisions and native permission prompts are not auto-accepted; a request containing explicit push/deploy/destructive terms must stay manual. The lexical guard is not a complete semantic classifier or sandbox. Verify with disposable repositories and fake runtimes first.
- Regression: backend and frontend suites; macOS live provider and browser acceptance still pending from v1.3.0.
