#!/usr/bin/env python3
"""Unprivileged bounded preflight entry point; no root actions."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from macborg.preflight import main
sys.exit(main())
