#!/bin/bash
set -u
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
python3 --version
for name in hc herdr-app claude codex opencode git gh; do
  if command -v "$name" >/dev/null; then printf '%s: %s\n' "$name" "$(command -v "$name")"; else printf '%s: not found\n' "$name"; fi
done
if command -v hc >/dev/null; then hc --version; fi
