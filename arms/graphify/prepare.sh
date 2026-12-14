#!/usr/bin/env bash
set -euo pipefail
REPO="$1"; WD="$2"; CFG="$3"
# Build the knowledge graph offline (no LLM calls), then install graphify's project-level
# skill + PreToolUse hook so Claude Code is steered to query the graph.
cd "$WD"
graphify extract . --code-only
graphify cluster-only . --no-label
graphify install --project --platform claude
