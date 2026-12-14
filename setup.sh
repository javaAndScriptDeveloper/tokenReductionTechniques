#!/usr/bin/env bash
# Clone every codebase from repos.lock into workspace/<id>/base at its pinned commit.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$ROOT/workspace"
grep -v '^#' "$ROOT/repos.lock" | while read -r id url commit; do
  [ -z "${id:-}" ] && continue
  dir="$ROOT/workspace/$id/base"
  if [ ! -d "$dir/.git" ]; then
    git clone --quiet --filter=blob:none "$url" "$dir"
  fi
  git -C "$dir" -c advice.detachedHead=false checkout --quiet "$commit"
  actual="$(git -C "$dir" rev-parse HEAD)"
  [ "$actual" = "$commit" ] || { echo "commit mismatch for $id: $actual" >&2; exit 1; }
  echo "$id @ $commit"
done
