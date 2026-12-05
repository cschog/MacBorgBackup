#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
parser = argparse.ArgumentParser()
parser.add_argument('status_file', type=Path)
args = parser.parse_args()
status = json.loads(args.status_file.read_text())
if status.get('schema_version') != 1:
    parser.error('Unsupported status schema')
print(json.dumps(status, indent=2, ensure_ascii=False))
