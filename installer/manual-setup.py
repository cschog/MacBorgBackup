#!/usr/bin/env python3
"""Install-only standard-user workflow. Never execute this project script as root."""
import argparse,os,re,sys,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg.commissioning import interactive
from macborg.system import CommandError
p=argparse.ArgumentParser();p.add_argument('--project',required=True,type=Path);p.add_argument('--host',required=True);a=p.parse_args()
try:
    if os.getuid()==0 or a.project.resolve()!=ROOT or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*',a.host):raise CommandError('Als Standardbenutzer aus dem passenden Projekt starten')
    interactive(ROOT,a.host)
except (OSError,ValueError,KeyError,CommandError,subprocess.SubprocessError) as exc:
    print('\n'+str(exc),file=sys.stderr);sys.exit(getattr(exc,'code',2))
except (KeyboardInterrupt,EOFError):print('\nAbgebrochen. Keine weiteren Installationsschritte werden gestartet.');sys.exit(130)
