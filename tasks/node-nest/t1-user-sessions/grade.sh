#!/usr/bin/env bash
# usage: grade.sh <workdir> <answer-file>   -> prints SCORE=<0..1>
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; WD="$1"
cp "$HERE/acceptance/session.acceptance.spec.ts" "$WD/src/session/"
cd "$WD"
# importing AuthController runs the app config validator, which needs the documented env vars
set -a; . ./env-example-relational; set +a
{ npx tsc --noEmit -p tsconfig.json && npx jest --silent; } >"$WD/.grade.log" 2>&1
rc=$?
rm -f "$WD/src/session/session.acceptance.spec.ts"
[ $rc -eq 0 ] && echo SCORE=1 || echo SCORE=0
