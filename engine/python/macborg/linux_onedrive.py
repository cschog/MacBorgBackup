"""Consistent, private SQLite copy of the OneDrive sync database.

Never delete OneDrive state or overwrite the live database. The managed
wrapper briefly pauses the known user service, with a timed restart fallback.
"""
import hashlib
import os
import sqlite3
import stat
import subprocess
import uuid
import tempfile
import time
from contextlib import closing
from pathlib import Path

from .status import private_directory
from .system import CommandError

LIVE = Path('.config/onedrive/items.sqlite3')
STAGED = Path('.config/macborgbackup-linux/inventory/onedrive-items.sqlite3')
LIVE_FILES = tuple(Path(str(LIVE) + suffix) for suffix in ('', '-wal', '-shm', '-journal'))


def excluded(relative, entries):
    return any(relative == Path(entry) or Path(entry) in relative.parents for entry in entries)


def digest_file(path):
    digest = hashlib.sha256()
    size = 0
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def prepare_snapshot(home, excludes, *, timeout=120):
    home = Path(home)
    source = home / LIVE
    target = home / STAGED
    # Explicit user exclusions are not overridden; stale staging is excluded by caller.
    if excluded(LIVE, excludes):
        return None
    if not source.exists() and not source.is_symlink():
        if any((home / path).exists() or (home / path).is_symlink() for path in LIVE_FILES[1:]):
            raise CommandError('OneDrive-Datenbank fehlt, Journaldatei vorhanden.')
        return None
    if excluded(STAGED, excludes):
        raise CommandError('OneDrive-Sicherungskopie liegt in einem ausgeschlossenen Ordner.')
    if source.resolve() != source or not stat.S_ISREG(source.lstat().st_mode) or source.stat().st_uid != os.getuid():
        raise CommandError('OneDrive-Datenbank ist keine eigene reguläre Datei.')
    if target.parent.resolve() != target.parent:
        raise CommandError('OneDrive-Sicherungsordner ist ein symbolischer Link.')
    private_directory(target.parent)
    if target.exists() or target.is_symlink():
        info = target.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
            raise CommandError('Unsichere OneDrive-Sicherungsdatei.')
    deadline = time.monotonic() + timeout

    def progress(*_):
        if time.monotonic() > deadline:
            raise CommandError('Zeitlimit für die OneDrive-Datenbankkopie erreicht.')

    try:
        with tempfile.TemporaryDirectory(prefix='.onedrive-copy-', dir=target.parent) as temp:
            path = Path(temp) / 'items.sqlite3'
            path.touch(mode=0o600)
            with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True, timeout=2)) as src:
                with closing(sqlite3.connect(path, timeout=2)) as dst:
                    src.backup(dst, pages=128, progress=progress, sleep=0.1)
                    if dst.execute('PRAGMA journal_mode=DELETE').fetchone()[0].lower() != 'delete':
                        raise CommandError('OneDrive-Kopie konnte nicht als Einzeldatei abgeschlossen werden.')
                    if dst.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                        raise CommandError('Integritätsprüfung der OneDrive-Kopie fehlgeschlagen.')
            digest, size = digest_file(path)
            os.replace(path, target)
            return {'member': str(target).lstrip('/'), 'reference': str(target),
                    'sha256': digest, 'bytes': size, 'sqlite_verified': True,
                    'archive_verified': False}
    except (OSError, sqlite3.Error) as exc:
        raise CommandError('Konsistente OneDrive-Datenbankkopie fehlgeschlagen: ' + str(exc)) from exc


def extra_excludes(snapshot):
    # Exclude mutable originals ONLY when a fresh, checked copy exists.
    # Otherwise skip an old generated copy, never silently skip the live database.
    return LIVE_FILES if snapshot else (STAGED,)


class OneDriveService:
    """Only the fixed, unprivileged user unit; no sudo or arbitrary commands."""
    UNIT = 'onedrive.service'
    SYSTEMCTL = '/usr/bin/systemctl'
    SYSTEMD_RUN = '/usr/bin/systemd-run'

    @staticmethod
    def _run(args, timeout=60):
        try:
            return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            raise CommandError('OneDrive-Dienststeuerung fehlgeschlagen: ' + str(exc)) from exc

    def state(self):
        result = self._run([self.SYSTEMCTL, '--user', 'show', self.UNIT,
                            '--property=LoadState,ActiveState,SubState'])
        fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
        if fields.get('LoadState') == 'not-found':
            return 'absent'
        if result.returncode or fields.get('LoadState') != 'loaded':
            raise CommandError('OneDrive-Benutzerdienst nicht zuverlässig prüfbar.')
        state = fields.get('ActiveState')
        if state == 'active' and fields.get('SubState') == 'running':
            return 'active'
        if state == 'inactive':
            return 'inactive'
        raise CommandError('OneDrive-Benutzerdienst in unerwartetem Zustand: ' + str(state))

    def arm_restart(self):
        name = 'macborg-onedrive-resume-' + uuid.uuid4().hex
        result = self._run([self.SYSTEMD_RUN, '--user', '--unit='+name, '--on-active=5min',
                            '--timer-property=AccuracySec=1s', self.SYSTEMCTL, '--user',
                            'start', self.UNIT])
        if result.returncode:
            raise CommandError('OneDrive-Notfallneustart nicht eingerichtet. OneDrive bleibt unverändert.')
        timer = name + '.timer'
        check = self._run([self.SYSTEMCTL, '--user', 'is-active', timer])
        if check.returncode or check.stdout.strip() != 'active':
            raise CommandError('Notfalltimer nicht aktiv. OneDrive wird nicht angehalten.')
        return timer

    def stop(self):
        result = self._run([self.SYSTEMCTL, '--user', 'stop', self.UNIT])
        if result.returncode or self.state() != 'inactive':
            raise CommandError('OneDrive konnte nicht kontrolliert angehalten werden.')

    def start(self):
        result = self._run([self.SYSTEMCTL, '--user', 'start', self.UNIT])
        if result.returncode or self.state() != 'active':
            raise CommandError('OneDrive-Neustart nicht bestätigt; Notfalltimer bleibt aktiv. Dienststatus prüfen.')

    def disarm_restart(self, timer):
        result = self._run([self.SYSTEMCTL, '--user', 'stop', timer])
        if result.returncode:
            # Timer may already have fired. If it is gone/inactive, that's fine.
            check = self._run([self.SYSTEMCTL, '--user', 'is-active', timer])
            if check.stdout.strip() not in ('inactive', 'unknown', 'failed'):
                raise CommandError('OneDrive läuft, aber Notfalltimer konnte nicht deaktiviert werden.')


def prepare_managed_snapshot(home, excludes, *, service=None, note=lambda _: None):
    home = Path(home)
    source = home / LIVE
    if excluded(LIVE, excludes) or (not source.exists() and not source.is_symlink()):
        return prepare_snapshot(home, excludes)
    service = service or OneDriveService()
    # Do not start a client that the user had intentionally left stopped.
    if service.state() != 'active':
        return prepare_snapshot(home, excludes)
    timer = service.arm_restart()  # Fail before touching the service if fallback unavailable.
    try:
        note('OneDrive: Benutzerdienst kurz anhalten.')
        service.stop()
        result = prepare_snapshot(home, excludes)
    finally:
        # Even if stop itself failed or the copy raised an exception, restore
        # the previous running state. If start fails, keep the backup timer.
        service.start()
        note('OneDrive: Benutzerdienst wieder aktiv.')
        service.disarm_restart(timer)
    if result:
        result['service_resumed'] = True
    return result
