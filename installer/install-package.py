#!/usr/bin/env python3
"""Standard-user GUI entry point; root executes only Installer and protected activation."""
import argparse,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine/python'))
from macborg.commissioning import install_gui
from macborg.system import CommandError
p=argparse.ArgumentParser();p.add_argument('--host',required=True);a=p.parse_args()
try:print(install_gui(ROOT,a.host))
except (OSError,ValueError,KeyError,CommandError) as exc:print(str(exc),file=sys.stderr);sys.exit(getattr(exc,'code',2))
