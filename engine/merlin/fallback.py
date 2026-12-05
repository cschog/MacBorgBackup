#!/usr/bin/env python3

import argparse
import hashlib
import os
import shlex
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

BORG = os.environ["MB_BORG"]
REPO = os.environ["MB_REPO"]
SOCKET = os.environ["MB_SOCKET"]
USER = os.environ["MB_USER"]
HOST = os.environ["MB_HOST"]
SERVICE = os.environ["MB_KEYCHAIN_SERVICE"]
DOCUMENTS = Path(os.environ["MB_DOCUMENTS"])

PREFIX = os.environ["MB_SNAPSHOT_ROOT"] + "/Data"
PATTERN = re.compile(
    rf"^(?P<path>{re.escape(os.environ['MB_SNAPSHOT_ROOT'])}/[^:\n]+): "
    r"(?P<operation>read|open|dir_open): "
    r"\[Errno (?P<errno>\d+)\]"
)


def checksum(path):
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def candidates_from_log(log):
    candidates = set()
    other_errors = []

    for line in log.read_text(errors="replace").splitlines():
        match = PATTERN.match(line)
        if not match:
            continue

        path = match.group("path")
        operation = match.group("operation")
        errno = int(match.group("errno"))

        if not path.startswith(PREFIX + "/"):
            other_errors.append(line)
            continue

        relative = path[len(PREFIX):]
        live = Path(relative)

        if (
            errno == 60
            and operation == "read"
            and ".." not in live.parts
            and live.is_relative_to(DOCUMENTS)
            and live.resolve().is_relative_to(DOCUMENTS)
            and live.is_file()
            and not live.is_symlink()
        ):
            candidates.add(live)
        else:
            other_errors.append(line)

    return sorted(candidates), other_errors


def borg_environment():
    env = os.environ.copy()
    for name in (
        "BORG_PASSPHRASE",
        "BORG_PASSPHRASE_FD",
        "BORG_CACHE_DIR",
        "BORG_SECURITY_DIR",
    ):
        env.pop(name, None)

    env["BORG_RSH"] = (
        f"/usr/bin/ssh -S {shlex.quote(SOCKET)} "
        "-o ControlMaster=no -o BatchMode=yes"
    )
    env["BORG_PASSCOMMAND"] = (
        "/usr/bin/security find-generic-password "
        f"-a {shlex.quote(USER)} -s {shlex.quote(SERVICE)} -w"
    )
    return env


def verify_archive(archive, files, expected, env):
    successful = 0

    for path in files:
        archived_path = str(path).lstrip("/")

        process = subprocess.Popen(
            [BORG, "extract", "--stdout",
             f"{REPO}::{archive}", archived_path],
            stdout=subprocess.PIPE,
            env=env,
        )

        digest = hashlib.sha256()

        while chunk := process.stdout.read(1024 * 1024):
            digest.update(chunk)

        status = process.wait()

        try:
            current = checksum(path)
        except OSError as error:
            print(f"FEHLER beim erneuten Lesen: {path}: {error}")
            continue

        if (
            status == 0
            and digest.hexdigest() == expected[path]
            and current == expected[path]
        ):
            print(f"VERIFIZIERT: {path}")
            successful += 1
        else:
            print(f"FEHLER bei Archivprüfung: {path}")

    return successful


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", required=True, type=Path)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()

    files, other_errors = candidates_from_log(args.log)

    print("===== MERLIN BORG FALLBACK =====")
    print(f"Rückfallkandidaten: {len(files)}")
    print(f"Andere Fehler: {len(other_errors)}")

    for path in files:
        print(f"KANDIDAT: {path}")

    if not args.run:
        print("PLANUNGSMODUS: Keine Sicherung durchgeführt.")
        return 0

    if not files:
        print("Keine Rückfallkandidaten vorhanden.")
        return 0

    if os.geteuid() != __import__("pwd").getpwnam(USER).pw_uid:
        print("Abbruch: Fallback muss als chris laufen.")
        return 2

    if not Path(SOCKET).is_socket():
        print("Abbruch: SSH-Masterverbindung fehlt.")
        return 2

    # Schutz vor unbeabsichtigt sehr großen Nachsicherungen.
    max_file_size = 10 * 1024**3
    max_total_size = 25 * 1024**3
    total_size = 0
    expected = {}

    print("===== GROESSEN- UND LESEPRUEFUNG =====", flush=True)

    for path in files:
        try:
            if path.is_symlink() or not path.is_file():
                print(f"FEHLER: Keine regulaere Datei: {path}")
                return 1

            size = path.stat().st_size
            if size > max_file_size:
                print(f"FEHLER: Datei groesser als 10 GiB: {path}")
                return 1

            total_size += size
            if total_size > max_total_size:
                print("FEHLER: Gesamtumfang ueber 25 GiB.")
                return 1

            expected[path] = checksum(path)
            print(f"GEPRUEFT: {size} Bytes: {path}")

        except OSError as error:
            print(f"Nicht lesbar: {path}: {error}")
            return 1

    print(f"Fallback-Datenumfang: {total_size} Bytes", flush=True)

    # Hauptarchiv eindeutig aus dem abgeschlossenen Borg-Protokoll lesen.
    archive_names = re.findall(
        rf"^Archive name:\s*({re.escape(HOST)}-(?:snapshot(?:-test)?-)?\d{{4}}-\d{{2}}-\d{{2}}_\d{{2}}-\d{{2}}-\d{{2}})\s*$",
        args.log.read_text(errors="replace"),
        re.MULTILINE,
    )

    unique_names = set(archive_names)

    if len(unique_names) != 1:
        print("FEHLER: Hauptarchiv nicht eindeutig bestimmbar.")
        return 2

    main_archive = unique_names.pop()
    if re.fullmatch(rf"{re.escape(HOST)}-\d{{4}}-\d{{2}}-\d{{2}}_\d{{2}}-\d{{2}}-\d{{2}}", main_archive):
        archive = HOST + "-Fallback-" + main_archive[len(HOST + "-"): ]
    else:
        archive = main_archive + "-fallback"

    print(f"Hauptarchiv: {main_archive}")

    sources = ["/./" + str(path).lstrip("/") for path in files]
    env = borg_environment()

    print(f"===== FALLBACK-ARCHIV: {archive} =====", flush=True)

    # Repository erfolgreich abfragen, bevor ein Archiv erstellt wird.
    existing = subprocess.run(
        [BORG, "list", "--short", REPO],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    if existing.returncode != 0:
        print("FEHLER: Archivliste konnte nicht gelesen werden.")
        print(existing.stderr.strip())
        return 2

    archive_names = set(existing.stdout.splitlines())

    if archive in archive_names:
        print(f"FEHLER: Fallback-Archiv existiert bereits: {archive}")
        return 2

    status = subprocess.call(
        [BORG, "create", "--stats", "--compression", "lz4",
         f"{REPO}::{archive}", *sources],
        env=env,
    )

    if status != 0:
        print(f"Nachsicherung fehlgeschlagen: Borg-Status {status}")
        return 1

    print("===== WIEDERHERSTELLUNG PRÜFEN =====", flush=True)

    verified = verify_archive(archive, files, expected, env)

    print(f"Verifiziert: {verified}/{len(files)}")
    print(f"Andere, nicht behobene Fehler: {len(other_errors)}")
    print(f"Fallback-Archiv: {archive}")

    return 0 if verified == len(files) else 1


if __name__ == "__main__":
    import fcntl

    lock_path = Path(os.environ["MB_FALLBACK_LOCK"])
    lock_path.parent.mkdir(parents=True, exist_ok=True)

    with open(lock_path, "a+") as lock_file:
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("FEHLER: Eine Nachsicherung läuft bereits.")
            sys.exit(2)

        sys.exit(main())
