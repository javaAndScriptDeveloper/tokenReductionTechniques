#!/usr/bin/env bash
# usage: grade.sh <workdir> <answer-file>   -> prints SCORE=<0..1>
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; WD="$1"
DEST="$WD/spring-petclinic-customers-service/src/test/java/org/springframework/samples/petclinic/customers/web"
cp "$HERE/acceptance/OwnerSearchAcceptanceTest.java" "$DEST/"
cd "$WD" && ./mvnw -q -o -pl spring-petclinic-customers-service test >"$WD/.grade.log" 2>&1
rc=$?
rm -f "$DEST/OwnerSearchAcceptanceTest.java"
[ $rc -eq 0 ] && echo SCORE=1 || echo SCORE=0
