# Changelog

All notable changes to OnePiece World will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### v1.3.1

- TDW-001: follow latest chat updates, preserve reading position, and provide a keyboard-accessible Go to Latest control.
- TDW-002: open Mission Board as an in-world modal with scoped pending approval count and return without exiting Game Mode.
- TDW-003: opt-in workspace automated worker launch approvals, per-attempt audit records, dependency/retry preservation, manual sensitive/explicit decisions, and revocation for unlaunched work when disabled.
- v1.3.0 native provider/browser/load acceptance remains pending; no stable release tag.

### v1.3.0-rc.1

- Add opt-in local Observatory usage records, bounded replay, explicit unknown counters, scoped timeline and session/runtime observations.
- Add versioned owner-entered rate revisions, Decimal estimates, rate provenance and filtered paginated CSV/JSON export.
- Add candidate usage parsing for managed Claude, Codex, OpenCode and the local-process SDK; live provider semantics and native macOS acceptance remain unverified.
- Add task/mission timing and settings controls. This is an implementation candidate, not a stable release or complete billing system.

### v1.2.0-rc.1

- Add a versioned local-process adapter SDK with Owner-reviewed, SHA-256-pinned executables, offline role probes, bounded JSON events, isolation and cancellation checks, and a deterministic example.
- Add runtime registration, enable/disable/remove controls and persistent custom runtime selection in workspace policy.
- Add Mission Board Captain handover preview, confirmation/cancellation, target eligibility, transferred context, active epoch and durable transfer history.
- Preserve existing workers, task approvals and dialogue history through backend authority fencing and schema 2 migration.
- Add SDK protocol and frontend state tests and a disposable browser acceptance fixture. Native macOS provider and browser acceptance remain outstanding; no stable v1.2.0 claim.

### v1.1.0-rc.2

- Allow noninteractive Codex to deliver registered crew operations and worker reports to the World dispatcher, while preserving per-attempt Owner approval, capability scope, dependencies and mission-state checks.
- Fix standalone worker imports and clarify that dispatch creates a pending assignment rather than launching a worker.

- Supply bounded UTF-8 attachment contents directly to managed Captain turns, avoiding interactive approval for explicitly uploaded text.
- Annotate read-only crew MCP tools and configure Codex approval only for those scoped reads; show tool outcomes in live run logs without recording payloads.

- Fixed absolute checkout path aliases (including macOS /var and /private/var) while retaining symlink and protected-directory checks.
- Added scoped, read-only project and current-turn attachment tools for all managed Captain runtimes, retaining scratch isolation.
- Added a live read-only structured run log in place of disabled interactive terminal controls for managed sessions.
- Recover completed standalone Captain turns that did not close their request; keep unresolved and uncertain assignments gated.
- Native provider acceptance on macOS remains required.

### v1.1.0-rc.1

- Added a runtime registry, structured Captain turns, scoped worker launches and capability diagnostics.
- Added persistent event replay, owner decisions, bounded revisions and recovery of interrupted runs.
- Enabled workspace-defined runtime policies in Office and preserved SKILL.md through configuration normalization.
- Added macOS filesystem isolation checks. Authenticated provider acceptance remains pending.

## [1.0.0] - 2026-12-31

### 🏴‍☠️ The Grand Line — First Stable Release

The first stable release of OnePiece World, a One Piece-inspired multi-agent AI orchestration platform that transforms software development into an interactive pixel-art experience.

### Added

#### AI Agent Orchestration

- Multi-agent orchestration with Captain and crew member workflows.
- Role-based task delegation and assignment.
- Task dependency management and review workflows.
- Integration with Claude Code, Codex, and OpenCode.
- Custom AI runtime and model configuration for individual crew members.
- Custom crew roles, persistent instructions, and SKILL.md support.
- Mission Board for tracking delegated tasks and progress.
- Captain's Call for human-in-the-loop approvals and decisions.

#### Interactive World

- Interactive Thousand Sunny pixel-art environment.
- Ten configurable Straw Hat crew members.
- Dynamic crew movement and status-based animations.
- Environmental motion and visual effects.
- Crew activity visualization for idle, working, completed, and attention-required states.
- Interactive character navigation and dialogue.
- Game Mode for an immersive workspace experience.
- Camera controls and crew focus.

#### Conversations

- Rich Markdown dialogue rendering.
- Support for formatted text, tables, lists, and code blocks.
- Clickable project file references and file previews.
- File attachments in conversations.
- Live terminal integration.
- Conversation history and management.
- Floating dialogue panel with minimize and fullscreen controls.

#### Workspace Management

- Multiple workspaces and project configurations.
- Independent crew configuration per workspace.
- Persistent workspace data and conversation history.
- Command Deck for monitoring crew activity.
- Observatory for operational visibility.

#### Developer Experience

- Installation, startup, backup, and diagnostic scripts.
- Custom server port configuration.
- Explicit execution mode configuration.
- Local terminal integration.
- Project documentation and setup instructions.

### Changed

- Enhanced world rendering and character movement.
- Improved environmental and crew animations.
- Redesigned dialogue layout and chat bubbles.
- Improved navigation and Game Mode experience.
- Refined crew status indicators and visual feedback.
- Improved project documentation and onboarding experience.

### Fixed

- Workspace history initialization and persistence issues.
- Captain request registration and task delegation issues.
- Dialogue response truncation and formatting issues.
- Static asset loading issues.
- Character rendering and positioning issues.

[Unreleased]: https://github.com/oong26/onepiece-world/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/oong26/onepiece-world/releases/tag/v1.0.0