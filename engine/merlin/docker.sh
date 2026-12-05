# Wird von merlin-backup.sh eingebunden; keine Aktionen beim Einlesen.
DOCKER_RESTORE_NEEDED=0
DOCKER_RUNNING_BEFORE=()

docker_user() {
    /usr/bin/sudo -H -u "$BACKUP_USER" "$DOCKER" "$@"
}

docker_backend_running() {
    /usr/bin/pgrep -f '^/Applications/Docker.app/Contents/MacOS/com[.]docker[.]backend( |$)' >/dev/null
}

docker_before_backup() {
    [[ "$DOCKER_ENABLED" == 1 && -x "$DOCKER" ]] || return 0
    if ! docker_backend_running; then
        echo 'Docker war bereits beendet und bleibt beendet.'
        return 0
    fi
    local status_json status name
    status_json=$(docker_user desktop status --format json) || {
        echo 'Docker-Zustand nicht ermittelbar; Backup wird nicht gestartet.' >&2
        return 2
    }
    status=$(printf '%s' "$status_json" | /opt/homebrew/bin/python3 -c 'import json,sys; print(json.load(sys.stdin)["Status"])') || return 2
    case "$status" in
        stopped)
            echo 'Docker war bereits beendet und bleibt beendet.'
            return 0
            ;;
        running) ;;
        *) echo "Docker ist im Zustand $status; bitte später erneut sichern." >&2; return 2 ;;
    esac
    local names
    names=$(docker_user ps --format '{{.Names}}') || return 2
    while IFS= read -r name; do
        [[ -z "$name" ]] || DOCKER_RUNNING_BEFORE+=("$name")
    done <<< "$names"
    # Auch bei einem teilweise fehlgeschlagenen Stop wiederherstellen.
    DOCKER_RESTORE_NEEDED=1
    echo 'Docker-Container werden sauber beendet (bis zu 120 Sekunden je Stop).'
    for name in "${DOCKER_RUNNING_BEFORE[@]-}"; do
        [[ -n "$name" ]] || continue
        # Die SonarQube-Datenbank erst nach ihren Clients stoppen.
        [[ "$name" == "$DOCKER_DATABASE" ]] || docker_user stop --timeout 120 "$name" || return 2
    done
    for name in "${DOCKER_RUNNING_BEFORE[@]-}"; do
        [[ -n "$name" ]] || continue
        [[ "$name" != "$DOCKER_DATABASE" ]] || docker_user stop --timeout 120 "$name" || return 2
    done
    docker_user desktop stop --timeout 120 || return 2
    if docker_backend_running; then
        echo 'Docker-Backend ist noch aktiv; Backup wird nicht gestartet.' >&2
        return 2
    fi
    echo 'Docker ist vollständig beendet. Die Disk wird jetzt in Ruhe gesichert.'
}

docker_after_backup() {
    [[ "$DOCKER_RESTORE_NEEDED" == 1 ]] || return 0
    echo 'Docker wird nach der Sicherung wieder gestartet.'
    # Launch hidden and without taking focus; do not open the Docker dashboard.
    /usr/bin/sudo -H -u "$BACKUP_USER" /usr/bin/open -gj -a /Applications/Docker.app || return 2
    local ready=0 startup_attempt
    for ((startup_attempt=0; startup_attempt<60; startup_attempt++)); do
        if docker_user info >/dev/null 2>&1; then ready=1; break; fi
        /bin/sleep 2
    done
    [[ "$ready" == 1 ]] || { echo 'Docker nach 120 Sekunden nicht bereit.' >&2; return 2; }
    local name state attempt
    for name in "${DOCKER_RUNNING_BEFORE[@]-}"; do
        [[ -n "$name" ]] || continue
        if [[ "$name" == "$DOCKER_DATABASE" ]]; then
            docker_user start "$name" || return 2
            for ((attempt=0; attempt<60; attempt++)); do
                state=$(docker_user inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$name") || return 2
                [[ "$state" == healthy || "$state" == running ]] && break
                /bin/sleep 2
            done
            [[ "$state" == healthy || "$state" == running ]] || return 2
        fi
    done
    for name in "${DOCKER_RUNNING_BEFORE[@]-}"; do
        [[ -n "$name" ]] || continue
        [[ "$name" == "$DOCKER_DATABASE" ]] || docker_user start "$name" || return 2
    done
    DOCKER_RESTORE_NEEDED=0
    echo 'Docker und die zuvor laufenden Container sind wieder gestartet.'
}
