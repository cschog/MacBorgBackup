#!/bin/bash
set -euo pipefail
RELEASE_DIR="$(cd "$(dirname "$0")" && pwd)"
APP="$RELEASE_DIR/MacBorgBackup Preview.app"
if [[ ! -d "$APP" ]]; then
    printf 'Die GUI fehlt: %s\nBitte zuerst app/build-preview.sh ausführen.\n' "$APP" >&2
    read -r -p 'Enter zum Schließen. ' _
    exit 1
fi
# Use the exact bundle next to this command, never another registered copy.
/usr/bin/open "$APP"
