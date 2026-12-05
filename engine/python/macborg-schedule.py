#!/usr/bin/env python3
"""Read-only plan or explicitly requested user automation management."""
import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
BASE=Path('/Library/Application Support/MacBorgBackup')
if Path(__file__).absolute()==BASE/'engine/python/macborg-schedule.py' and '--action' in sys.argv:
    try:
        release=json.loads((BASE/'installation.json').read_text())['release_id']
        if not isinstance(release,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,80}',release):raise ValueError('Invalid release')
        os.execv(sys.executable,[sys.executable,'-I',str(BASE/'versions'/release/'engine/python/macborg-schedule.py'),*sys.argv[1:]])
    except (OSError,ValueError,KeyError) as exc:print(str(exc),file=sys.stderr);sys.exit(2)
sys.path.insert(0,str(Path(__file__).resolve().parent))
from macborg.automation import report,manage
parser=argparse.ArgumentParser()
parser.add_argument('--config',required=True,type=Path)
parser.add_argument('--at',type=datetime.fromisoformat)
parser.add_argument('--scenario',choices=['due','before-time','closed','successful','paused'])
parser.add_argument('--action',choices=['register','unregister','pause','resume'])
args=parser.parse_args()
if args.action and (args.at or args.scenario):parser.error('Simulation and operational actions are separate')
try:
    value=manage(args.config,args.action) if args.action else report(args.config,now=args.at,scenario=args.scenario)
    print(json.dumps(value,ensure_ascii=False))
except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:print(str(exc),file=sys.stderr);sys.exit(getattr(exc,'code',2))
