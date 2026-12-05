#!/usr/bin/env python3
"""Read-only commissioning availability report for the native app."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from macborg.commissioning import report
p=argparse.ArgumentParser();p.add_argument('--project',required=True,type=Path);p.add_argument('--config',required=True,type=Path)
a=p.parse_args();print(json.dumps(report(a.project,a.config),ensure_ascii=False))
