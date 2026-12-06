#!/bin/bash
set -euo pipefail
umask 077

export PATH="/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin"

# Derived from reference/Merlin; see docs/MERLIN-PHASE1.md.
BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
source "$BASE/config/core-profile.sh"
ROOT="$SNAPSHOT_ROOT"
DATA="$ROOT/Data"
EXTRA="$ROOT$EXTRA_VOLUME"
SOCKET="$SSH_SOCKET"
LOCK="$BACKUP_LOCK"
MODE="${1:-dry-run}"
[[ "$MODE" == "dry-run" || "$MODE" == "backup" ]] || exit 2
[[ "$EUID" -eq 0 ]] || exit 2
[[ "$(scutil --get ComputerName)" == "$HOST" ]] || exit 2

INCLUDES="$BASE/config/core-includes.txt"
EXCLUDES="$BASE/config/core-excludes.txt"

[[ -r "$INCLUDES" && -r "$EXCLUDES" ]] || exit 2
[[ -S "$SOCKET" ]] || {
    echo "SSH-Masterverbindung fehlt."
    exit 2
}

unset BORG_PASSPHRASE BORG_PASSPHRASE_FD BORG_PASSCOMMAND BORG_RSH

export BORG_PASSCOMMAND="/usr/bin/sudo -H -u $BACKUP_USER /usr/bin/security find-generic-password -a $BACKUP_USER -s $KEYCHAIN_SERVICE -w"

export BORG_RELOCATED_REPO_ACCESS_IS_OK=yes
export BORG_CACHE_DIR="/var/root/Library/Caches/borg"
export BORG_SECURITY_DIR="/var/root/.config/borg/security"

export BORG_RSH="/usr/bin/sudo -H -u "$BACKUP_USER" /usr/bin/ssh -S $SOCKET -o ControlMaster=no -o BatchMode=yes"

source "$BASE/engine/merlin/docker.sh"

mounted_data=0
mounted_extra=0
locked=0
docker_warning=0

cleanup() {
    local rc=$?
    trap - EXIT INT TERM
    set +e

    if ! docker_after_backup; then
        echo "WARNUNG: Docker-Wiederherstellung fehlgeschlagen."
        docker_warning=1
    fi

    cleanup_failed=0
    if (( mounted_extra )); then
        /sbin/umount "$EXTRA" || { rc=2; cleanup_failed=1; }
    fi

    if (( mounted_data )); then
        /sbin/umount "$DATA" || { rc=2; cleanup_failed=1; }
    fi

    if (( locked && ! cleanup_failed )); then
        rmdir "$LOCK" || rc=2
    fi

    if (( docker_warning )) && (( rc == 0 )); then
        rc=1
    fi

    if (( docker_warning )); then
        echo "Docker: WARNUNG – Zustand und Datenkonsistenz prüfen."
    fi

    echo "Gesamtergebnis: $rc"
    exit "$rc"
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

echo "===== LEGOLAS PRÜFEN ====="
/usr/bin/sudo -H -u "$BACKUP_USER" /usr/bin/env \
    -u BORG_PASSPHRASE \
    -u BORG_CACHE_DIR \
    -u BORG_SECURITY_DIR \
    "BORG_RSH=/usr/bin/ssh -S $SOCKET -o ControlMaster=no -o BatchMode=yes" \
    "BORG_PASSCOMMAND=/usr/bin/security find-generic-password -a $BACKUP_USER -s $KEYCHAIN_SERVICE -w" \
    "$PYTHON" "$BASE/engine/python/macborg-preflight.py" --seconds 120 --label "Snapshot-Repository-Vorprüfung" -- "$BORG" info "$REPO" >/dev/null

mkdir "$LOCK" || {
    echo "Backup-Sperre vorhanden – Abbruch."
    exit 2
}
locked=1

echo "===== KONFIGURATION SICHERN ====="
/bin/bash "$BASE/engine/merlin/config-backup.sh"

for point in "$DATA" "$EXTRA"; do
    if mount | grep -Fq " on $point "; then
        echo "Mountpoint bereits belegt: $point"
        exit 2
    fi
done

device_for() {
    diskutil info "$1" |
        awk -F: '/Device Identifier:/ {
            gsub(/[[:space:]]/, "", $2)
            print $2
            exit
        }'
}

DATA_DEV="$(device_for "$DATA_VOLUME")"
EXTRA_DEV="$(device_for "$EXTRA_VOLUME")"

[[ -n "$DATA_DEV" && -n "$EXTRA_DEV" ]] || exit 2
[[ "$DATA_DEV" != "$EXTRA_DEV" ]] || exit 2

echo "===== DOCKER STOPPEN ====="
if ! docker_before_backup; then
    echo "WARNUNG: Docker konnte nicht vollständig gestoppt werden."
    echo "Docker-Daten sind möglicherweise nicht konsistent."
    docker_warning=1
fi

echo "===== SNAPSHOTS ERSTELLEN ====="
OUTPUT="$(tmutil localsnapshot)"
echo "$OUTPUT"

STAMP="$(printf '%s\n' "$OUTPUT" |
    sed -n 's/^Created local snapshot with date: \([0-9-]*\)$/\1/p')"

[[ "$STAMP" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{6}$ ]] || exit 2

SNAP="com.apple.TimeMachine.$STAMP.local"

for device in "$DATA_DEV" "$EXTRA_DEV"; do
    diskutil apfs listSnapshots "$device" |
        grep -Fq "$SNAP" || {
            echo "Snapshot fehlt auf $device"
            exit 2
        }
done

mkdir -p "$DATA" "$EXTRA"

# Borg läuft als chris und benötigt Zugriff auf die Mount-Pfade.
chmod 755 "$ROOT" "$ROOT/Volumes" "$DATA" "$EXTRA"

mount_apfs -o rdonly,nobrowse \
    -s "$SNAP" "/dev/$DATA_DEV" "$DATA"
mounted_data=1

mount_apfs -o rdonly,nobrowse \
    -s "$SNAP" "/dev/$EXTRA_DEV" "$EXTRA"
mounted_extra=1

echo "===== DOCKER WIEDER STARTEN ====="
if ! docker_after_backup; then
    echo "WARNUNG: Docker konnte nicht vollständig wiederhergestellt werden."
    docker_warning=1
fi

echo "===== QUELLEN VORBEREITEN ====="
sources=()

while IFS= read -r path || [[ -n "$path" ]]; do
    [[ -z "$path" || "$path" == \#* ]] && continue

    if [[ "$path" == "$EXTRA_VOLUME" ]]; then
        source="$ROOT/./${EXTRA_VOLUME#/}"
    else
        source="$DATA/./${path#/}"
    fi

    [[ -e "$source" ]] || {
        echo "Fehlende Quelle: $source"
        exit 2
    }

    sources+=("$source")
done < "$INCLUDES"

[[ "${#sources[@]}" -eq "$EXPECTED_SOURCES" ]] || {
    echo "Erwartet: $EXPECTED_SOURCES Quellen; gefunden: ${#sources[@]}"
    exit 2
}

archive="$HOST-$(date +%Y-%m-%d_%H-%M-%S)"

options=(
    --one-file-system
    --compression lz4
    --checkpoint-interval 600
    --exclude-from "$EXCLUDES"
)

if [[ "$MODE" == "dry-run" ]]; then
    options+=(--dry-run)
else
    options+=(--stats --progress)
fi

echo "===== BORG $MODE ====="
echo "Archivname: $archive"
echo "Quellen: ${#sources[@]}"

set +e
caffeinate -i /usr/bin/sudo -H -u "$BACKUP_USER" /usr/bin/env \
    -u BORG_PASSPHRASE \
    -u BORG_CACHE_DIR \
    -u BORG_SECURITY_DIR \
    "BORG_RSH=/usr/bin/ssh -S $SOCKET -o ControlMaster=no -o BatchMode=yes" \
    "BORG_PASSCOMMAND=/usr/bin/security find-generic-password -a $BACKUP_USER -s $KEYCHAIN_SERVICE -w" \
    "$BORG" create \
    "${options[@]}" \
    "$REPO::$archive" \
    "${sources[@]}"
rc=$?
set -e

if [[ "$rc" -eq 0 ]]; then
    echo "Borg: OK"
elif [[ "$rc" -eq 1 ]]; then
    echo "Borg: WARNUNGEN – Logauswertung erforderlich."
else
    echo "Borg: FEHLER ($rc)"
fi

if [[ "$MODE" == "backup" && "$rc" -le 1 ]]; then
    /usr/bin/sudo -H -u "$BACKUP_USER" /usr/bin/env \
        -u BORG_PASSPHRASE \
        -u BORG_CACHE_DIR \
        -u BORG_SECURITY_DIR \
        "BORG_RSH=/usr/bin/ssh -S $SOCKET -o ControlMaster=no -o BatchMode=yes" \
        "BORG_PASSCOMMAND=/usr/bin/security find-generic-password -a $BACKUP_USER -s $KEYCHAIN_SERVICE -w" \
        "$BORG" info "$REPO::$archive" || {
        [[ "$rc" -ne 0 ]] || rc=1
    }
fi

exit "$rc"
