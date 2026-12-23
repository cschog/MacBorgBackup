#!/usr/bin/env python3
"""Install only the user's timer/service files. Do not start or enable them."""
import argparse
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME = 'macborgbackup-linux'


def quote(path):
    value = str(path)
    if any(ord(c) < 32 for c in value):
        raise ValueError('Ungültiger Pfad für systemd.')
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%').replace('$', '$$') + '"'


def units(root=ROOT, profile_path=None):
    script = root / 'engine/python/macborg-linux-automatic.py'
    profile = profile_path or (Path.home()/'.config/macborgbackup-linux/host.json' if (root/'linux-package.json').is_file() else root/'config/Frodo/host.json')
    return {
        NAME+'.service': f'''[Unit]
Description=MacBorgBackup Frodo - tägliche Sicherung

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 {quote(script)} --tick --profile {quote(profile)}
TimeoutStartSec=26h
UMask=0077
''',
        NAME+'.timer': '''[Unit]
Description=MacBorgBackup Frodo - Fälligkeit um 06:00 prüfen und nachholen

[Timer]
OnCalendar=*-*-* *:00/15:00 Europe/Berlin
OnStartupSec=2min
Persistent=true
WakeSystem=false
AccuracySec=30s
Unit=macborgbackup-linux.service

[Install]
WantedBy=timers.target
'''
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install', action='store_true', help='Units in Benutzerverzeichnis schreiben, nicht aktivieren')
    args = parser.parse_args()
    if not args.install:
        for name, content in units().items():
            print(f'===== {name} =====\n{content}')
        return
    if os.getuid() == 0:
        raise SystemExit('Nur als normaler Benutzer ausführen.')
    directory = Path.home()/'.config/systemd/user'
    directory.mkdir(parents=True, exist_ok=True)
    if directory.resolve() != directory:
        raise SystemExit('Systemd-Verzeichnis ist symbolisch verlinkt; nicht automatisch ändern.')
    values = units()
    for name, content in values.items():
        path = directory/name
        if path.is_symlink() or (path.exists() and path.read_text() != content):
            raise SystemExit('Vorhandene abweichende Unit nicht überschrieben: '+str(path))
    for name, content in values.items():
        path = directory/name
        if not path.exists():
            with path.open('x') as stream:
                stream.write(content)
    print('Unit-Dateien vorbereitet. Kein Timer aktiviert.')


if __name__ == '__main__':
    main()
