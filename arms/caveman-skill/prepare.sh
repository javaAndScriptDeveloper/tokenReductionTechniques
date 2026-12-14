#!/usr/bin/env bash
set -euo pipefail
REPO="$1"; WD="$2"; CFG="$3"
# Caveman output-style rules loaded into every session via the user-level CLAUDE.md of the
# isolated config dir. This is what the caveman plugin's SessionStart hook injects.
HERE="$(cd "$(dirname "$0")" && pwd)"
python3 -c 'import sys,re;t=open(sys.argv[1]).read();print(re.sub(r"\A---\n.*?\n---\n","",t,flags=re.S))' "$HERE/files/caveman-SKILL.md" > "$CFG/CLAUDE.md"
