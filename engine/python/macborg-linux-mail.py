#!/usr/bin/env python3
"""Preview, test and explicitly enable Frodo backup reports."""
import argparse
import json
from pathlib import Path
import subprocess
from macborg.linux_remote import DEFAULT_PROFILE, load_profile
from macborg.linux_live import default_state
from macborg.linux_automation import read_private_json
from macborg.linux_mail import report, test_relay, enable, submit, ENABLE
from macborg.status import private_directory
from macborg.system import CommandError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    for mode in ('preview','test','enable','disable','flush'):
        modes.add_argument('--'+mode,action='store_true')
    parser.add_argument('--confirm',action='store_true')
    parser.add_argument('--profile',type=Path,default=DEFAULT_PROFILE)
    args = parser.parse_args()
    state = private_directory(default_state())
    try:
        if args.preview:
            last = read_private_json(state/'last-backup.json')
            if not last:raise CommandError('Noch kein Backup-Ergebnis vorhanden.')
            print(report(last)['summary'])
            return 0
        if args.disable:
            (state/ENABLE).unlink(missing_ok=True)
            print('Mailversand deaktiviert.')
            return 0
        profile = load_profile(args.profile)
        if args.test:
            test_relay(profile,args.profile,state)
            print('Testmail vom Relay bestätigt; bitte Posteingang prüfen.')
        elif args.enable:
            enable(profile,args.profile,state,confirmed=args.confirm)
            print('Mailberichte freigegeben.')
        else:
            print(json.dumps(submit(profile,args.profile,state),ensure_ascii=False))
        return 0
    except (OSError,ValueError,TypeError,KeyError,CommandError,subprocess.SubprocessError) as exc:
        print(str(exc))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
