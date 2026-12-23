#!/usr/bin/env python3
"""Explicit activation / scheduler tick for Frodo; no GUI required."""
import argparse
import json
from pathlib import Path

from macborg.linux_automation import AUTH, authorize, authorization, decision, record_decision
from macborg.linux_live import default_state
from macborg.linux_mail import flush_latest
from macborg.linux_remote import DEFAULT_PROFILE, load_profile, run_remote
from macborg.linux_secret import read as read_secret
from macborg.status import private_directory, lock
from macborg.system import CommandError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--status', action='store_true', help='Nur lokale Prüfung; kein Backup')
    modes.add_argument('--authorize', action='store_true')
    modes.add_argument('--revoke', action='store_true')
    modes.add_argument('--tick', action='store_true')
    parser.add_argument('--confirm', action='store_true')
    parser.add_argument('--profile', type=Path, default=DEFAULT_PROFILE)
    args = parser.parse_args()
    state = private_directory(default_state())
    try:
        if args.revoke:
            with lock(state):
                (state/AUTH).unlink(missing_ok=True)
            print('Automatik gesperrt.')
            return 0
        profile = load_profile(args.profile)
        if args.authorize:
            with lock(state):
                if not read_secret():
                    raise CommandError('Für Automatik ist die lokale Borg-Passphrase erforderlich.')
                record = authorize(profile,state,confirmed=args.confirm)
            print(json.dumps(record,ensure_ascii=False,indent=2))
            return 0
        reason = decision(profile,state)
        if args.status:
            print(json.dumps({'authorization':authorization(profile,state),'decision':reason},
                             ensure_ascii=False,indent=2))
            return 0
        if reason != 'faellig':
            if reason != 'nicht-freigegeben':
                flush_latest(profile,args.profile,state)
            record_decision(state,reason)
            print(reason)
            return 0
        record_decision(state,'start',attempt=True)
        password = read_secret()
        if not password:
            raise CommandError('Keine lokale Passphrase für Automatik hinterlegt.')
        result = run_remote('backup',password,profile_path=args.profile,automatic=True)
        record_decision(state,'abgeschlossen',result=result['exit_code'])
        print('Backup-Exit-Code:',result['exit_code'])
        return result['exit_code']
    except (CommandError,OSError,ValueError,TypeError,KeyError) as exc:
        if args.tick:
            record_decision(state,'fehler',result=2)
        print(str(exc))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
