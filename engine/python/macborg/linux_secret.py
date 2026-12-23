"""Opt-in local plaintext Borg credential. Never stored in a project/profile.

This protects against other unprivileged user accounts, not root, malicious
processes running as this user, or an offline unencrypted disk attacker.
"""
import os
import stat
import tempfile
from pathlib import Path

from .status import private_directory

SECRET_RELATIVE_DIR = '.config/macborgbackup-linux/secrets'
MAX_BYTES = 1024


def secret_path(home=None):
    return (home or Path.home()).resolve() / SECRET_RELATIVE_DIR / 'borg-passphrase'


def _check_dir(directory, create=False):
    if directory.resolve() != directory:
        raise ValueError('Passwortverzeichnis darf kein symbolischer Link sein.')
    if create:
        private_directory(directory.parent)
        private_directory(directory)
    else:
        for path in (directory.parent,directory):
            info=path.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
                raise ValueError('Passwortverzeichnis muss dem Benutzer gehören und privat sein (0700).')


def _check_file(info):
    if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1
            or stat.S_IMODE(info.st_mode) not in (0o600,0o400)):
        raise ValueError('Passwortdatei muss eine eigene reguläre Datei mit 0600/0400 sein.')


def validate(value):
    if not isinstance(value,str):raise ValueError('Ungültige Borg-Passphrase.')
    data=value.encode('utf-8')
    if not data or len(data)>MAX_BYTES or b'\n' in data or b'\r' in data or b'\x00' in data:
        raise ValueError('Passphrase darf nicht leer sein oder Zeilenumbrüche enthalten.')
    return data


def available(home=None):
    path=secret_path(home)
    try:
        _check_dir(path.parent)
        _check_file(path.lstat())
    except FileNotFoundError:
        return False
    return True


def read(home=None):
    path=secret_path(home)
    if not available(home):return None
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as stream:
        _check_file(os.fstat(stream.fileno()))
        data=stream.read(MAX_BYTES+1)
    value=data.decode('utf-8')
    validate(value)
    return value


def save(value,home=None):
    data=validate(value);path=secret_path(home)
    _check_dir(path.parent,create=True)
    if path.exists() or path.is_symlink():_check_file(path.lstat())
    fd,tmp=tempfile.mkstemp(prefix='.passphrase-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:
            os.fchmod(stream.fileno(),0o600)
            stream.write(data);stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def remove(home=None):
    path=secret_path(home)
    if available(home):path.unlink()
