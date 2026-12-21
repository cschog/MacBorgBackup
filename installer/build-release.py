#!/usr/bin/env python3
"""Build a versioned, inert macOS package. Never install or activate it."""
import argparse
import hashlib
import importlib.util
import json
import os
import plistlib
import re
import shutil
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
sys.path.insert(0,str(ROOT/'installer'))
from macborg.config import load, operational_issues
VERSION='0.7.9'
APP_VERSION=plistlib.loads((ROOT/'app/Info.plist').read_bytes())['CFBundleShortVersionString']

def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path,value): path.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n')

def assemble(profile, output, *, strict=False, build_package=True):
    profile=Path(profile)
    names=('host.json','includes.txt','excludes.txt')
    if any((profile.parent/name).is_symlink() for name in names): raise ValueError('Profile symlinks rejected')
    original={name:(profile.parent/name).read_bytes() for name in names}
    config=load(profile)
    from merlin_profile import render
    if config['host'] != 'Merlin': raise ValueError('Phase 1: Blackpearl packaging is deferred until Merlin acceptance')
    issues=operational_issues(config)
    if strict and issues: raise ValueError('Operational profile required: '+'; '.join(issues))
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='macborg-release-',dir='/private/tmp') as temporary:
        work=Path(temporary);version=work/'version';version.mkdir()
        for name in ('engine','installer'):
            shutil.copytree(ROOT/name,version/name,ignore=shutil.ignore_patterns('build','__pycache__','*.pyc','.DS_Store','._*'))
        (version/'config').mkdir();(version/'bin').mkdir()
        for name in names:(version/'config'/name).write_bytes(original[name])
        if any((profile.parent/name).read_bytes()!=original[name] for name in names):
            raise ValueError('Profile changed during release snapshot; rebuild required')
        copied=load(version/'config/host.json')
        if copied!=config: raise ValueError('Release configuration changed during validation')
        shutil.copyfile(ROOT/'config/schema.json',version/'config/schema.json')
        render(config, version/'config/host.json', version/'config')
        for filename,target in [('CoreGateway.swift','macborg-snapshot'),('MaintenanceLock.swift','macborg-maintenance')]:
            sources=[str(ROOT/'installer/native'/filename)]
            subprocess.run(['/usr/bin/xcrun','swiftc','-swift-version','6','-target','arm64-apple-macosx14.0',
                            '-module-cache-path',str(work/'ModuleCache'),*sources,'-o',str(version/'bin'/target)],check=True)
        from macborg.automation import launch_agent
        (version/'installer/launchd').mkdir(exist_ok=True)
        import plistlib
        (version/'installer/launchd/scheduler.plist').write_bytes(plistlib.dumps(launch_agent(config)))
        # Only the protected gateway is granted. Its argv validation and clean execenv are mandatory.
        policy=('# Managed by MacBorgBackup; root gateway validates every argument.\n'
                'Cmnd_Alias MACBORG_SNAPSHOT = /Library/Application\\ Support/MacBorgBackup/bin/macborg-snapshot\n'
                f'{config["user"]} ALL=(root) NOPASSWD: NOSETENV: MACBORG_SNAPSHOT\n')
        (version/'installer/macborgbackup.sudoers').write_text(policy)
        files={str(p.relative_to(version)):digest(p) for name in ('engine','bin','config') for p in sorted((version/name).rglob('*')) if p.is_file()}
        seed_files={str(p.relative_to(version)):digest(p) for p in sorted(version.rglob('*')) if p.is_file()}
        seed=hashlib.sha256(json.dumps(seed_files,sort_keys=True).encode()).hexdigest()[:12]
        release_id=VERSION+'-'+seed
        receipt={'schema_version':1,'version':VERSION,'release_id':release_id,'host':config['host'],
                 'config_digest':digest(version/'config/host.json'),'files':files}
        write(version/'installation-template.json',receipt)
        write(version/'acceptance-template.json',{'schema_version':1,'release_id':release_id,'config_digest':receipt['config_digest'],
                                                 'hardware_reviewed':False,'restore_reviewed':False,'legacy_reviewed':False,'backup_authorized':False})
        write(version/'manifest.json',{'schema_version':1,'release_id':release_id,'version':VERSION,'host':config['host'],
                                       'operational_ready':not issues,'issues':issues,'package_signed':False,'activation':'manual-only','backup_core':'merlin-shell-reference','acceptance':'pending-real-tests'})
        # No symlinks or executable Python/third-party programs in privileged activation.
        for path in version.rglob('*'):
            if path.is_symlink():raise ValueError('Release symlink rejected')
            path.chmod(0o755 if path.is_dir() or path.suffix=='.sh' or path.parent.name=='bin' else 0o644)
        sums=''.join(f'{digest(p)}  {p.relative_to(version)}\n' for p in sorted(version.rglob('*')) if p.is_file())
        (version/'SHA256SUMS').write_text(sums)
        payload=work/'payload'
        destination=payload/'Library/Application Support/MacBorgBackup/versions'/release_id
        destination.parent.mkdir(parents=True);shutil.copytree(version,destination)
        package=output/f'MacBorgBackup-{config["host"]}-{release_id}.pkg'
        if build_package:
            gui_launcher=output/'Start-MacBorgBackup.command'
            shutil.copyfile(ROOT/'app/Tools/Start-MacBorgBackup.command',gui_launcher)
            gui_launcher.chmod(0o755)
            subprocess.run(['/usr/bin/pkgbuild','--root',str(payload),'--ownership','recommended',
                            '--identifier','de.macborgbackup.engine.'+re.sub(r'[^a-z0-9.-]','-',config['host'].lower())+'.r'+seed,
                            '--version',VERSION,'--install-location','/',str(package)],check=True)
            write(package.with_suffix('.review.json'),{'schema_version':1,'package':package.name,'sha256':digest(package),
                                                      'release_id':release_id,'operational_ready':not issues,'issues':issues,
                                                      'app_version':APP_VERSION,'engine_version':__import__('macborg',fromlist=['__version__']).__version__,
                                                      'signed':False,'installs_only':str(destination.relative_to(payload)),
                                                      'activation':'not performed; explicit protected activation required'})
            launcher=output/('Start-'+config['host']+'-Manual.command')
            launcher.write_text('#!/bin/bash\nset -euo pipefail\nPROJECT="$(cd "$(dirname "$0")/.." && pwd)"\nset +e\n/opt/homebrew/bin/python3 -I "$PROJECT/installer/manual-setup.py" --project "$PROJECT" --host '+shlex.quote(config['host'])+'\nresult=$?\nprintf "\\nBeendet (Code %s). Enter zum Schließen.\\n" "$result"\nread -r _\nexit "$result"\n')
            launcher.chmod(0o755)
            write(output/('MacBorgBackup-'+config['host']+'-manual.json'),{
                'schema_version':1,'host':config['host'],'package':package.name,'release_id':release_id,
                'sha256':digest(package),'launcher_sha256':digest(launcher),
                'profile_files':{name:digest(version/'config'/name) for name in names}})
        else:
            dest=output/release_id;shutil.copytree(version,dest);package=dest
        return package

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--profile',required=True,type=Path)
    parser.add_argument('--output-dir',type=Path,default=ROOT/'releases')
    parser.add_argument('--strict',action='store_true')
    args=parser.parse_args()
    try:print(assemble(args.profile,args.output_dir,strict=args.strict))
    except (OSError,ValueError,subprocess.CalledProcessError) as exc:print(str(exc),file=sys.stderr);sys.exit(2)
