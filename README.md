# Onepiece World v0.8.0-rc.7 — Signature Crew & Shipyard

A local browser-based release candidate building on the original v0.2.4 ship UI. It preserves the supplied Sunny art, ten Mugiwara sprites, interactive Canvas, player movement, workspace pages and crew configuration, and connects a new local backend to Herdr Core. This is an installable candidate, **not** a claim that the full v0.8.0 roadmap or macOS live-runtime acceptance is complete.

## Install / upgrade on MacBook

Requirements: Python 3.10+ with SQLite (standard library), Herdr Core `hc` (target 0.1.23), and whichever AI CLI you want to use. Git is optional for Shipyard. Node is only needed for frontend unit tests. No pip/npm install is needed for the standard dialogue. The optional interactive terminal requires Node/npm once to install a pinned xterm.js browser library; no external server, API key, or Go compiler is needed.

1. Stop the old onepiece-world server with Ctrl+C in the terminal where it runs. Do not stop Herdr Core or delete its configuration.
2. Extract this ZIP in a new directory. In the extracted `onepiece-world` folder:

```bash
bash scripts/install.sh
bash scripts/doctor.sh
bash scripts/start.sh
```

3. Open **http://127.0.0.1:8080** in your original browser profile and origin. The server is foreground; Ctrl+C stops only this web server. Herdr terminals remain running. If port 8080 is occupied, stop the old web server or use `bash scripts/start.sh --port 8081` (changing the origin means old localStorage will not auto-migrate).

The installer validates Python and runs backend tests. No system directories or Herdr settings are overwritten. Start inherits your terminal's PATH and adds common macOS locations; the app does not install CLI executables or change provider authentication.

## First use and migration

- The first successful connection seeds SQLite from your existing v0.2.4 browser configuration (including its legacy migration path). A saved server configuration then becomes authoritative. A local browser copy is retained; stale concurrent revisions are rejected rather than silently overwritten. Use one tab when editing.
- The database lives at `~/.local/share/onepiece-world/world.sqlite3`; use `OPW_DATA=/absolute/custom/directory` to choose another directory.
- Your old browser config must be at the same origin (127.0.0.1 and localhost are different origins). If necessary, export config from the old app and import it into the new one. Import creates independent copies. Do not clear the old browser profile before verifying. Dialogue history uses the existing browser key and opt-in per workspace.
- Set an absolute existing repository path in Workspaces. Office retains its Claude-only runtime restriction, Personal/Freelance can use Codex/OpenCode. Set individual crew roles, instructions and model IDs via Crew setup. Runtime availability checks PATH, not authentication or model availability.

## Character-first dialogue and project selection (RC.2)

First make a backup from the old RC.1 directory with `bash scripts/backup.sh`, stop the old server, extract this release separately, then use the same origin and data directory. On startup the database adds a conversations table and imports active RC.1 bindings. The original session is not stopped or deleted. Old configuration, assets and optional browser history are retained; new prompt history is scoped by workspace, project, worker and conversation address.

1. Click a character on the ship (or its crew card).
2. Select a project **inside the RPG dialogue**. No need to leave the ship. Click **+ Project** to choose an existing directory from a home-folder browser or paste its absolute path. Confirm to add it to the currently selected workspace; no files are created/changed. Home browsing is read-only and excludes hidden directories and symlinks; manually entered absolute directories outside home are supported.
3. Click **+ New conversation** to start a fresh Herdr terminal in that project, using the character's configured runtime/model. Its title is automatically filled. A previous session continues to exist; select it again in Conversation. Rename or remove mapping via Terminal & history; removing the record never kills a terminal.
4. Wait for the runtime to load, then type a prompt and send (Cmd/Ctrl+Enter also supported). Each send targets the explicitly selected conversation. The RPG dialogue displays real excerpts of the terminal screen while it updates. Click **Terminal & history** to inspect raw output, attach an existing matching terminal (optional), or clear a local waiting indicator. Clearing waiting is not cancellation; inspect the real CLI before resending.
5. A project can have multiple sessions for the same worker. Sessions cannot be bound to a different worker/project, and the actual cwd must still match before read/send.

Execution remains disabled by default. For live interaction in a disposable repository once you've reviewed permissions:

```bash
# Ctrl+C stops the old web server only.
bash scripts/start.sh --enable-exec
```

New conversation uses the documented `hc run --json --keep --cwd ... --label ... -- <argv>`. Existing bindings are migrated, not replaced. `hc send` submits input; `hc read` polls 100 lines of the native screen. For Codex-style bullet responses, the dialogue extracts the latest real bullet excerpt. Other runtime formats or screen redraws are honestly labeled terminal excerpts or unverified turns, not hallucinated or claimed structured replies. A send acknowledgement isn't an AI reply. Complete structured streaming/provider transcripts are future work. CLI approvals require explicit user input; no approval is automated. If launch returns an unexpected response, do not repeatedly click New; verify via `hc ls --json` or Attach existing terminal first. Existing actual sessions from RC.1 were confirmed by the user; the new launch and migration flows are verified with mocks here, and actual fresh launch on installed Herdr Core 0.1.23 is an acceptance step.

## Command Deck (RC.3)

Open **Command Deck** from the left navigation or from the World header (direct URL `http://127.0.0.1:8080/#/deck`).

- Each non-archived Onepiece World workspace is a room. Projects and character conversations are shown as independent groups on an original nautical deck. The existing Thousand Sunny World and RPG dialogue remain available.
- **Add room** creates a workspace in place. Choose a name, allowed runtime policy, and optionally an existing project folder. This is a configuration operation, not folder or Git repository creation.
- **Launch agent** in any room opens a wizard to choose a crew member, configured runtime/model, existing project or new folder, and optional conversation name. Clicking Launch conversation explicitly calls Herdr Core to create a fresh terminal; the sidebar need not be changed first.
- Click a crew berth to open its saved conversation in a dock on the right. No new terminal is created when opening an existing record. Expand **Terminal & history** to read the native screen. The deck polls metadata every four seconds while shown; no prompt or terminal screen is polled by the room overview itself.
- Status comes from one snapshot of local `hc ls --json`. Missing terminal = closed; unavailable Core = unknown; wrong directory/labels = mismatch (do not send). Slots represent actual saved conversation records, not preallocated fake workers. Archived workspace rooms are hidden.
- Creating a room stores a Onepiece World workspace; it does not create or import Herdr App Spaces. Only conversations launched by this app or explicitly attached to a crew are displayed. External native spaces and agents remain intact. Remote machine selection is not yet supported by the adapter. Runtime/model are inherited from the chosen crew member; edit Crew setup to change them.

## Interactive terminal controls (RC.4)

When a CLI reports blocked, the RPG dialogue displays Needs your input and the actual terminal screen. Use Up/Down/Left/Right, Enter, Esc or Tab to navigate the real CLI; each button sends exactly one explicit `hc keys <address> <key>`. Focus the keyboard bar to use physical arrows, Enter or Escape. Ctrl+C asks for confirmation. Normal task prompts and queued mission dispatch are refused while blocked to avoid accidentally treating instructions as approval. Optional Terminal controls are available for non-blocked sessions too.

For a folder-trust prompt, read the path and warning, move to your intended option, then confirm yourself with Enter. Never trust a folder you haven't reviewed. No startup trust flags are changed. For non-sensitive single-line free-text questions, use Send text + Enter (no role prefix, no local prompt history); it is only enabled for blocked agents. Use your native terminal for sensitive input. Controls require execution enabled and the matching live local conversation, worker and cwd. If Core is unreachable or does not support keys, use `hc attach <address>` on your Mac or open the terminal in Herdr. This is a screen excerpt plus keyboard controls, not a full PTY emulator or clickable native menu.

## RC.5: Crew editor, session-specific runtime and live terminal

Both Crew setup (header) and Edit crew (Crew Members page) now open the existing crew editor. Workspace policy is enforced by the backend.

- Crew role and instructions remain defaults per workspace; choose an allowed AI runtime and optional model for each **new conversation**, either from the dialogue or Command Deck launch wizard. Changing the selection doesn't replace an existing session or modify the crew's defaults. Office is still Claude-only; other workspaces use their configured policy.
- Runtime/model are saved with newly launched conversations in SQLite. Older or externally attached conversations may have a detected runtime and unknown model, rather than an assumed default. Role and instructions in Dialogue continue to use the current crew configuration.
- Dialogue and Live terminal access the same selected Herdr session. For actual interactive terminal rendering, install the optional local dependency once:

```bash
bash scripts/install-terminal.sh
```

This downloads the pinned official @xterm/xterm 5.5.0 package with npm (no package install hooks), then copies its browser JS, CSS and license into web/vendor. This is not bundled in the ZIP, so internet access to the npm registry is needed for that step. Reload the browser afterward. Standard Dialogue/keyboard controls continue to work without it.

Click Live terminal, then Connect. A local Python PTY runs only `hc attach <address>`, forwarding byte chunks to xterm.js and keyboard input back to the attached terminal via origin- and scope-checked local API requests. ANSI colors/cursor controls are interpreted by xterm.js. Direct terminal input is passed unmodified (no crew role prefix or role enforcement). You can use native slash commands or respond to a CLI approval yourself. To send a role-prefixed task, return to Dialogue. Detach, switching conversation, navigating away, or closing the web view disconnects the attach client; no command to kill the underlying agent is used. Idle browser attachments expire after 45 seconds. Dialogue and mission input are refused while the same terminal has an active browser attachment. The terminal opens with a fixed grid based on the pane width; resizing may affect the terminal's other clients. There is no automatic approval or bypass of CLI permissions. Don't use this on an exposed LAN, and avoid entering secrets in the web terminal.

If terminal assets are missing or attach is unsupported, use the RC.4 Terminal controls or `hc attach <address>` locally. The PTY transport passed an isolated real-PTY roundtrip against a fake hc client; actual Herdr 0.1.23, npm installation and browser rendering remain Mac acceptance steps. This release is not a full xterm compatibility guarantee.

## RC.6: Living crew, Captain’s Call and chat bubbles

World and Command Deck now share a metadata-only snapshot from the backend's existing rooms endpoint. The browser requests the snapshot about every 2.5 seconds while visible; it does not depend on opening the dialogue or the dispatch acknowledgement. The ship represents the selected workspace across all of its projects. The top Captain's Call button represents all non-archived workspaces.

- Working: crew walks to its own station; an original pixel workstation/animated monitor appears at the destination. Existing Mugiwara sprite frames are reused.
- Blocked: crew walks toward the Captain’s Call area by the left chart table; orange warning and a queue entry appear. Click the header call button, table area, or crew avatar to review a real session. Queue lists each blocked conversation (even multiple for the same crew), with workspace, repository, runtime and address. Clicking opens the exact conversation; keys/approvals remain explicit.
- Done or idle: crew walks toward the Crew Lounge by the right table, showing Done/Idle. Unassigned, closed or unknown workers do not masquerade as busy/idle. Pathfinding uses the existing walkable deck and table obstacles. With several conversations per worker, one avatar shows the highest urgency: blocked > working > done > idle > unavailable. The roster shows number of live conversations; Command Deck shows all sessions independently.
- The UI has owner-aligned and agent-aligned chat bubbles with timestamps. Legacy line-oriented history is imported with an Imported marker when possible; original text remains in Terminal & history. Stored history is still opt-in per workspace. New messages are stored in browser local storage, scoped to workspace/project/worker/conversation; no provider requests are made to summarize text.
- For prompts submitted in Dialogue, the app observes terminal screen changes for new identifiable agent excerpts (including while dialogue is closed, while this tab remains visible). Screen redraws, footer text and unstructured/ambiguous output are kept separate, never labeled as a confirmed new answer. New prompts entered directly in Live terminal are not automatically transcribed into structured bubbles. The underlying provider transcript/API is not connected; some final results may still require Live terminal. Refreshing or closing the browser can lose an in-progress capture. Full exact chat history is not guaranteed.
- RC.5's optional xterm.js installation and live-terminal attachment continue to work as previously designed; use the same data directory and origin when upgrading.

## Mission Board / Shipyard / Observatory

- Mission Board: select workspace/repo and worker, enable persistent history in workspace settings if you wish to save mission prompts. Create queue items, dispatch a queued task explicitly to its bound worker, mark owner-confirmed completion, or cancel an unsent task. An uncertain submission is not retried. Dispatch does not mean completion. Dispatched agent work must be stopped using the actual CLI. These controls apply to manually created missions. Captain-created assignments use the review workflow below.
- Shipyard: read-only inspection of existing worktrees, changed files, staged/unstaged patches and untracked previews. Optional confirmed creation of a new worktree and branch; no automatic commit, merge, or removal.
- Observatory: backend and hc detection, execution setting. Provider tokens, quota, cost and GitHub PR connections are not connected.
- Config edits are revision-checked. Removed workspace/repo bindings are cleaned without closing CLI sessions. Disabled worker bindings and conversations are retained; existing terminals continue running and can be accessed again after re-enabling. Turning off history persistence or deleting workspace removes its stored mission prompts; browser history follows existing retention policy. Saved configuration, history and DB backups are private, unencrypted files.
- Backup with `bash scripts/backup.sh`. Stop the web server before restoring an explicitly selected backup; do not overwrite your active DB without keeping a copy.

## Security and limitations

Backend listens only on 127.0.0.1. API checks host, explicit local client header, and exact Origin for POST, rejects invalid repository/config and checks live cwd. No CORS, shell interpolation, hidden background launches, or auto-approval. These are local web safeguards, not a multi-user/authentication or OS security boundary; other local processes and coding agents execute under your account. Do not expose this port to LAN/internet or run confidential tasks until you verify your actual runtime and permissions.

## Implemented versus remaining

| Capability | RC status |
|---|---|
| Original world, WASD, collision, sprites, workspace CRUD / crew setup | Reused v0.2.4 |
| SQLite config persistence and legacy browser import | Implemented |
| Adapter hc list/run/read/send, explicit binding, model arguments | Implemented against supplied commands; real version check pending |
| Command Deck and workspace rooms | Implemented, room wizard + agent launch |
| RPG dialogue and project picker | Implemented, using real screen excerpts |
| Multiple independent conversations per crew/project | Implemented, RC.1 bindings migrated |
| Actual terminal screen display | Advanced panel, polling; not a full terminal emulator |
| Mission queue | Explicit dispatch and manual completion |
| Git status / branches / worktree list | Read-only |
| New Grand Line islands, interactive locations, Phaser/React rewrite | Not implemented |
| Registered delegation, dependencies and review | Claude Captain via World MCP; see runtime table below |
| GitHub PR / worktree creation | Not implemented |
| Provider quota, token/cost reporting, automatic routing | Not implemented |
| Full real-runtime acceptance on MacBook | Pending |

Implementation choice: Python stdlib backend + SQLite and original dependency-free JavaScript Canvas rather than proposed Go/React/Phaser stack. It allows an actual HTTP and subprocess test on the available environment, preserves the proven UI, and minimizes Mac install dependencies. Backend modules separate HTTP policy, data persistence and Core adapter.

## Verification

```bash
python3 -m unittest discover -s tests
node --test web/tests/*.test.js
```

21 backend tests (including real HTTP + fake hc subprocess, RC.1 migration and room snapshot isolation), 19 frontend pure logic tests, static JS/shell syntax, and DOM IDs verified. A Playwright browser test is included at `tests/browser.cjs`; Chromium was missing its executable in the build environment so its browser run did not complete. Install Playwright/Chromium only if you want to run it, and use a disposable isolated data directory/port. Actual hc and provider CLIs are unavailable in the build environment; the supplied fake hc verifies adapter wiring, not real Herdr behavior. Real MacBook integration remains the release gate.

To run browser test with preinstalled Playwright:
```bash
# Terminal A:
bash scripts/start.sh --port 8081 --data /tmp/opw-test-data
# Terminal B (new isolated browser context; points at disposable database):
TEST_URL=http://127.0.0.1:8081 node tests/browser.cjs
```

## RC.7 — Signature crew, chat tools, Mission Board and Shipyard

- Working crew use their own animated pixel effect only when Herdr reports working. Idle/done still return to the lounge; blocked crew gather at Captain's Call. The selected working crew's signature is displayed above them, while every working crew's signature appears in the roster. The red-haired owner avatar is a new original pixel rendering named Shanks · YOU; WASD movement is unchanged.
- Crew Members has per-card Enabled/Disabled switches. Disable hides the world avatar and prevents new dialogue/launch actions for that crew. Existing terminal processes and conversation mappings are retained. Disabled live sessions appear in Command Deck; disabled blocked sessions can be re-enabled and opened from Captain's Call. Re-enable to access prior conversations. This is not a process stop or OS security control.
- Mission Board has a dedicated form and three lanes: Queued, Dispatched, Closed. Dispatched still means submitted to a real terminal; completion must be confirmed by owner. History persistence must be enabled before saving missions.
- Chat composer: + File attaches up to five local files, **1 MB combined per message**. Files are not sent as native multimodal API attachments; confirmed send copies bytes to a private local directory under `OPW_DATA/attachments`, then adds their absolute paths to the scoped prompt. Runtime sandbox/permission policies may restrict access. Binary/image files require the agent's own file-reading capabilities. File contents are not added to browser history, but filenames appear in the dialogue; the AI provider may read the files. Attachments remain on disk even if history persistence is off or dispatch is uncertain. Remove old copies manually after agents no longer need them; the database backup script does not include attachments. Pending selections are in browser memory, not persisted on reload.
- More (⋯): terminal controls, CLI command browsing, help/shortcuts, and Git changes. For CLI commands, enter Live terminal and Connect, then use / Commands or type slash; the actual runtime supplies its own menu. Extra keys such as Ctrl+D, Ctrl+R, PageUp/Down and Backspace use the real attached PTY, not a simulated shell. Ctrl+C/D buttons ask before sending.
- Shipyard: select a configured local Git project, choose a linked worktree, click a changed file for staged/unstaged diffs or an untracked text preview. Up to 500 changed files and 60,000 characters per patch are displayed. Git status is an uncommitted working-tree view (not a comparison of branch commit history). Non-Git folders cannot be inspected. **New worktree** is opt-in, requires `--enable-exec`, creates a new branch from the configured project's HEAD and a separate checkout under `OPW_DATA/worktrees`. Use as project registers the selected checkout as a separate project, then create a new conversation there. Existing session cwd is never silently changed. No merge, commit, push, delete or cleanup is automatic; manage worktrees with Git. Git commands run locally, not on remote Herdr machines.

### Choose the local HTTP port

8080 is only the fallback. CLI flag takes precedence over the environment variable:

```bash
bash scripts/start.sh --enable-exec --port 8788
# or
OPW_PORT=8788 bash scripts/start.sh --enable-exec
```

Open http://127.0.0.1:8788. Valid unprivileged ports: 1024–65535. The server still binds only to loopback, and origin/host checks use the chosen port. An unavailable port reports an error instead of silently starting on another port. SQLite data, crew configuration, mission records, and Herdr conversation mappings use the same data directory on any port; browser-local chat history is origin-specific and does not automatically transfer. Return to the old origin to read its history. Keep only one server against the same database when upgrading. There is no requirement to change Herdr's app/core ports.

## Delegating work from Captain dialogue

History is opt-in. Open Workspaces → Edit / Rename → enable “Persist dialogue history, Captain requests and mission results locally” → Save workspace. This setting applies to existing and new conversations. The Captain composer blocks submission until enabled; drafts remain available. Detach Live terminal and use Dialogue for new work requests. Raw PTY input cannot register a request and is not an orchestration submission channel. Managed Captain slash commands are disabled; choose the model before creating a conversation.

Start the app with `bash scripts/start.sh --enable-exec`. In workspace settings, select the project and enable persistent history so Missions can save assignments, results and review decisions. Configure the first crew slot as a Claude runtime, then launch a new conversation for that member. Its runtime label should show **Crew dispatcher**. Complete any trust or provider prompt in the registered terminal. Submit an ordinary request, for example “Change the greeting handler to return HTTP 202 and check its response.” The Captain can inspect configured roles and instructions, assign implementation, wait for results and report its findings. Roles and names can be changed in Crew Builder.

| Runtime | Captain | Registered worker |
| --- | --- | --- |
| Claude Code | Restricted tool set with the World MCP dispatcher and read-only inspection | Interactive Herdr conversation with task-scoped reporting. Use Captain’s Call for runtime approvals. |
| Codex | Crew dispatch unavailable | One Herdr terminal per assignment running `codex exec` with the configured model and native final-message output. Use a Git checkout accepted by the runtime. |
| OpenCode | Crew dispatch unavailable | One Herdr terminal per assignment running `opencode run --format json`. Successful provider execution still needs verification on this installation. |

The dispatcher uses the existing workspace, repository and crew slot as its identity. Claude requires a version supporting `--restricted`, `--strict-mcp-config`, `--tools` and MCP. Legacy or externally attached Captain sessions can still be accessed through Terminal. New managed worker attempts use the effective runtime/model and a snapshot of the member’s configuration. Editing a queued member’s configuration requires reassignment. An empty model inherits the applicable workspace or runtime default.

Missions records the parent request, assignee, task ID, prerequisites, attempt, Herdr address, result and state transitions. A completed worker turn goes to Captain review before dependent work can start. Work on overlapping checkout paths is serialized. A confirmed failure can be retried explicitly with a stable retry key, up to three attempts. When delivery is uncertain, inspect the registered conversation and its task before canceling or assigning follow-up work. Direct terminal activity outside the managed scheduler remains under the owner’s control.

The additive SQLite migration extends `missions` and adds `mission_events`, `mission_retries`, `captain_sessions` and `worker_sessions`. Per-session bridge credentials and in-flight worker inputs use the private `crew-runs` directory beside the database. Restart with the same data directory and port for live MCP connections. Use one server per data directory. A SQLite backup contains durable task records. Active runtimes and their private bridge files belong to the running installation.
