#!/bin/bash
set -euo pipefail
umask 077
# This entry point must always run unprivileged.
[[ "$EUID" -ne 0 ]] || { echo 'Run the agent as the configured standard user.' >&2; exit 2; }
BASE="$(cd "$(dirname "$0")/../.." && pwd)"
exec /opt/homebrew/bin/python3 -I "$BASE/engine/python/macborg-agent.py" "$@"
