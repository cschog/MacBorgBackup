#!/usr/bin/env python3
"""User entry point. The fixed installed launcher dispatches to immutable version code."""
import json
import os
import re
import sys
from pathlib import Path
BASE=Path('/Library/Application Support/MacBorgBackup')
script=Path(__file__).absolute()
if script == BASE/'engine/python/macborg-wake-dispatch.py' and '--validate' not in sys.argv:
    try:
        receipt=json.loads((BASE/'installation.json').read_text())
        release=receipt['release_id']
        if not isinstance(release,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,80}',release):
            raise ValueError('Invalid active release')
        target=BASE/'versions'/release/'engine/python/macborg-wake-dispatch.py'
        os.execv(sys.executable,[sys.executable,'-I',str(target),*sys.argv[1:]])
    except (OSError,ValueError,KeyError) as exc:
        print(str(exc),file=sys.stderr);sys.exit(2)
sys.path.insert(0,str(script.parent))
from macborg.wake_dispatch import main
sys.exit(main())
