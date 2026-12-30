#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
command -v npm >/dev/null || { echo "Node.js/npm is required to install the optional interactive terminal."; exit 1; }
# Fixed official release; no install hooks. Vendor only the browser files.
npm --prefix web install --ignore-scripts --no-audit --no-fund --save-exact @xterm/xterm@5.5.0
mkdir -p web/vendor
cp web/node_modules/@xterm/xterm/lib/xterm.js web/vendor/xterm.js
cp web/node_modules/@xterm/xterm/css/xterm.css web/vendor/xterm.css
cp web/node_modules/@xterm/xterm/LICENSE web/vendor/xterm.LICENSE
echo "Interactive terminal assets installed."
