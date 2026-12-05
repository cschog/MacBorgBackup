#!/usr/bin/env python3
"""Offline config inspection for CLI and native app. Never contacts services."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from macborg.config import load
parser = argparse.ArgumentParser()
parser.add_argument('--config', required=True, type=Path)
parser.add_argument('--json', action='store_true')
args = parser.parse_args()
issues = []
valid = False
try:
    config = load(args.config)
    valid = True
    if config['repository']['id'] is None: issues.append('Repository-ID muss unabhängig geprüft und ergänzt werden.')
    if config['ssh']['key_path'] is None: issues.append('Pfad des bestehenden SSH-Schlüssels fehlt.')
    if not config['repository']['guard_verified']: issues.append('Nachweis des serverseitigen Datenträger-/Repository-Guards fehlt.')
except (OSError, ValueError, KeyError) as exc:
    issues.append(str(exc))
result = {'schema_version': 1, 'valid': valid, 'ready': valid and not issues, 'issues': issues}
if args.json:
    print(json.dumps(result, ensure_ascii=False))
else:
    print('Configuration structurally valid.' if valid else 'Configuration invalid.')
    for issue in issues: print(issue)
sys.exit(0 if valid else 2)
