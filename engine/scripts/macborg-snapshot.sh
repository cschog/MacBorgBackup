#!/bin/bash
# Fixed privileged boundary. Only Apple system tools, no user code/interpreters.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
export LC_ALL=C
unset CDPATH ENV BASH_ENV
BASE='/Library/Application Support/MacBorgBackup'
CONFIG="$BASE/config/host.json"
RUNTIME='/private/var/MacBorgBackup'
SESSION="$RUNTIME/session"
[[ "$EUID" -eq 0 && "$#" -eq 4 ]] || exit 2
ACTION="$1" TOKEN="$2" OWNER_PID="$3" CONFIG_DIGEST="$4"
[[ "$TOKEN" =~ ^[a-f0-9]{32}$ && "$OWNER_PID" =~ ^[1-9][0-9]*$ ]] || exit 2
case "$ACTION" in begin|end|recover|probe) ;; *) exit 2;; esac
fail() { echo "$*" >&2; exit 2; }
trusted() {
    local p="$1" uid mode
    while [[ "$p" != / ]]; do
        [[ -e "$p" && ! -L "$p" ]] || fail "Untrusted/missing path: $p"
        uid=$(/usr/bin/stat -f %u "$p")
        mode=$(/usr/bin/stat -f %Lp "$p")
        [[ "$uid" == 0 ]] && (( (8#$mode & 8#022) == 0 )) || fail "Root ownership/protection required: $p"
        p=$(/usr/bin/dirname "$p")
    done
}
trusted "$BASE/engine/scripts/macborg-snapshot.sh"
trusted "$CONFIG"
[[ "$0" == "$BASE/engine/scripts/macborg-snapshot.sh" ]] || fail 'Privileged execution from a development tree is disabled.'
json() { /usr/bin/plutil -extract "$1" raw -o - "$CONFIG"; }
[[ "$CONFIG_DIGEST" =~ ^[a-f0-9]{64}$ ]] || fail 'Invalid configuration digest'
actual_digest="$(/usr/bin/shasum -a 256 "$CONFIG" | /usr/bin/awk '{print $1}')"
[[ "$actual_digest" == "$CONFIG_DIGEST" ]] || fail 'Configuration changed since preflight'
[[ "$(json schema_version)" == 1 ]] || fail 'Unsupported schema'
USER_NAME="$(json user)"
[[ "$USER_NAME" =~ ^[a-zA-Z_][a-zA-Z0-9_-]*$ ]] || fail 'Invalid user'
[[ "${SUDO_UID:-}" == "$(/usr/bin/id -u "$USER_NAME")" && "${SUDO_UID:-0}" != 0 ]] || fail 'Incorrect caller'
[[ "$(/usr/sbin/scutil --get ComputerName)" == "$(json host)" ]] || fail 'Incorrect host'
if [[ "$ACTION" == begin || "$ACTION" == probe ]]; then
    [[ ! -e "$BASE/.maintenance" ]] || fail 'Installation maintenance in progress'
fi
if [[ "$ACTION" == probe ]]; then printf '%s\n' MACBORG_HELPER_OK; exit 0; fi
# Do not abandon journals from releases using the group-writable /var/run parent.
for legacy in /private/var/run/MacBorgBackup/session /private/var/run/MacBorgBackup/operation; do
    [[ ! -e "$legacy" && ! -L "$legacy" ]] || fail 'Legacy APFS journal present; manual inspection required'
done
trusted /private/var
if [[ ! -e "$RUNTIME" ]]; then /bin/mkdir -m 755 "$RUNTIME"; fi
trusted "$RUNTIME"
# Serialize helper invocations; stale helper locks have a process identity.
OPLOCK="$RUNTIME/operation"
if ! /bin/mkdir "$OPLOCK" 2>/dev/null; then
    [[ -f "$OPLOCK/pid" && -f "$OPLOCK/start" ]] || fail 'Incomplete operation lock; manual inspection required'
    oldpid="$(/bin/cat "$OPLOCK/pid")"
    [[ "$oldpid" =~ ^[1-9][0-9]*$ ]] || fail 'Invalid operation journal'
    if /bin/kill -0 "$oldpid" 2>/dev/null; then
        oldstart="$(/bin/ps -p "$oldpid" -o lstart=)" || fail 'Cannot inspect operation owner'
        [[ -n "$oldstart" && "$oldstart" != "$(/bin/cat "$OPLOCK/start")" ]] || fail 'Snapshot helper already active'
    fi
    /bin/rm "$OPLOCK/pid" "$OPLOCK/start"
    /bin/rmdir "$OPLOCK"
    /bin/mkdir "$OPLOCK" || fail 'Concurrent helper'
fi
printf '%s\n' "$$" > "$OPLOCK/pid"
/bin/ps -p "$$" -o lstart= > "$OPLOCK/start"
release_operation() { /bin/rm -f "$OPLOCK/pid" "$OPLOCK/start"; /bin/rmdir "$OPLOCK"; }
trap release_operation EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

cleanup_session() {
    [[ -d "$SESSION" ]] || return 0
    local entry index path current failed=0
    # Intents are written before mounting; recover even after an interrupted mount.
    for entry in "$SESSION"/mount-*; do
        [[ -f "$entry" ]] || continue
        index="${entry##*/mount-}"
        [[ "$index" =~ ^[0-9]+$ ]] || fail 'Invalid mount journal'
        path="$(/bin/cat "$entry")"
        [[ "$path" == "$SESSION/"* && "$path" != *'/../'* ]] || fail 'Unsafe mount journal'
        current=$(/usr/sbin/diskutil info -plist "$path" 2>/dev/null | /usr/bin/plutil -extract MountPoint raw -o - - 2>/dev/null || true)
        if [[ "$current" == "$path" ]]; then
            /sbin/umount "$path" || failed=1
        elif /sbin/mount | /usr/bin/grep -Fq " on $path ("; then
            # diskutil could not positively inspect a mounted snapshot: preserve it.
            failed=1
        fi
    done
    (( failed == 0 )) || fail 'Unmount failed; recovery journal and session retained'
    # No recursive file removal: never descend into a mounted volume to delete data.
    /bin/rm -f "$SESSION"/mount-* "$SESSION/token" "$SESSION/pid" "$SESSION/start" "$SESSION/info.plist" "$SESSION/snapshots.plist"
    /usr/bin/find "$SESSION" -depth -type d -exec /bin/rmdir '{}' \;
    [[ ! -e "$SESSION" ]] || fail 'Session directories could not be removed'
}

if [[ "$ACTION" == recover ]]; then
    if [[ -d "$SESSION" ]]; then
        [[ -f "$SESSION/pid" && -f "$SESSION/start" ]] || fail 'Incomplete session requires manual inspection'
        oldpid="$(/bin/cat "$SESSION/pid")"
        [[ "$oldpid" =~ ^[1-9][0-9]*$ ]] || fail 'Invalid session PID'
        if /bin/kill -0 "$oldpid" 2>/dev/null; then
            current="$(/bin/ps -p "$oldpid" -o lstart=)" || fail 'Cannot inspect session owner'
            [[ -n "$current" && "$current" != "$(/bin/cat "$SESSION/start")" ]] || fail 'A snapshot owner is still active'
        fi
        cleanup_session
    fi
    exit 0
fi
if [[ "$ACTION" == end ]]; then
    [[ -d "$SESSION" ]] || exit 0
    [[ "$(/bin/cat "$SESSION/token")" == "$TOKEN" && "$(/bin/cat "$SESSION/pid")" == "$OWNER_PID" ]] || fail 'Session owner mismatch'
    cleanup_session
    exit 0
fi
[[ "$(/bin/ps -p "$OWNER_PID" -o uid= | /usr/bin/tr -d ' ')" == "$SUDO_UID" ]] || fail 'Invalid owner process'
[[ ! -e "$SESSION" ]] || fail 'Previous snapshot session requires recovery'
/bin/mkdir -m 755 "$SESSION"
printf '%s\n' "$TOKEN" > "$SESSION/token"
printf '%s\n' "$OWNER_PID" > "$SESSION/pid"
/bin/ps -p "$OWNER_PID" -o lstart= > "$SESSION/start"
/bin/mkdir -m 755 "$SESSION/$TOKEN"
# Validate all devices before creating snapshots. Root independently checks UUIDs.
devices=() indexes=() archives=() required=()
i=0
while /usr/bin/plutil -extract "volumes.$i" json -o /dev/null "$CONFIG" 2>/dev/null; do
    prefix="volumes.$i"
    point="$(json "$prefix.mountpoint")"
    archive="$(json "$prefix.archive_path")"
    identity="$(json "$prefix.identity")"
    need="$(json "$prefix.required")"
    [[ "$point" == /* && "$point" != *'/../'* && "$point" != *$'\n'* && "$point" != *$'\t'* ]] || fail 'Invalid volume path'
    [[ "$archive" != /* && "$archive" != *..* && "$archive" != *$'\n'* && "$archive" != *$'\t'* ]] || fail 'Invalid archive path'
    [[ "$(json "$prefix.snapshot_required")" == true ]] || fail 'Snapshot required'
    if ! /usr/sbin/diskutil info -plist "$point" > "$SESSION/info.plist"; then
        [[ "$need" != true ]] || fail 'Required volume unavailable'
        i=$((i + 1)); continue
    fi
    info() { /usr/bin/plutil -extract "$1" raw -o - "$SESSION/info.plist"; }
    actual_point="$(info MountPoint 2>/dev/null || true)"
    mounted="$(info Mounted 2>/dev/null || true)"
    locked="$(info Locked 2>/dev/null || true)"
    if [[ "$actual_point" != "$point" || ( -n "$mounted" && "$mounted" != true ) || ( -n "$locked" && "$locked" != false ) ]]; then
        printf 'Volume %s: expected MountPoint=%s; actual MountPoint=%s Mounted=%s Locked=%s\n' "$i" "$point" "$actual_point" "${mounted:-absent}" "${locked:-absent}" >&2
        [[ "$need" != true ]] || fail 'Required volume is not mounted'
        i=$((i + 1)); continue
    fi
    [[ "$(info FilesystemType)" == apfs ]] || fail 'Not an APFS volume'
    device="$(info DeviceIdentifier)"
    [[ "$device" =~ ^disk[0-9]+s[0-9]+(s[0-9]+)?$ ]] || fail 'Invalid device identifier'
    if [[ "$identity" == uuid ]]; then
        actual="$(info VolumeUUID | /usr/bin/tr '[:lower:]' '[:upper:]')"
        expected="$(json "$prefix.uuid" | /usr/bin/tr '[:lower:]' '[:upper:]')"
        [[ "$actual" == "$expected" ]] || fail "Wrong volume UUID: $point expected=$expected actual=$actual"
    elif [[ "$identity" == system-data ]]; then
        [[ "$point" == /System/Volumes/Data && "$(info Internal)" == true ]] || fail 'Not the internal Data volume'
    else
        fail 'Unknown identity mode'
    fi
    for existing in "${devices[@]-}"; do [[ "$existing" != "$device" ]] || fail 'Duplicate device'; done
    indexes+=("$i"); devices+=("$device"); archives+=("$archive"); required+=("$need")
    i=$((i + 1))
done
[[ "${#devices[@]}" -gt 0 ]] || fail 'No available APFS volumes'
# Existing reference procedure: one tmutil request, then exact snapshot membership.
output="$(/usr/bin/tmutil localsnapshot)"
printf '%s\n' "$output" >&2
stamp="$(printf '%s\n' "$output" | /usr/bin/sed -n 's/^Created local snapshot with date: \([0-9-]*\)$/\1/p')"
[[ "$stamp" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{6}$ ]] || fail 'Unrecognized snapshot timestamp'
snapshot="com.apple.TimeMachine.$stamp.local"
for ((n=0; n<${#devices[@]}; n++)); do
    index="${indexes[$n]}" device="${devices[$n]}" archive="${archives[$n]}"
    /usr/sbin/diskutil apfs listSnapshots -plist "$device" > "$SESSION/snapshots.plist"
    found=0; s=0
    while /usr/bin/plutil -extract "Snapshots.$s" json -o /dev/null "$SESSION/snapshots.plist" 2>/dev/null; do
        name=$(/usr/bin/plutil -extract "Snapshots.$s.SnapshotName" raw -o - "$SESSION/snapshots.plist") || fail 'Invalid APFS snapshot list: SnapshotName missing'
        [[ "$name" != "$snapshot" ]] || found=1
        s=$((s + 1))
    done
    if (( ! found )); then
        [[ "${required[$n]}" != true ]] || fail "Required snapshot missing on $device"
        echo "Optional snapshot missing: $device" >&2; continue
    fi
    base="$SESSION/$TOKEN/v$index"
    mountpoint="$base${archive:+/$archive}"
    /bin/mkdir -p "$mountpoint"
    # Read/traverse only: contents remain read-only; user runs Borg.
    /bin/chmod 755 "$SESSION" "$SESSION/$TOKEN" "$base"
    if [[ -n "$archive" ]]; then
        /usr/bin/find "$base" -type d -exec /bin/chmod 755 '{}' \;
    fi
    printf '%s\n' "$mountpoint" > "$SESSION/mount-$index"
    if ! /sbin/mount_apfs -o rdonly,nobrowse -s "$snapshot" "/dev/$device" "$mountpoint"; then
        [[ "${required[$n]}" != true ]] || fail 'Required snapshot mount failed'
        echo "Optional snapshot mount failed: $device" >&2; continue
    fi
    printf 'VOLUME\t%s\t%s\t%s\n' "$index" "$base" "$stamp"
done
# Never delete snapshots (including snapshots created by this request).
