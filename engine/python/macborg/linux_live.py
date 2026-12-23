"""Linux live-backup test boundary; no production repository or root operations.

Uses the established Borg options and shared status/restore/interpretation code.
Only a fresh, disposable local repo populated with synthetic data is supported.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from .linux_paths import RELEASE_ID
from .restore import verify
from .result import evaluate
from .status import atomic_json, lock, now, private_directory
from .system import CommandError, Runner

SAMPLE = b'MacBorgBackup Linux restore verification\n' * 128


def default_state():
    return Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state')) / 'macborgbackup-linux'


def readiness():
    binary = shutil.which('borg')
    return {'platform': 'Linux', 'borg': binary, 'mode': 'local-test',
            'ready': bool(binary) and os.getuid() != 0,
            'production_ready': False, 'snapshot_supported': False}


def create_args(repository, archive, sources, *, dry_run=False):
    """The known Merlin Borg flags, with Linux live paths. No shell expansion."""
    repository = Path(repository)
    if repository.resolve(strict=True) != repository or not repository.is_dir():
        raise ValueError('Canonical existing local repository required')
    if not re.fullmatch(r'Frodo-Test-[a-f0-9]{32}', archive):
        raise ValueError('Only a disposable test archive is permitted')
    if not sources:
        raise ValueError('No sources')
    canonical = []
    for source in map(Path, sources):
        if source.resolve(strict=True) != source or not source.is_dir():
            raise ValueError('Canonical existing source directory required')
        if source == repository or source.is_relative_to(repository) or repository.is_relative_to(source):
            raise ValueError('Source overlaps local repository')
        canonical.append(str(source))
    args = ['create', '--one-file-system', '--compression', 'lz4',
            '--checkpoint-interval', '600']
    args += ['--dry-run'] if dry_run else ['--stats', '--progress']
    return [*args, str(repository) + '::' + archive, *canonical]


class LocalConnection:
    def __init__(self, binary, repository, runner, env):
        self.c = {'programs': {'borg': binary}, 'repository': {'url': str(repository)}}
        self.r, self.env = runner, env

    def borg(self, args, *, capture=True):
        return self.r.run([self.c['programs']['borg'], *args], env=self.env,
                          capture=capture, timeout=120)

    def digest(self, archive, member, limit):
        return self.r.digest_stdout([self.c['programs']['borg'], 'extract', '--stdout',
                                     self.c['repository']['url'] + '::' + archive,
                                     'pf:' + member], env=self.env, limit=limit, timeout=60)


def run_local_test(state_dir, binary=None, *, runner_factory=Runner):
    """Create and verify an archive in a fresh temporary local repository.

    The archive, inputs and Borg cache are disposable; only private status and
    logs survive. An unencrypted repo is used exclusively for synthetic data.
    No user files, system directories, SSH, systemd or existing repos are read.
    """
    if os.getuid() == 0:
        raise CommandError('Der lokale Test darf nicht als root laufen.')
    state = private_directory(state_dir)
    logs = private_directory(state / 'logs')
    token = uuid.uuid4().hex
    status_path = state / 'status.json'
    log_path = logs / (token + '.log')
    status = dict(schema_version=1, run_id=token, host='Frodo', mode='local-test',
                  phase='preflight', started_at=now(), exit_code=None, warnings=[],
                  main_log=str(log_path), release_id=RELEASE_ID,
                  simulation=False, test_only=True, snapshot=False, archive_created=False,
                  archive=None, restore_verified=False, dry_run_passed=False,
                  production_ready=False)
    with lock(state) as fd, log_path.open('x') as log:
        def save(**fields):
            status.update(fields)
            atomic_json(status_path, status)

        def note(message):
            log.write(message + '\n')
            log.flush()

        code, borg_code = 2, None
        save()
        try:
            if not binary:
                binary = shutil.which('borg')
            if not binary or not Path(binary).is_absolute() or not os.access(binary, os.X_OK):
                raise CommandError('Borg ist nicht installiert oder nicht ausführbar.')
            with tempfile.TemporaryDirectory(prefix='local-test-', dir=state) as directory:
                root = Path(directory).resolve()
                source = root / 'source'
                source.mkdir(mode=0o700)
                reference = source / 'restore-sample.txt'
                reference.write_bytes(SAMPLE)
                repository = root / 'repository'
                env = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'HOME': str(root),
                       'XDG_CACHE_HOME': str(root / 'cache'), 'XDG_CONFIG_HOME': str(root / 'config'),
                       'BORG_BASE_DIR': str(root / 'borg'), 'BORG_EXIT_CODES': 'legacy'}
                runner = runner_factory(log)
                runner.lock_fd = fd
                connection = LocalConnection(binary, repository, runner, env)
                version = connection.borg(['--version'])
                if version.returncode or not re.fullmatch(r'borg 1\.[24]\.\d+[^\s]*', version.stdout.strip()):
                    raise CommandError('Für diesen Test wird Borg 1.2.x oder 1.4.x benötigt.')
                save(borg_version=version.stdout.strip())
                note('Lokaler Test mit synthetischen Dateien (Live-Sicherung, kein Snapshot).')
                if connection.borg(['init', '--encryption=none', str(repository)]).returncode:
                    raise CommandError('Test-Repository konnte nicht initialisiert werden.')
                archive = 'Frodo-Test-' + token
                save(phase='borg', planned_archive=archive)
                dry = connection.borg(create_args(repository, archive, [source], dry_run=True), capture=False)
                if dry.returncode:
                    code = dry.returncode if dry.returncode > 0 else 128 - dry.returncode
                    raise CommandError('Dry-Run nicht fehlerfrei; kein echtes Testarchiv angelegt.', code)
                save(dry_run_passed=True)
                result = connection.borg(create_args(repository, archive, [source]), capture=False)
                borg_code = result.returncode if result.returncode >= 0 else 128 - result.returncode
                code = borg_code
                if borg_code >= 2:
                    raise CommandError('Borg konnte das Testarchiv nicht erstellen.', code)
                info = connection.borg(['info', '--json', str(repository) + '::' + archive])
                if info.returncode:
                    raise CommandError('Testarchiv nicht durch borg info bestätigt.')
                archives = json.loads(info.stdout)['archives']
                if len(archives) != 1 or archives[0]['name'] != archive:
                    raise CommandError('Testarchiv nicht eindeutig bestätigt.')
                save(archive=archive, archive_created=True, phase='verification')
                proof = verify(connection, archive, str(reference).lstrip('/'), reference)
                save(restore_verified=True, restore_sha256=proof['sha256'], restore_bytes=proof['bytes'])
                if code == 1:
                    status['warnings'].append('Borg meldet Warnungen; Restore-Stichprobe hebt diese nicht auf.')
                note('SHA256-Restore-Stichprobe erfolgreich; kein Restore auf das Dateisystem.')
            note('Temporäres Repository und synthetische Dateien entfernt.')
        except (CommandError, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            code = exc.code if isinstance(exc, CommandError) else 2
            status['error'] = str(exc)
            note('Test nicht vollständig bestanden: ' + str(exc))
        except KeyboardInterrupt:
            code = 130
            status['error'] = 'Test abgebrochen.'
        finally:
            log.flush()
            assessment = evaluate(log_path.read_text(errors='replace'), code)
            # Linux has no qualified snapshot fallback. Never promote warning 1.
            assessment['result_status'] = 'OK' if code == 0 else 'WARNUNG' if code == 1 else 'FEHLER'
            assessment['borg_exit_code'] = borg_code
            status.update(assessment)
            save(phase='finished', finished_at=now(), exit_code=code,
                 summary='Lokaler Test erfolgreich.' if code == 0 else 'Lokaler Test nicht fehlerfrei.')
    return status
