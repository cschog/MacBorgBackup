#!/usr/bin/env python3
"""Offline project assistant; never edits an installed engine."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from macborg import onboarding
from macborg.config import unique_object
parser=argparse.ArgumentParser()
parser.add_argument('--project',required=True,type=Path)
parser.add_argument('--config',required=True,type=Path)
parser.add_argument('--action',choices=['read','discover','save'],default='read')
args=parser.parse_args()
try:
    if args.action=='save':
        data=sys.stdin.buffer.read(16385)
        if len(data)>16384: raise ValueError('Edit request too large')
        value=json.loads(data,object_pairs_hook=unique_object)
        result=onboarding.save(args.project,args.config,value)
    else: result=getattr(onboarding,args.action)(args.project,args.config)
    print(json.dumps(result,ensure_ascii=False))
except (OSError,ValueError,KeyError) as exc:
    print(json.dumps({'schema_version':1,'ok':False,'error':str(exc)},ensure_ascii=False));sys.exit(2)
