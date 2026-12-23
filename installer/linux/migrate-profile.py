#!/usr/bin/env python3
"""Move the active Frodo setup to the installed app without changing its identity."""
import argparse
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg.linux_remote import secure_file, load_profile, profile_digest
from macborg.linux_paths import local_profile
from macborg.linux_live import default_state
from macborg.status import private_directory, lock
from macborg.system import CommandError

spec=importlib.util.spec_from_file_location('prepare_automation',Path(__file__).with_name('prepare-automation.py'))
unit_module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(unit_module)
NAME=unit_module.NAME


def atomic_bytes(path, data, mode=0o600):
    fd,temp=tempfile.mkstemp(prefix='.macborg-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:
            os.fchmod(stream.fileno(),mode)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def import_profile(project, target):
    source=project/'config/Frodo/host.json'
    profile=load_profile(source)
    if target.parent.resolve()!=target.parent:
        raise CommandError('Konfigurationsverzeichnis ist ein symbolischer Link.')
    private_directory(target.parent)
    inputs={target:secure_file(source).read_bytes(),
            target.parent/'known_hosts':secure_file(source.parent/'known_hosts').read_bytes()}
    for path,data in inputs.items():
        if path.exists() or path.is_symlink():
            if secure_file(path).read_bytes()!=data:
                raise CommandError('Vorhandene abweichende Konfiguration wird nicht überschrieben: '+str(path))
    for path,data in inputs.items():
        if not path.exists():
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,'wb') as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
    if profile_digest(load_profile(target))!=profile_digest(profile):
        raise CommandError('Profilvergleich fehlgeschlagen.')
    return profile


def ctl(*args):
    p=subprocess.run(['/usr/bin/systemctl','--user',*args],capture_output=True,text=True,timeout=60)
    if p.returncode:
        raise CommandError('systemd: '+str(args[0])+': '+p.stderr.strip())
    return p.stdout.strip()


def state_of(unit):
    return ctl('show','--property=ActiveState','--value',unit)


def migration(project):
    if os.getuid()==0 or not (ROOT/'linux-package.json').is_file():
        raise CommandError('Migration nur aus der installierten App als normaler Benutzer starten.')
    project=Path(project).resolve(strict=True)
    target=local_profile()
    state=private_directory(default_state())
    unit_dir=Path.home()/'.config/systemd/user'
    old=unit_module.units(project,project/'config/Frodo/host.json')
    new=unit_module.units(ROOT,target)
    paths={name:unit_dir/name for name in old}
    present=[path.exists() or path.is_symlink() for path in paths.values()]
    if not any(present):
        with lock(state):
            import_profile(project,target)
        print('Profil übernommen. Kein bestehender Zeitgeber gefunden; nicht aktiviert.')
        return
    if not all(present) or unit_dir.resolve()!=unit_dir:
        raise CommandError('Unvollständige oder verlinkte Unit-Dateien, manuelle Prüfung erforderlich.')
    original={}
    for name,path in paths.items():
        info=path.lstat()
        if path.is_symlink() or info.st_uid!=os.getuid() or info.st_mode&0o022:
            raise CommandError('Unsichere Unit-Datei: '+name)
        value=path.read_text()
        if value not in (old[name],new[name]):
            raise CommandError('Abweichende Unit nicht überschrieben: '+name)
        original[name]=value
    if all(original[name]==new[name] for name in new):
        with lock(state):
            import_profile(project,target)
        print('Profil und Zeitgeber bereits migriert.')
        return
    service=NAME+'.service'; timer=NAME+'.timer'
    if state_of(service) not in ('inactive','failed'):
        raise CommandError('Ein Backup läuft oder startet. Nach Abschluss erneut versuchen.')
    timer_state=state_of(timer)
    if timer_state not in ('active','inactive'):
        raise CommandError('Unerwarteter Timerzustand.')
    was_active=timer_state=='active'
    if was_active:
        ctl('stop',timer)
    try:
        with lock(state):
            if state_of(service) not in ('inactive','failed'):
                raise CommandError('Ein Backup läuft. Migration auf später verschieben.')
            import_profile(project,target)
            try:
                for name,path in paths.items():
                    atomic_bytes(path,new[name].encode(),0o644)
                ctl('daemon-reload')
            except BaseException:
                for name,path in paths.items():
                    atomic_bytes(path,original[name].encode(),0o644)
                ctl('daemon-reload')
                raise
    finally:
        if was_active:
            ctl('start',timer)
    print('Profil und Zeitgeber auf installierte App umgestellt. Bestehende Freigaben bleiben erhalten.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--from-project',required=True,type=Path)
    args=parser.parse_args()
    try:
        migration(args.from_project)
    except (CommandError,OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as exc:
        print(str(exc),file=sys.stderr)
        return 2
    return 0


if __name__=='__main__':
    sys.exit(main())
