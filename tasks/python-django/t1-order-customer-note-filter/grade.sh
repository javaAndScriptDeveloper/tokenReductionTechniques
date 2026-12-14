#!/usr/bin/env bash
# usage: grade.sh <workdir> <answer-file>   -> prints SCORE=<0..1>
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; WD="$1"
DEST="$WD/saleor/graphql/order/tests/queries"
cp "$HERE/acceptance/test_acceptance_customer_note.py" "$DEST/"
cd "$WD"
"$VENV/bin/python" -m pytest -q -p no:cacheprovider -n 0 --reuse-db \
  saleor/graphql/order/tests/queries/test_acceptance_customer_note.py \
  saleor/graphql/order/tests/queries/test_order_with_where.py >"$WD/.grade.log" 2>&1
rc=$?
rm -f "$DEST/test_acceptance_customer_note.py"
[ $rc -eq 0 ] && echo SCORE=1 || echo SCORE=0
