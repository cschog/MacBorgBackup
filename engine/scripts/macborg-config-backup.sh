#!/bin/bash
set -euo pipefail
umask 077
[[ "$EUID" -ne 0 ]] || exit 2
BASE="$(cd "$(dirname "$0")/../.." && pwd)"
exec /opt/homebrew/bin/python3 -I "$BASE/engine/python/macborg-config-backup.py" "$@"
