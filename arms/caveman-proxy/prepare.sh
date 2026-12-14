#!/usr/bin/env bash
set -euo pipefail
REPO="$1"; WD="$2"; CFG="$3"
# The caveman CLI proxy (@caveman-ai/cli) needs no per-repo preparation; the runner launches
# Claude Code through `caveman claude`, which puts the local input-compression proxy in front of it.
command -v caveman >/dev/null
