#!/bin/bash
# Derived from Merlin's atomic tar configuration backup.
set -euo pipefail
umask 077
BASE="$(cd "$(dirname "$0")/../.." && pwd -P)"
source "$BASE/config/core-profile.sh"
DEST="$CONFIG_BACKUP_DEST"
TMP=""
FILES=("${BASE#/}/engine" "${BASE#/}/config" "${BASE#/}/bin" "${BASE#/}/installation.json")
# Preserve the complete original configuration, including its historical copies and app.
LEGACY_FILES=(merlin-backup.sh merlin-backup-snapshot.sh merlin-agent.sh merlin-docker.sh
    merlin-borg-fallback.py borg-mail-client.py merlin-snapshot-includes.txt
    merlin-snapshot-excludes.txt "Merlin Backup.app"
    merlin-backup.sh.before-fallback-activation-20261128-144338
    merlin-backup-snapshot.sh.before-chris-20261128-121911)
for file in "${LEGACY_FILES[@]}"; do FILES+=("${LEGACY_BASE#/}/$file"); done
for file in "${FILES[@]}"; do
    [[ -e "/$file" ]] || { echo "FEHLER: Konfigurationsdatei fehlt: /$file"; exit 2; }
done
install -d -o "$BACKUP_USER" -g staff -m 700 "$DEST"
TMP="$(mktemp "$DEST/.config-XXXXXXXX.tar.gz")"
cleanup() { [[ -z "$TMP" ]] || rm -f "$TMP"; }
trap cleanup EXIT
tar -czf "$TMP" -C / "${FILES[@]}"
tar -tzf "$TMP" >/dev/null
chown "$BACKUP_USER":staff "$TMP"
chmod 600 "$TMP"
mv -f "$TMP" "$DEST/config.tar.gz"
TMP=""
echo "Backup-Konfiguration erfolgreich aktualisiert."
