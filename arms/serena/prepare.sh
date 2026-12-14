#!/usr/bin/env bash
set -euo pipefail
REPO="$1"; WD="$2"; CFG="$3"
# Pre-index the project with the language server (jdtls / typescript-language-server / pyright),
# so indexing time is not billed to the run. The runner passes mcp.json via --mcp-config.
cd "$WD"
case "$REPO" in
  java-spring) LANG_ID=java ;;
  node-nest) LANG_ID=typescript ;;
  python-django) LANG_ID=python ;;
esac
rm -rf .serena
serena project create --name "$REPO-serena" --language "$LANG_ID" --index . </dev/null
