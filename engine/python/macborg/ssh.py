"""Per-run SSH master and guarded Borg repository identity check."""
import json
import re
import shlex
from .system import CommandError, checked, environment
from .volumes import Deferred

def available(result, message):
    if result.returncode:
        raise Deferred(message, result.returncode)
    return result

class Connection:
    def __init__(self, config, runner, socket):
        self.c, self.r, self.socket = config, runner, str(socket)
        self.active = False
        self.env = environment()
        ssh = ['/usr/bin/ssh', '-S', self.socket, '-o', 'ControlMaster=no', *self.options()]
        self.env['BORG_RSH'] = shlex.join(ssh)
        self.env['BORG_PASSCOMMAND'] = shlex.join(['/usr/bin/security', 'find-generic-password', '-a', config['user'], '-s', config['keychain_service'], '-w'])

    def options(self):
        return ['-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=10',
                '-o', 'ServerAliveInterval=30', '-o', 'ServerAliveCountMax=3',
                '-o', 'IdentitiesOnly=yes', '-i', self.c['ssh']['key_path']]

    def open(self):
        # Do not log the keychain result, even on failure.
        available(self.r.run(['/usr/bin/security', 'find-generic-password', '-a', self.c['user'], '-s', self.c['keychain_service'], '-w'], secret=True), 'Keychain unavailable')
        # Foreground child has an owner; do not reuse or delete another run's socket.
        available(self.r.run(['/usr/bin/ssh', '-M', '-N', '-f', '-o', 'ControlPersist=60', '-S', self.socket,
                            *self.options(), self.c['ssh']['alias']]), 'SSH unavailable')
        self.active = True
        version = checked(self.borg(['--version']), 'Borg version unavailable').stdout.strip()
        if not re.fullmatch(r'borg 1\.4\.[0-9]+(?:[a-zA-Z0-9.+-]*)?', version):
            raise CommandError('Borg 1.4.x required')
        info = available(self.borg(['info', '--json', self.c['repository']['url']]), 'Repository/guard unavailable')
        try:
            identity = json.loads(info.stdout)['repository']['id']
        except (ValueError, KeyError, TypeError) as exc:
            raise CommandError('Missing repository identity') from exc
        if identity.lower() != self.c['repository']['id'].lower():
            raise CommandError('Repository identity mismatch')

    def borg(self, args, capture=True):
        return self.r.run([self.c['programs']['borg'], *args], env=self.env, capture=capture, timeout=86400 if not capture else 60)

    def digest(self, archive, path, limit):
        return self.r.digest_stdout([self.c['programs']['borg'], 'extract', '--stdout',
                                     self.c['repository']['url'] + '::' + archive, 'pf:' + path],
                                    env=self.env, limit=limit)

    def close(self):
        if self.active:
            checked(self.r.run(['/usr/bin/ssh', '-S', self.socket, '-O', 'exit', self.c['ssh']['alias']]), 'SSH master cleanup failed')
            self.active = False


def recover_connections(config, runner, state_dir):
    """Called under engine lock, after orphan Borg has released its inherited lock."""
    import os
    import stat
    from pathlib import Path
    for directory in Path(state_dir).glob('ssh-*'):
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise CommandError('Unsafe old SSH directory')
        socket = directory / 's'
        if socket.exists():
            info = socket.lstat()
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
                raise CommandError('Unsafe old control socket')
            test = runner.run(['/usr/bin/ssh', '-S', str(socket), '-O', 'check', config['ssh']['alias']])
            if test.returncode == 0:
                checked(runner.run(['/usr/bin/ssh', '-S', str(socket), '-O', 'exit', config['ssh']['alias']]), 'Old SSH master could not be closed')
            # Only after checking/closing the master may its stale socket be removed.
            socket.unlink(missing_ok=True)
        (directory / 'excludes.runtime.txt').unlink(missing_ok=True)
        directory.rmdir()
