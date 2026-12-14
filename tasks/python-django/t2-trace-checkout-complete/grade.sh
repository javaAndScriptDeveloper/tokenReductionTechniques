#!/usr/bin/env bash
# usage: grade.sh <workdir> <answer-file>   -> prints SCORE=<fraction of checklist symbols named in the answer>
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
python3 "$HERE/../../../bench/checklist.py" "$HERE/checklist.txt" "$2"
