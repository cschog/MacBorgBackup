#!/usr/bin/env python3
"""Manual remote repository check and non-archiving Home dry-run."""
import argparse
import getpass
import json
from pathlib import Path
import sys

from macborg.linux_remote import DEFAULT_PROFILE, load_profile, run_remote
from macborg.system import CommandError
from macborg.linux_secret import read as read_secret


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--check',action='store_true')
    modes.add_argument('--dry-run',action='store_true')
    parser.add_argument('--profile',type=Path,default=DEFAULT_PROFILE)
    parser.add_argument('--ask-passphrase',action='store_true',help='Gespeicherte Passphrase nicht verwenden')
    args=parser.parse_args()
    try:
        load_profile(args.profile)
        password=None if args.ask_passphrase else read_secret()
        if password is None:
            if not sys.stdin.isatty():raise ValueError('Passphrase über ein interaktives Terminal eingeben.')
            password=getpass.getpass('Borg-Passphrase: ')
        result=run_remote('check' if args.check else 'dry-run',password,profile_path=args.profile)
        print(json.dumps(result,indent=2,ensure_ascii=False))
        return result['exit_code']
    except (CommandError,OSError,ValueError,TypeError,KeyError) as exc:
        print(str(exc),file=sys.stderr);return 2
    except KeyboardInterrupt:
        return 130


if __name__=='__main__':sys.exit(main())
