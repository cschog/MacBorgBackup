#!/usr/bin/env python3
import argparse
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from macborg.config import load
from macborg.config_backup import save
parser=argparse.ArgumentParser()
parser.add_argument('--config',required=True,type=Path)
args=parser.parse_args()
if os.geteuid()==0: parser.error('User operation only')
os.umask(0o077)
print(save(load(args.config), args.config))
