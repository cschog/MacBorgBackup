#!/bin/bash
# Read-only by default. --resume is an explicit productive change to the OLD agent only.
set -euo pipefail
MODE="${1:---check}"
[[ "$MODE" == --check || "$MODE" == --resume ]] || exit 2
[[ "$EUID" -ne 0 && "$(id -un)" == chris && "$(/usr/sbin/scutil --get ComputerName)" == Merlin ]] || exit 2
DOMAIN="gui/$(id -u)"
AGENT="$HOME/Library/LaunchAgents/de.chris.merlin-borg.plist"
BASE='/Library/Application Support/MerlinBorg'
[[ -f "$AGENT" && ! -L "$AGENT" ]] || exit 2
[[ "$(/usr/bin/plutil -extract Label raw -o - "$AGENT")" == de.chris.merlin-borg ]] || exit 2
[[ "$(/usr/bin/plutil -extract ProgramArguments.0 raw -o - "$AGENT")" == /bin/bash ]] || exit 2
[[ "$(/usr/bin/plutil -extract ProgramArguments.1 raw -o - "$AGENT")" == "$BASE/merlin-agent.sh" ]] || exit 2
[[ "$(/usr/bin/plutil -extract ProgramArguments.2 raw -o - "$AGENT")" == run ]] || exit 2
for file in merlin-agent.sh merlin-backup.sh merlin-backup-snapshot.sh merlin-docker.sh merlin-config-backup.sh merlin-borg-fallback.py borg-mail-client.py; do
    [[ -f "$BASE/$file" && ! -L "$BASE/$file" && "$(stat -f %u "$BASE/$file")" == 0 ]] || exit 2
done
for path in '/private/var/run/com.chris.merlin-borg.running' "$HOME/Library/Application Support/MerlinBorg/Agent/running" '/private/var/MacBorgBackup/session' '/private/var/MacBorgBackup/operation'; do
    [[ ! -e "$path" && ! -L "$path" ]] || { echo "Vor Wiederaufnahme prüfen: $path"; exit 2; }
done
# Never run the old and new automatic backup services together.
if /bin/launchctl print "$DOMAIN/de.macborgbackup.scheduler" >/dev/null 2>&1; then
    echo 'Neue Automatik ist geladen; Wiederaufnahme separat prüfen.'; exit 2
fi
if [[ -f '/Library/Application Support/MacBorgBackup/acceptance.json' ]]; then
    [[ "$(/usr/bin/plutil -extract backup_authorized raw -o - '/Library/Application Support/MacBorgBackup/acceptance.json')" == false ]] || { echo 'Neue Engine besitzt Backupfreigabe; Parallelbetrieb zuerst ausschließen.'; exit 2; }
fi
/bin/launchctl print-disabled "$DOMAIN" | /usr/bin/grep -F 'de.chris.merlin-borg'
echo 'Alter regulärer Merlin-Agent geprüft. Test-Agent und alter Systemdaemon bleiben unverändert.'
[[ "$MODE" == --resume ]] || { echo 'Keine Änderung. --resume nur nach ausdrücklicher Freigabe ausführen.'; exit 0; }
/usr/bin/sudo -n -l /bin/bash "$BASE/merlin-backup.sh" backup >/dev/null
/bin/launchctl enable "$DOMAIN/de.chris.merlin-borg"
if ! /bin/launchctl print "$DOMAIN/de.chris.merlin-borg" >/dev/null 2>&1; then
    /bin/launchctl bootstrap "$DOMAIN" "$AGENT"
fi
/bin/launchctl print "$DOMAIN/de.chris.merlin-borg"
