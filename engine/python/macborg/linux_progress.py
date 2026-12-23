"""Read-only presentation helpers for the Linux manual backup progress."""
import re
from datetime import datetime, timezone
from pathlib import Path

_PROGRESS = re.compile(
    r'^\s*(\d+(?:[.,]\d+)?\s+[kKMGTPE]?i?B) O\s+'
    r'(\d+(?:[.,]\d+)?\s+[kKMGTPE]?i?B) C\s+'
    r'(\d+(?:[.,]\d+)?\s+[kKMGTPE]?i?B) D\s+'
    r'([\d.,]+) N(?:\s+(.*))?$'
)


def parse_progress(text):
    """Last complete Borg progress record; CR and LF are both separators."""
    for line in reversed(text.splitlines()):
        match = _PROGRESS.fullmatch(line)
        if match:
            return dict(zip(('original', 'compressed', 'deduplicated', 'files', 'path'),
                            match.groups(default='')))
    return {}


def read_progress(state, status):
    """Read only the bounded tail of the current run's own log."""
    try:
        path = Path(status['main_log'])
        if path.is_symlink() or path.resolve().parent != (state / 'logs').resolve():
            return {}
        if not path.is_file():
            return {}
        with path.open('rb') as stream:
            stream.seek(max(0, path.stat().st_size - 65536))
            return parse_progress(stream.read(65536).decode('utf-8', errors='replace'))
    except (OSError, KeyError, TypeError, ValueError):
        return {}


def format_size(value):
    if not isinstance(value, (int, float)) or value < 0:
        return '–'
    size = float(value)
    for unit in ('B', 'kB', 'MB', 'GB', 'TB', 'PB'):
        if size < 1000 or unit == 'PB':
            return (f'{size:.0f}' if unit == 'B' else f'{size:.2f}').replace('.', ',') + ' ' + unit
        size /= 1000


def archive_metrics(status):
    stats = status.get('archive_stats')
    if not isinstance(stats, dict):
        return {}
    files = stats.get('nfiles')
    return {'original': format_size(stats.get('original_size')),
            'compressed': format_size(stats.get('compressed_size')),
            'deduplicated': format_size(stats.get('deduplicated_size')),
            'files': f'{files:,}'.replace(',', '.') if isinstance(files, int) else '–',
            'path': ''}


def duration(status, *, now=None):
    try:
        start = datetime.fromisoformat(status['started_at'])
        end = datetime.fromisoformat(status['finished_at']) if status.get('finished_at') else (now or datetime.now(timezone.utc))
        seconds = max(0, int((end-start).total_seconds()))
        return f'{seconds//3600:02d}:{seconds%3600//60:02d}:{seconds%60:02d}'
    except (KeyError, TypeError, ValueError):
        return '–'


def headline(status, active=False, failure=''):
    if failure:
        return 'Backup nicht abgeschlossen', 'error'
    phase = status.get('phase')
    if phase == 'finished':
        if status.get('exit_code') == 0 and status.get('restore_verified') and status.get('archive_created'):
            return 'Backup erfolgreich abgeschlossen', 'good'
        if status.get('exit_code') == 1:
            return 'Backup mit Warnungen abgeschlossen', 'warning'
        return 'Backup nicht erfolgreich abgeschlossen', 'error'
    if not active:
        return 'Abschluss nicht bestätigt', 'warning'
    return {'preflight': 'Repository-Verbindung prüfen',
            'config-backup': 'Wiederherstellungsinventar erstellen',
            'onedrive': 'OneDrive-Datenbank konsistent sichern',
            'borg': 'Dateien auf Legolas sichern',
            'verification': 'Archiv und SHA256-Stichprobe prüfen'}.get(phase, 'Backup vorbereiten'), 'muted'


def progress_display(status, active=False, failure=''):
    """A full bar means a completed run, never an estimated percentage."""
    if active and status.get('phase') != 'finished' and not failure:
        return None, 'Sicherung läuft · Gesamtumfang unbekannt', 'muted'
    _, style = headline(status, active, failure)
    if style == 'good':
        return 1, 'Abgeschlossen', style
    if (style == 'warning' and status.get('phase') == 'finished'
            and status.get('archive_created') and status.get('restore_verified')):
        return 1, 'Abgeschlossen mit Warnungen', style
    return 0, 'Protokoll prüfen', style
