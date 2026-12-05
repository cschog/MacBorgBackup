#!/usr/bin/env python3
"""Fixed user launcher dispatches restoration checks into the immutable release."""
import json,os,re,sys
from pathlib import Path
BASE=Path('/Library/Application Support/MacBorgBackup')
script=Path(__file__).absolute()
if script==BASE/'engine/python/macborg-restore.py':
    try:
        release=json.loads((BASE/'installation.json').read_text())['release_id']
        if not isinstance(release,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,80}',release):raise ValueError('Invalid release')
        os.execv(sys.executable,[sys.executable,'-I',str(BASE/'versions'/release/'engine/python/macborg-restore.py'),*sys.argv[1:]])
    except (OSError,ValueError,KeyError) as exc:print(str(exc),file=sys.stderr);sys.exit(2)
sys.path.insert(0,str(script.parent))
from macborg.restore import main
sys.exit(main())
