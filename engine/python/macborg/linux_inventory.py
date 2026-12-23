"""Read-only Linux recovery inventory; local private JSON, no config secrets.

This is an inventory, not a backup of /etc and not a restore script. No package
installation, service changes, database access, remote calls or sudo.
"""
import os
import platform
import pwd
import shutil
import subprocess
from pathlib import Path

from .status import atomic_json, lock, now, private_directory
from .system import CommandError, Runner

COMMANDS = {
    'apt_manual': ('apt-mark', 'showmanual'),
    'dpkg_packages': ('dpkg-query', '-W', '-f=${binary:Package}\t${Version}\t${db:Status-Abbrev}\\n'),
    'flatpak_apps': ('flatpak', 'list', '--app', '--columns=application:f,origin:f,installation:f,arch:f,branch:f'),
    'system_units': ('systemctl', 'list-unit-files', '--type=service,timer', '--no-pager', '--no-legend', '--full'),
    'user_units': ('systemctl', '--user', 'list-unit-files', '--type=service,timer', '--no-pager', '--no-legend', '--full'),
    'disks': ('lsblk', '-J', '-o', 'NAME,TYPE,FSTYPE,SIZE,UUID,PARTUUID,MOUNTPOINTS'),
}
OPTIONAL = {'flatpak_apps'}


def collect(state_dir, *, runner=None):
    if os.getuid() == 0:
        raise CommandError('Systeminventar als normaler Benutzer erstellen.')
    state = private_directory(state_dir)
    env = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'HOME': str(Path.home()),
           'SYSTEMD_PAGER': 'cat', 'SYSTEMD_COLORS': '0'}
    for key in ('XDG_RUNTIME_DIR', 'DBUS_SESSION_BUS_ADDRESS', 'XDG_DATA_HOME', 'XDG_CONFIG_HOME'):
        if key in os.environ:
            env[key] = os.environ[key]
    runner = runner or Runner()
    details = platform.freedesktop_os_release()
    user = pwd.getpwuid(os.getuid())
    inventory = {'schema_version': 1, 'created_at': now(), 'host': platform.node(),
                 'os': {k: details.get(k) for k in ('ID', 'VERSION_ID', 'PRETTY_NAME')},
                 'kernel': platform.release(), 'architecture': platform.machine(),
                 'user': {'name': user.pw_name, 'uid': user.pw_uid, 'gid': user.pw_gid},
                 'sections': {}, 'complete': True, 'configuration_files_backed_up': False}
    # Separate operation lock prevents overlapping inventory writes without
    # reusing or disturbing a productive backup process lock.
    directory = private_directory(state / 'inventory')
    with lock(directory):
        for name, args in COMMANDS.items():
            binary = shutil.which(args[0], path=env['PATH'])
            if not binary:
                status = 'not_installed' if name in OPTIONAL else 'unavailable'
                inventory['sections'][name] = {'status': status}
                if status == 'unavailable':
                    inventory['complete'] = False
                continue
            try:
                output = runner.capture_stdout([binary, *args[1:]], env=env, limit=2*1024*1024, timeout=30)
                inventory['sections'][name] = {'status': 'ok', 'data': output}
            except (CommandError, OSError, UnicodeError, subprocess.SubprocessError) as exc:
                inventory['sections'][name] = {'status': 'unavailable', 'error': str(exc)}
                inventory['complete'] = False
        atomic_json(state / 'recovery-inventory.json', inventory)
    return inventory
