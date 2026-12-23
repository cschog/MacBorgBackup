#!/usr/bin/env python3
"""Run the Linux-only disposable integration test, or inspect prerequisites."""
import argparse
import json
import sys
from pathlib import Path
from macborg.linux_live import default_state, readiness, run_local_test
from macborg.system import CommandError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Offline prerequisite check only')
    parser.add_argument('--state-dir', type=Path, default=default_state())
    args = parser.parse_args()
    try:
        result = readiness() if args.check else run_local_test(args.state_dir)
    except (CommandError, OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return (0 if result['ready'] else 2) if args.check else result['exit_code']


if __name__ == '__main__':
    sys.exit(main())
