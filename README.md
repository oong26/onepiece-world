# 🏴‍☠️ OnePiece World

**Your AI Crew. Your Ship. Your Adventure.**

OnePiece World is a local, One Piece-inspired multi-agent AI orchestration platform that transforms software development into an interactive pixel-art world. Assemble your crew, delegate missions, coordinate coding agents, and monitor their progress aboard the Thousand Sunny.

![Thousand Sunny](web/assets/sunny-isometric.png)

*World artwork — the running application adds interactive characters, status indicators, camera controls, and animation.*

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB) ![JavaScript](https://img.shields.io/badge/JavaScript-ES%20Modules-F7DF1E) ![SQLite](https://img.shields.io/badge/SQLite-local%20storage-003B57) ![Status](https://img.shields.io/badge/status-release%20candidate-orange)

## Features

- **Living World:** interactive Thousand Sunny canvas with original crew sprites, WASD/arrow movement, navigation, animated water and flag effects, ship bobbing, and character-specific working effects.
- **State-driven crew:** dedicated working, idle, done and approval zones, slot allocation, crew popovers, status summaries and camera focus/reset controls. Game Mode includes Captain’s Call.
- **Multi-agent orchestration:** a Captain coordinates registered tasks, dependencies, worker results, reviews and follow-up assignments through the World dispatcher.
- **Custom crew:** configure names, roles, runtime, model, instructions and optional `SKILL.md` content independently for each member.
- **Rich dialogue:** right-side chat panel with minimize/expand controls, conversation switching, formatted tables, lists, code blocks, file references and local file previews. Claude screen recovery attempts to reconstruct separate assistant turns and tool summaries.
- **Live terminal:** interact with real Herdr sessions through optional xterm.js integration, including explicit approval controls.
- **Workspaces and Command Deck:** organize multiple projects and independent conversations; monitor registered sessions across workspace rooms.
- **Mission Board and Shipyard:** track assignments and review progress, inspect Git changes and worktrees, and optionally create isolated worktrees.
- **Local-first persistence:** SQLite configuration and mission records, optional dialogue history, and local database backups.

## Getting started

### Prerequisites

| Requirement | Purpose |
| --- | --- |
| Python 3.10+ with SQLite | Backend (the repository pins Python 3.12.7 for pyenv users) |
| Herdr Core (`hc`) | Live agent sessions; original integration targets 0.1.23 |
| Claude Code, Codex or OpenCode | Installed and authenticated separately as needed |
| Git | Repository inspection and worktrees |
| Node.js / npm (optional) | Frontend tests and optional terminal assets |

The standard web application uses Python's standard library and native JavaScript; no pip installation or frontend build is required. The primary setup is macOS. Real runtime compatibility depends on your installed CLI versions.

### Installation

```bash
git clone https://github.com/oong26/onepiece-world.git
cd onepiece-world
bash scripts/install.sh
bash scripts/doctor.sh
bash scripts/start.sh
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080). Execution is disabled by default. To enable real agent actions after reviewing runtime permissions:

```bash
bash scripts/start.sh --port 8181 --enable-exec
```

Open [http://127.0.0.1:8181](http://127.0.0.1:8181). Ctrl+C stops the web server, not the underlying Herdr sessions.

For the optional interactive terminal, install the pinned xterm.js assets if missing:

```bash
bash scripts/install-terminal.sh
```

### CLI reference

| Command | Description |
| --- | --- |
| `bash scripts/install.sh` | Validate Python and run backend tests |
| `bash scripts/doctor.sh` | Check local dependencies |
| `bash scripts/install-terminal.sh` | Install optional terminal assets |
| `bash scripts/start.sh` | Start the local server |
| `bash scripts/start.sh --help` | Show server arguments |
| `bash scripts/backup.sh` | Back up the SQLite database |

| Start option | Description |
| --- | --- |
| `--port PORT` | HTTP port; overrides `OPW_PORT` (default 8080) |
| `--enable-exec` | Enable real runtime actions |
| `--data DIRECTORY` | Override the local data directory |

The server binds to loopback only. Valid ports are 1024–65535.

### Optional shell shortcut

Add this to `~/.zshrc`, adjusting the project path to match your installation:

```zsh
export OPW_HOME="$HOME/Projects/Go/onepiece-world"
opw() {
    local cmd="${1:-help}"
    case "$cmd" in
        help|-h|--help)
            printf '%s\n' 'ONEPIECE WORLD COMMANDS' \
                'opw install          Install and validate' \
                'opw doctor           Check dependencies' \
                'opw install-terminal Install terminal integration' \
                'opw backup           Backup SQLite data' \
                'opw start [--port PORT] [--enable-exec] [--data DIRECTORY]'
            return 0 ;;
        install|doctor|install-terminal|backup|start) ;;
        *) echo "Unknown command: $cmd"; return 1 ;;
    esac
    shift
    (cd "$OPW_HOME" && bash "scripts/$cmd.sh" "$@")
}
```

Reload with `source ~/.zshrc`, then run `opw start --port 8181 --enable-exec`.

## Assemble your crew

The following is a suggested engineering crew, not a fixed role-to-character requirement. Configure roles and instructions in **Crew setup**.

| Character | Suggested role |
| --- | --- |
| Luffy | Captain / orchestration |
| Zoro | Architect |
| Nami | Business Analyst |
| Usopp | QA Engineer |
| Sanji | Frontend Engineer |
| Chopper | Security Engineer & DevOps |
| Robin | Researcher |
| Franky | Backend Engineer |
| Brook | Technical Writer |
| Jinbe | Database Engineer |

Each member can have custom instructions and optional Markdown skill content (up to 12,000 characters). Upload it in Crew setup or edit the text directly. The skill is included in task context; this is not a native provider skill installer. An empty model inherits the applicable default. Choose runtime/model before starting a new conversation; existing sessions are not replaced by changing these fields.

## Orchestrating a mission

1. Start with `--enable-exec` and configure an existing absolute project path in Workspaces.
2. Enable **Persist dialogue history, Captain requests and mission results locally** in workspace settings.
3. Configure the first crew slot as the Captain with an eligible runtime and create a new conversation. Check for the **Crew dispatcher** label.
4. Verify local authentication and select **Dialogue**. Managed Captain turns use isolated CLI processes. Select Live run log to inspect structured events; interactive Herdr sessions are available separately.
5. Describe the desired change. The Captain can inspect crew roles, dispatch work, review results, release dependent tasks and report progress.
6. Use Captain’s Call for blocked terminals. Review the checkout, task and acceptance criteria in **Mission Board** and approve or deny each worker launch. Inspect changes in Shipyard.

```mermaid
flowchart TD
    O[Owner] --> C[Captain dialogue]
    C --> M[World MCP dispatcher]
    M --> W[Assigned worker]
    W --> R[Captain review]
    R -->|Changes needed| W
    R -->|Accepted| D[Dependent tasks]
    D --> R
    R -->|Complete| F[Owner report]
```

Example request: “Rename the verification endpoint, add SMS delivery, update tests and documentation, and arrange an architecture review. Do not commit or push without approval.”

Raw Live terminal input does not register an owner request. If dispatch reports that an owner request is missing, use Captain Dialogue with history enabled. A successful dispatch is not proof of completion. Overlapping checkout paths are serialized by the managed scheduler; confirmed failures may be retried explicitly, up to three attempts. Inspect uncertain deliveries before resending.

### Runtime support

| Runtime | Candidate Captain integration | Registered worker |
| --- | --- | --- |
| Claude Code | Restricted stream JSON and crew MCP | Stream JSON with task-scoped reporting |
| Codex | Read-only JSON execution and crew MCP | Workspace-write JSON execution |
| OpenCode v2 | Standalone JSON output and validated tool turns | Standalone JSON execution |

**v1.2.0-rc.1** requires macOS sandbox isolation for managed runs. The Runtimes page checks CLI versions, flags and local filesystem isolation. Authentication and model access are confirmed by the runtime. The candidate integrations still require authenticated end-to-end acceptance before release. See [acceptance checks](docs/ACCEPTANCE.md).

Each workspace, including Office, uses its saved runtime policy. Existing Office configurations keep their saved allowlist. Enable additional runtimes in Workspaces. The first crew slot owns Captain authority regardless of its display name or role label. New conversations retain a snapshot of the selected runtime, model and instructions.

Managed runs use a disposable working directory for the Captain and an approved checkout for each worker. Standalone turns that return without explicitly finishing or registering child assignments wait for further owner input; cancel from Missions if starting a separate request. Keep the World data directory separate from the checkout. Captains read project documents via the scoped read_project_file tool (relative or in-project absolute paths, UTF-8, first 64 KiB, no symlinks or Git metadata). Owner-selected attachments can be read via read_attachment during the current turn; reattach for a later turn. These tools do not grant shell permission or write access. Large or binary files need a smaller text excerpt. The filesystem profile restricts writes to runtime scratch space and, for workers, the approved checkout with Git metadata protected. Provider credentials must be available to the isolated CLI. OpenCode uses an isolated XDG configuration and may require provider credentials in the environment. Confirm model and credential compatibility on a disposable repository.

OpenCode uses a bounded JSON turn protocol through the same authenticated dispatcher because its standalone MCP discovery did not expose the configured server during local checks. Each tool request is validated before execution. An invalid response or interrupted turn requires owner reconciliation. The Mission Board records decisions and reviews. Worker launch approval expires after 24 hours and covers a single attempt. Codex managed runs explicitly allow the capability-scoped World MCP transport calls without a native interactive prompt. This lets the Captain submit pending assignments and questions to World; the Owner still approves explicit decisions in Missions. Worker launches require either explicit per-attempt approval or the opt-in workspace automated dispatch policy. Worker capabilities only permit recording their own result.

### Runtime extensions and Captain handover (v1.2 RC)

- Open **Runtimes → Register adapter** to register a deterministic reference fixture or an explicitly reviewed local-process SDK integration. The local executable must be in the trusted adapter directory and its SHA-256 must match. Registration checks the offline protocol and macOS isolation; it does not certify a production provider.
- Enable the registered adapter in **Edit runtime policy** before assigning it. Disable/remove only after removing workspace references and resolving active missions.
- Open the root request in **Missions → Handover Captain**. Select an eligible runtime/model, preview the canonical context, then confirm. Existing workers and their valid launch approvals remain intact. The old Captain is fenced after the transfer; history remains readable. A context change during preparation requires a fresh preview.
- See the [SDK and local adapter guide](docs/adapter-sdk.md), including the test-only example, Owner token and migration instructions. The example is not a real provider.

## World and dialogue

| Crew state | World behavior |
| --- | --- |
| Working | Move toward assigned working slots and display character-specific effects |
| Idle | Idle movement and lounge slots |
| Done | Move toward upper-deck completion slots |
| Blocked | Move toward the approval zone and display attention indicators |

Click a crew member to inspect or open its conversation. Use status chips to focus a zone and Reset camera to restore the view. With multiple sessions per worker, the avatar represents the highest urgency; individual sessions remain available in Command Deck. Animation honors reduced-motion preferences in supported rendering paths.

Dialogue supports separate owner/agent bubbles, copy controls, rich text and local file references. File previews are scoped to the configured project. Attach up to five files totaling 5 MB per message; attachments are copied locally and their paths passed to the agent, not sent as native multimodal attachments.

**Transcript handling:** managed Captain messages use ordered SQLite events with stable IDs and cursor replay. Interactive terminal dialogue uses partial screen excerpts. Screen redraws, rolling output and runtime differences can cause missing or repeated content. Use Live terminal to verify ambiguous or incomplete responses. Rich formatting does not guarantee lossless transcript recovery.

## Architecture

```mermaid
flowchart LR
    UI[Browser / Canvas / Dialogue] --> API[Python HTTP server]
    API --> DB[(SQLite)]
    API --> HC[Herdr Core]
    API --> OR[Orchestration and MCP]
    OR --> HC
    HC --> A[AI CLI sessions]
    A -. task reports .-> OR
```

```text
onepiece-world/
├── backend/              # HTTP, persistence, runtime adapters and orchestration
├── web/
│   ├── assets/           # Sunny artwork, crew sprites and world map
│   ├── src/              # World rendering, motion, navigation and dialogue
│   ├── tests/            # Frontend logic tests
│   ├── index.html
│   └── style.css
├── scripts/              # Install, start, diagnostics and backup
├── tests/                # Backend and browser tests
├── docs/                 # Acceptance documentation
└── orchestration-spec.md # Orchestration specification
```

## Data, upgrades and backups

Default data directory: `~/.local/share/onepiece-world/`. Set `OPW_DATA` or `--data` for an alternative location. SQLite stores configuration, conversation mappings and durable mission records. Attachments, worktrees and private crew-run files are stored separately under the data directory.

Stop the server, back up SQLite with the backup script, and copy attachments and worktrees separately. Upgrade a copy first using an isolated port and data directory. The v1.1.0 migration adds versioned session, event and decision tables while preserving existing IDs. v1.2.0 RC upgrades SQLite schema 1 to 2 and creates a private v1 recovery copy. See the [upgrade and recovery instructions](docs/adapter-sdk.md#sqlite-upgrade-from-v110-and-recovery). Verify conversations, workspace policies and missions before restarting with the original data directory and browser origin. Existing managed Claude terminals are marked legacy. Start a new managed conversation for delegation. Review interrupted missions before continuing. To roll back, stop the new server and restore the matching database and file backups before starting the previous version. Keep one server per database. The backup script covers SQLite only; back up other data separately as needed. Browser-local dialogue history is origin-specific, so changing port or hostname does not migrate it automatically. Do not delete old data until the upgrade is verified.

## Security

OnePiece World is designed for a trusted local workstation, not public hosting or multi-user isolation. Keep it on loopback. Agents and local processes may execute with your account permissions. Review project paths, skills, attachments and provider permissions before enabling execution. Approvals are explicit; the app does not automatically approve trust prompts or commit, push, merge or deploy changes. Avoid entering secrets in the web terminal. Runtime policies and OS permissions remain important security boundaries.

## Development and verification

```bash
python3 -m unittest discover -s tests
node --test web/tests/*.test.js
```

Browser tests require Playwright and a compatible browser installed separately. Use an isolated data directory and port:

```bash
# Terminal A
bash scripts/start.sh --port 8081 --data /tmp/opw-test-data
# Terminal B
TEST_URL=http://127.0.0.1:8081 node tests/browser.cjs
```

See [acceptance documentation](docs/ACCEPTANCE.md) and the [orchestration specification](orchestration-spec.md) for additional context. Fake runtime tests validate adapter behavior, not actual provider compatibility.

## Project Status

### Observatory (v1.3.0 RC)

Open Observatory to inspect workspace runtime readiness, sessions, mission events and optional reported token usage. Enable workspace history and collection explicitly; configure retention and rate revisions locally. Reports are partial and estimated cost is not an invoice. See [Monitoring guide](docs/monitoring.md) for privacy, model support, estimates, export, upgrade and outstanding acceptance.

### Workflow improvements (v1.3.1)

- Dialogue follows the latest message when you are at the bottom; when reading earlier messages, use **Go to latest** to resume following.
- Game Mode has a **Mission Board** shortcut with a pending-decision count. Open and close the board without leaving the World.
- Workspace settings → **Allow automated task dispatch** (requires history; off by default) permits local Captain worker launch decisions, including bounded retries, to queue automatically. Existing manual pending decisions are not auto-approved. Turning the switch off revokes unlaunched automatic approvals. Explicit Owner decisions, interactive runtime permission prompts, handovers and legacy manual missions still need their original gates. Clearly sensitive task instructions are routed to manual review by a conservative text guard, not a semantic security guarantee; only enable automation in a trusted checkout. Work may consume paid provider usage. No runtime permission or sandbox grant is expanded.
- v1.3.0 provider/browser/load acceptance is still outstanding. v1.3.1 is a development branch version update, not a stable release tag.

**OnePiece World v1.3.1**

This release candidate adds the versioned local adapter SDK, runtime catalog management and Owner-approved Captain handover, built on runtime-independent orchestration. Native macOS provider handover and browser acceptance remain release gates.

The platform features an interactive Thousand Sunny environment, dynamic world and crew animations, role-based task delegation, rich dialogue, workspace management, and human-in-the-loop approvals.

The project remains under active development, with future releases focused on improving orchestration capabilities, visual immersion, runtime reliability, and developer experience.

### Future Improvements

- Further refinement of environmental and character animations.
- Enhanced depth-aware rendering and world interactions.
- Improved structured conversation history and runtime compatibility.
- AI provider usage and cost reporting.
- GitHub pull request integration.
- Remote runtime management.

Features listed under future improvements are not guaranteed to be available in the current release.

## Acknowledgements

Inspired by Eiichiro Oda’s *One Piece* and the Thousand Sunny. This is an unofficial fan-inspired developer tool, not affiliated with the franchise or its rights holders. Third-party names and artwork remain subject to their respective rights. Built around Herdr Core and the supported AI coding CLIs.
