#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Use the user's shell PATH; don't install or replace Herdr.
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
exec python3 -m backend.server "$@"
