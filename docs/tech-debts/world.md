# World technical debt

## TDW-001 — Go to latest
**Status: Implemented in v1.3.1; manual UI acceptance pending.**

Provide a Go to Latest button and auto-scroll dialogue when already reading the latest messages. Preserve reading position while new content arrives and reset to latest when switching conversations.

## TDW-002 — Mission Board access in Game Mode
**Status: Implemented in v1.3.1; manual UI acceptance pending.**

Open Mission Board from the World toolbar, display workspace pending approvals and restore the World without exiting Game Mode.

## TDW-003 — Automated process
**Status: Implemented in v1.3.1; native integration acceptance pending.**

Workspace checkbox **Allow automated task dispatch** (off by default, history required). Routine Captain worker launches/retries can queue with an auditable automatic decision for that attempt. Dependencies, checkout conflict, runtime capabilities and retry limits remain in effect. Explicit owner decisions and native runtime prompts stay manual; obvious sensitive instructions are held for review. The text guard is advisory, not a security boundary. Disabling the checkbox moves previously auto-approved unlaunched tasks to manual approval; running workers aren't stopped. Imported/duplicated workspaces default to off. See README and acceptance checklist.
