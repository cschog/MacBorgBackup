#!/usr/bin/env python3
"""Combined-report preview and explicit user outbox flush. No implicit sending."""
import argparse
import json
import os
import pwd
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from macborg.config import load
from macborg.mail import report_message, submit
parser=argparse.ArgumentParser()
parser.add_argument('--config',required=True,type=Path)
group=parser.add_mutually_exclusive_group(required=True)
group.add_argument('--preview',type=Path,metavar='STATUS_JSON')
group.add_argument('--flush',action='store_true')
args=parser.parse_args()
config=load(args.config)
if args.preview:
    status=json.loads(args.preview.read_text())
    if status.get('schema_version')!=1 or status.get('host')!=config['host']: parser.error('Mismatched status')
    print(report_message(config,status).as_string())
else:
    if os.geteuid()==0 or pwd.getpwuid(os.getuid()).pw_name!=config['user']: parser.error('Configured user only')
    if not config['mail']['enabled']: parser.error('Mail disabled in configuration')
    result=submit(config,None)
    print(json.dumps(result));sys.exit(1 if result['pending'] else 0)
