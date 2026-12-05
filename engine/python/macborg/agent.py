"""Shared user orchestrator with locked automatic calendar decisions."""
import argparse
import json
import os
import pwd
import signal
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from . import backup
from .deployment import require_runtime, sha256
from . import __version__
from .scheduler import AutomaticRun, note_manual_success
from .conditions import read_conditions
from .config_backup import save as save_config
from .fallback import supplement
from .mail import submit as submit_mail
from .config import load, operational, ConfigError
from .docker import Docker
from .snapshot import Snapshots
from .ssh import Connection, recover_connections
from .status import atomic_json, lock, now, private_directory
from .system import CommandError, Runner
from .volumes import discover, Deferred

def execute(config, config_path, mode, runner, snapshots_factory=Snapshots, docker_factory=Docker, connection_factory=Connection, config_digest=None, release_id=None, runtime_check=None, automatic_factory=None):
    state_dir = private_directory(config['state_dir'])
    logs = private_directory(config['log_dir'])
    with lock(state_dir) as lock_fd:
        if runtime_check is not None: runtime_check()
        runner.lock_fd = lock_fd
        run_id = uuid.uuid4().hex
        automatic = automatic_factory(state_dir) if automatic_factory else None
        if automatic is not None:
            def recover_pending():
                if (state_dir/'docker-recovery.json').exists() or Path('/private/var/MacBorgBackup/session').exists():
                    with open(logs/(run_id+'-recovery.log'),'x') as recovery_log:
                        runner.log=recovery_log
                        try:
                            snapshots_factory(config_path,runner,run_id).recover()
                            docker_factory(config,runner,state_dir/'docker-recovery.json').restore()
                        finally:runner.log=None
            automatic.recover(recover_pending)
            automatic.flush_reports(lambda:submit_mail(config,None))
            if not automatic.prepare(run_id):
                print(json.dumps(automatic.journal['last_decision'],ensure_ascii=False))
                return 0
        status = {'schema_version': 1, 'run_id': run_id, 'host': config['host'], 'mode': mode,
                  'release_id': release_id, 'engine_version': __version__, 'config_digest': config_digest, 'phase': 'preflight', 'started_at': now(), 'exit_code': None, 'warnings': [],
                  'main_log': str(logs / (run_id + '.log')), 'fallback_log': None,
                  'fallback': {'state': 'disabled'}, 'mail': {'state': 'disabled'}}
        docker = docker_factory(config, runner, state_dir / 'docker-recovery.json')
        snapshots = snapshots_factory(config_path, runner, run_id)
        snapshots.config_digest = config_digest
        connection = None
        guard = None
        code = 2
        with open(status['main_log'], 'x', encoding='utf-8') as log:
            runner.log = log
            atomic_json(state_dir / 'status.json', status)
            try:
                operational(config)
                if mode != '--check':
                    from .legacy import ensure_quiet
                    ensure_quiet(config, runner)
                # Journals are recovered before starting a new state-changing run.
                # --check reports pending recovery without mutating Docker or APFS.
                if mode == '--check':
                    if (state_dir / 'docker-recovery.json').exists():
                        raise CommandError('Docker recovery pending; run --once or --dry-run')
                else:
                    snapshots.recover()
                    docker.restore()
                    recover_connections(config, runner, state_dir)
                available, warnings = discover(runner, config['volumes'])
                status['warnings'] += warnings
                status['docker_before'] = docker.probe()
                with tempfile.TemporaryDirectory(prefix='ssh-', dir=state_dir) as work:
                    # Control socket paths on macOS have a small system limit.
                    socket = Path(work) / 's'
                    if len(os.fsencode(socket)) >= 104:
                        raise CommandError('state_dir too long for SSH ControlSocket')
                    connection = connection_factory(config, runner, socket)
                    try:
                        connection.open()
                        if mode == '--check':
                            code = 1 if warnings else 0
                        else:
                            if automatic is not None: automatic.before_backup()
                            guard = runner.start_sleep_guard()
                            if config.get('config_backup', {}).get('enabled', False):
                                status['phase'] = 'config-backup'
                                atomic_json(state_dir / 'status.json', status)
                                status['config_backup'] = save_config(config, config_path)
                            status['phase'] = 'docker-prepare'
                            atomic_json(state_dir / 'status.json', status)
                            docker.prepare()
                            status['phase'] = 'snapshots'
                            mounts = snapshots.begin(available)
                            status['snapshots'] = mounts
                            missing = [v['id'] for i, v, _ in available if i not in mounts]
                            status['warnings'] += ['Optional snapshot unavailable: ' + v for v in missing]
                            docker.restore()
                            status['phase'] = 'borg'
                            archive = config['host'] + '-' + datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
                            status['archive'] = archive if mode != '--dry-run' else None
                            log.write('Archivname: ' + archive + '\n'); log.flush()
                            atomic_json(state_dir / 'status.json', status)
                            code = backup.create(connection, config, available, mounts, config_path, work, archive, mode == '--dry-run')
                            status['main_exit_code'] = code
                            if code == 1 and mode != '--dry-run' and config['fallback']['enabled']:
                                status['phase'] = 'fallback'
                                status['fallback_log'] = str(logs / (run_id + '-fallback.log'))
                                atomic_json(state_dir / 'status.json', status)
                                log.flush()
                                with open(status['fallback_log'], 'x', encoding='utf-8') as fallback_log:
                                    runner.log = fallback_log
                                    try:
                                        status['fallback'] = supplement(connection, config, archive, status['main_log'], available, mounts)
                                    finally:
                                        runner.log = log
                                # Successful supplement never erases a main warning.
                                code = max(code, status['fallback']['exit_code'])
                            if status['warnings'] and code == 0:
                                code = 1
                    finally:
                        if connection:
                            connection.close()
            except Deferred as exc:
                status['deferred'] = True
                status['error'] = str(exc)
                code = exc.code
            except (CommandError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
                status['error'] = str(exc)
                code = getattr(exc, 'code', 2)
            except KeyboardInterrupt:
                status['error'] = 'Interrupted; cleanup requested'
                code = 130
            finally:
                # A second signal must not interrupt controlled cleanup.
                old = {}
                if __import__('threading').current_thread() is __import__('threading').main_thread():
                    for sig in (signal.SIGINT, signal.SIGTERM):
                        old[sig] = signal.signal(sig, signal.SIG_IGN)
                try:
                    for action in (docker.restore, snapshots.end) if mode != '--check' else ():
                        try:
                            action()
                        except Exception as exc:
                            status['warnings'].append('Cleanup: ' + str(exc))
                            if code < 2:
                                code = 2
                    if guard:
                        try:
                            guard.terminate(); guard.wait(timeout=10)
                        except (OSError, subprocess.SubprocessError) as exc:
                            status['warnings'].append('Sleep guard cleanup: ' + str(exc))
                            if code < 2:
                                code = 2
                    status.update(phase='finished', finished_at=now(), exit_code=code)
                    status['backup_exit_code'] = code
                    if mode not in ('--check', '--dry-run') and config['mail']['enabled']:
                        try:
                            status['mail'] = submit_mail(config, status)
                            if status['mail']['pending'] and code == 0:
                                code = 1
                        except Exception as exc:
                            status['mail'] = {'state': 'error', 'error': str(exc)}
                            if code == 0: code = 1
                        status['exit_code'] = code
                    if automatic is not None:
                        try: automatic.finish(status)
                        except Exception as exc:
                            status['warnings'].append('Scheduler journal: '+str(exc))
                            status['exit_code']=max(2,status['exit_code']);code=status['exit_code']
                    elif mode=='--once':
                        try: note_manual_success(config,state_dir,status)
                        except Exception as exc:
                            status['warnings'].append('Daily success journal: '+str(exc))
                            status['exit_code']=max(2,status['exit_code']);code=status['exit_code']
                    log.write(json.dumps(status, ensure_ascii=False) + '\n')
                    atomic_json(state_dir / 'status.json', status)
                finally:
                    for sig, previous in old.items():
                        signal.signal(sig, previous)
        return code

def main(argv=None):
    parser = argparse.ArgumentParser(description='MacBorgBackup user agent (Spec 04)')
    parser.add_argument('--config', type=Path, default=Path('/Library/Application Support/MacBorgBackup/config/host.json'))
    parser.add_argument('mode', nargs='?', choices=['run'], default=None)
    group = parser.add_mutually_exclusive_group()
    for option in ('check', 'dry-run', 'once', 'validate'):
        group.add_argument('--' + option, action='store_true')
    parser.add_argument('--trigger', choices=__import__('macborg.scheduler',fromlist=['TRIGGERS']).TRIGGERS, default='interval')
    args = parser.parse_args(argv)
    authorised_runtime=False
    try:
        initial_digest = sha256(args.config)
        config = load(args.config)
        if sha256(args.config) != initial_digest: raise CommandError("Configuration changed during validation")
        if args.validate:
            print('Configuration structurally valid; open operational values are checked before backup.')
            return 0
        if os.geteuid() == 0 or pwd.getpwuid(os.getuid()).pw_name != config['user'] or str(Path.home()) != config['home']:
            raise CommandError('Run as the configured standard user with their home directory')
        mode = '--check' if args.check else '--dry-run' if args.dry_run else '--once' if args.once else 'run'
        release = require_runtime(args.config, mode)
        authorised_runtime=True
        def interrupted(signum, frame):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, interrupted)
        def unchanged_installation():
            current = require_runtime(args.config, mode)
            if current['release_id'] != release['release_id'] or current['config_digest'] != initial_digest:
                raise CommandError('Installation changed before acquiring the engine lock')
        from .shell_adapter import execute as execute_shell
        return execute_shell(config, args.config, mode, config_digest=initial_digest,
                             release_id=release['release_id'], runtime_check=unchanged_installation)
    except (ConfigError, CommandError, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        if authorised_runtime and mode=='run':
            try: atomic_json(private_directory(config['state_dir'])/'scheduler-error.json', {'schema_version':1,'at':now(),'error':str(exc),'exit_code':getattr(exc,'code',2)})
            except (OSError,ValueError,RuntimeError): pass
        print(str(exc), file=sys.stderr)
        return getattr(exc, 'code', 2)

if __name__ == '__main__':
    sys.exit(main())
