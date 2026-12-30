#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 - <<'PY'
import os, sqlite3, datetime
from pathlib import Path
root=Path(os.environ.get("OPW_DATA",str(Path.home()/".local/share/onepiece-world")))
source=root/"world.sqlite3"
if not source.is_file(): raise SystemExit("No database yet. Start the server first.")
dest=root/("backup-"+datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".sqlite3")
with sqlite3.connect(source) as src,sqlite3.connect(dest) as target:src.backup(target)
os.chmod(dest,0o600)
print(dest)
PY
