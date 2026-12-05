#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from macborg.deployment import inspect_installation
parser=argparse.ArgumentParser(description='Offline deployment readiness; no root/SSH/APFS actions')
parser.add_argument('--config',required=True,type=Path)
args=parser.parse_args()
print(json.dumps(inspect_installation(args.config),ensure_ascii=False))
