#!/usr/bin/env python3
"""Record explicit GUI review using only the installed protected activation script."""
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
INSTALL=Path('/Library/Application Support/MacBorgBackup')
sys.path.insert(0,str(INSTALL/'engine/python'))
from macborg.config import load
from macborg.deployment import inspect_installation
from macborg.legacy import ensure_quiet
from macborg.system import CommandError,Runner


def authorize(run=subprocess.run):
    if os.getuid()==0:raise CommandError('Als Standardbenutzer starten')
    path=INSTALL/'config/host.json'
    ready=inspect_installation(path)
    if not ready.get('can_dry_run'):raise CommandError('; '.join(ready.get('reasons',[])) or 'Installation nicht bereit')
    release=ready.get('release_id','')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,80}',release):raise CommandError('Ungültige aktive Version')
    config=load(path)
    status=json.loads((Path(config['state_dir'])/'status.json').read_text())
    expected={'schema_version':1,'host':config['host'],'mode':'--dry-run','phase':'finished','exit_code':0,
              'release_id':release,'config_digest':ready['config_digest']}
    if any(status.get(k)!=v for k,v in expected.items()) or status.get('warnings') or status.get('deferred'):
        raise CommandError('Erfolgreicher Snapshot-Test ohne Warnungen für die aktive Version erforderlich')
    ensure_quiet(config,Runner())
    command=shlex.join(['/bin/bash',str(INSTALL/'versions'/release/'installer/macborg-activate.sh'),
                        'authorize-backup','--hardware-reviewed','--restore-reviewed','--legacy-reviewed'])
    script='on run argv\nreturn do shell script (item 1 of argv) with administrator privileges\nend run'
    result=run(['/usr/bin/osascript','-e',script,command],capture_output=True,text=True)
    if result.returncode:
        raise CommandError('Backup-Freigabe fehlgeschlagen: '+(result.stderr or '').strip(),result.returncode)
    print('Manuelle Backup-Freigabe gespeichert. Kein Backup gestartet; Automatik unverändert.')


if __name__=='__main__':
    try:authorize()
    except (OSError,ValueError,KeyError,CommandError) as exc:
        print(str(exc),file=sys.stderr);sys.exit(getattr(exc,'code',2))
