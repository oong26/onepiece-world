#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 - <<'PY'
import sys,sqlite3
assert sys.version_info >= (3,10), "Python 3.10+ required"
print("Python and SQLite OK")
PY
if ! command -v hc >/dev/null; then echo "Warning: hc not in PATH; the UI works, but live sessions require Herdr Core."; fi
python3 -m unittest discover -s tests
printf "\nOptional live terminal: bash scripts/install-terminal.sh (downloads pinned xterm.js).\n"
printf '\nInstalled locally. No system files or Herdr settings replaced.\nRun: bash scripts/start.sh\n'
