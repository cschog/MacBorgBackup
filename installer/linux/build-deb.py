#!/usr/bin/env python3
"""Build a user-data-free Debian package from explicitly allowlisted source files."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg.linux_paths import LINUX_VERSION

PACKAGE='macborgbackup-linux'
FILES={
    'app/linux/main.py',
    'engine/python/macborg-linux-automatic.py',
    'engine/python/macborg-linux-mail.py',
    'engine/python/macborg-linux-remote.py',
    'engine/python/macborg-linux-test.py',
    'installer/linux/prepare-automation.py',
    'installer/linux/migrate-profile.py',
}


def build(destination):
    destination=Path(destination).resolve()
    destination.mkdir(parents=True,exist_ok=True)
    output=destination/f'{PACKAGE}_{LINUX_VERSION}_all.deb'
    with tempfile.TemporaryDirectory(prefix='macborg-deb-') as tmp:
        stage=Path(tmp)/'package'
        base=stage/'usr/lib/macborgbackup'
        for name in sorted(FILES):
            target=base/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ROOT/name,target)
        # Shared Python modules are needed for existing restore/status imports.
        package=base/'engine/python/macborg'
        package.mkdir(parents=True,exist_ok=True)
        for source in sorted((ROOT/'engine/python/macborg').glob('*.py')):
            if source.is_symlink():raise ValueError('Quellmodul ist symbolisch verlinkt.')
            shutil.copyfile(source,package/source.name)
        (base/'linux-package.json').write_text(json.dumps({'version':LINUX_VERSION,'platform':'linux'})+'\n')
        control=stage/'DEBIAN'
        control.mkdir()
        (control/'control').write_text(f'''Package: {PACKAGE}
Version: {LINUX_VERSION}
Section: utils
Priority: optional
Architecture: all
Maintainer: MacBorgBackup
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0, borgbackup (>= 1.2), borgbackup (<< 2~), openssh-client, systemd
Description: MacBorgBackup for Linux Mint
 Native GTK backup client with verified Borg Home backups to Legolas.
''')
        bin_dir=stage/'usr/bin'
        bin_dir.mkdir(parents=True)
        for name, script in {
            'macborgbackup':'app/linux/main.py',
            'macborgbackup-migrate':'installer/linux/migrate-profile.py',
            'macborgbackup-automatic':'engine/python/macborg-linux-automatic.py',
            'macborgbackup-mail':'engine/python/macborg-linux-mail.py',
            'macborgbackup-prepare-automation':'installer/linux/prepare-automation.py',
        }.items():
            path=bin_dir/name
            path.write_text(f'#!/bin/sh\nexec /usr/bin/python3 /usr/lib/macborgbackup/{script} "$@"\n')
            path.chmod(0o755)
        desktop=stage/'usr/share/applications/macborgbackup.desktop'
        desktop.parent.mkdir(parents=True)
        desktop.write_text('''[Desktop Entry]
Type=Application
Name=MacBorgBackup
Comment=Borg-Sicherung und Wiederherstellung
Exec=macborgbackup
Icon=macborgbackup
Terminal=false
Categories=Utility;Archiving;
StartupNotify=true
''')
        icon=stage/'usr/share/icons/hicolor/256x256/apps/macborgbackup.png'
        icon.parent.mkdir(parents=True)
        shutil.copyfile(ROOT/'app/linux/assets/macborgbackup.png',icon)
        doc=stage/'usr/share/doc'/PACKAGE
        doc.mkdir(parents=True)
        shutil.copyfile(ROOT/'app/linux/README.md',doc/'README.md')
        for path in stage.rglob('*'):
            if path.is_dir():path.chmod(0o755)
            elif path.parent!=bin_dir:path.chmod(0o644)
        subprocess.run(['dpkg-deb','--root-owner-group','--build',str(stage),str(output)],check=True)
    return output


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=ROOT/'releases')
    args=parser.parse_args()
    print(build(args.output_dir))


if __name__=='__main__':
    main()
