"""Recognize Linux Borg file warnings without changing backup verdicts.

The entire log is streamed (including carriage-return progress records).
Only a limited number of examples are retained for the private GUI/status.
Unrecognized warnings are never interpreted as success.
"""
import re
from pathlib import Path

_CHANGED = re.compile(r'^(/[^\n]+): (file changed while we backed it up|file changed during backup)$')
_ERRNO = re.compile(r'^(/[^\n]+): (\w+): \[Errno (\d+)\] (.+)$')
_LIMIT = 12


def scan_lines(lines):
    examples = []
    count = 0
    for line in lines:
        line = line.strip()
        match = _CHANGED.fullmatch(line)
        if match:
            path, cause = match.groups()
            item = dict(path=path, category='changed', cause=cause)
        else:
            match = _ERRNO.fullmatch(line)
            if not match:
                continue
            path, operation, errno, cause = match.groups()
            item = dict(path=path, category='io', operation=operation,
                        errno=int(errno), cause=cause)
        count += 1
        if len(examples) < _LIMIT:
            examples.append(item)
    return dict(count=count, examples=examples, scanned=True)


def scan_log(state, status):
    """Only inspect the run's own private log directory; never read credentials."""
    try:
        path = Path(status['main_log'])
        if path.is_symlink() or path.resolve().parent != (Path(state) / 'logs').resolve() or not path.is_file():
            raise ValueError('Log außerhalb des Protokollordners.')
        with path.open(encoding='utf-8', errors='replace', newline=None) as stream:
            return scan_lines(stream)
    except (OSError, KeyError, TypeError, ValueError):
        return dict(count=0, examples=[], scanned=False)


def diagnostic_messages(report, borg_exit_code):
    if not report.get('scanned'):
        return ['Dateidiagnosen nicht verfügbar. Vollständiges Protokoll prüfen.'] if borg_exit_code else []
    count = report.get('count', 0)
    if not count:
        return ['Keine bekannten Dateiwarnungen erkannt. Vollständiges Protokoll prüfen.'] if borg_exit_code else []
    messages = [f'{count} erkannte Dateidiagnose(n) – keine Nachsicherung nachgewiesen:']
    for item in report.get('examples', []):
        cause = ('Datei während der Sicherung geändert' if item.get('category') == 'changed'
                 else str(item.get('operation', '')) + ': ' + str(item.get('cause', '')))
        messages.append(f"{item['path']}\n  {cause}")
    omitted = count - len(report.get('examples', []))
    if omitted > 0:
        messages.append(f'Weitere {omitted} Einträge im vollständigen Protokoll.')
    return messages
