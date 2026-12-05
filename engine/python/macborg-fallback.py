#!/usr/bin/env python3
"""Read-only plan interface. Actual supplementation runs inside the locked agent."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from macborg.config import load
from macborg.fallback import candidate_paths
parser=argparse.ArgumentParser()
parser.add_argument('--config',required=True,type=Path)
parser.add_argument('--status',required=True,type=Path)
parser.add_argument('--plan',required=True,action='store_true')
args=parser.parse_args()
config=load(args.config)
status=json.loads(args.status.read_text())
if status.get('schema_version')!=1 or status.get('host')!=config['host'] or status.get('simulation'):
    parser.error('Expected matching real engine status v1')
mounts={int(k):v for k,v in status.get('snapshots',{}).items()}
available=[(i,v,{}) for i,v in enumerate(config['volumes'])]
paths,unresolved=candidate_paths(status['main_log'],config,available,mounts)
print(json.dumps({'schema_version':1,'plan':True,'candidates':[str(p) for p in paths],'unresolved':unresolved},indent=2,ensure_ascii=False))
