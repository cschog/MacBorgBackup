"""Atomic user-owned archive of engine and public configuration, before snapshots."""
import os
import tarfile
import tempfile
from pathlib import Path
from .status import private_directory

def save(config, config_path):
    root = Path(__file__).resolve().parents[3]
    destination = private_directory(Path(config['home']) / '.config/MacBorgBackup')
    files = [(p, str(p.relative_to(root))) for p in (root / 'engine').rglob('*')
             if p.is_file() and p.suffix in ('.py', '.sh') and not p.is_symlink()]
    files += [(Path(config_path).parent / name, 'config/' + name) for name in ('host.json', 'includes.txt', 'excludes.txt')]
    files += [(root / 'config/schema.json', 'config/schema.json')]
    fd, temporary = tempfile.mkstemp(prefix='.config-', suffix='.tar.gz', dir=destination)
    os.close(fd)
    try:
        with tarfile.open(temporary, 'w:gz') as archive:
            for path, name in files:
                if path.is_symlink(): raise ValueError('Symlink in config backup')
                archive.add(path, arcname=name, recursive=False)
        with tarfile.open(temporary) as archive:
            if len(archive.getmembers()) != len(files): raise ValueError('Incomplete config archive')
        os.replace(temporary, destination / 'config.tar.gz')
    finally:
        if os.path.exists(temporary): os.unlink(temporary)
    return str(destination / 'config.tar.gz')
