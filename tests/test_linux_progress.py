import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine/python'))
from macborg.linux_progress import parse_progress, read_progress, archive_metrics, duration, headline, progress_display


class ProgressTests(unittest.TestCase):
    def test_latest_carriage_return_record(self):
        text = ('0 B O 0 B C 0 B D 0 N home/chris/source\r'
                '1.23 GB O 900.10 MB C 12.34 MB D 5678 N home/chris/file.txt\r'
                'Saving cache\n')
        self.assertEqual(parse_progress(text),
                         {'original': '1.23 GB', 'compressed': '900.10 MB',
                          'deduplicated': '12.34 MB', 'files': '5678',
                          'path': 'home/chris/file.txt'})

    def test_non_progress_and_partial_record(self):
        self.assertEqual(parse_progress('Archive name: Frodo\n12 MB O 3 MB C'), {})
        self.assertEqual(parse_progress('4.0 MiB O 2 MiB C 0 B D 10 N')['files'], '10')

    def test_log_scope_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            logs = state / 'logs'
            logs.mkdir()
            outside = state / 'outside.log'
            outside.write_text('1 MB O 1 MB C 1 MB D 1 N test')
            path = logs / 'run.log'
            path.write_text('a' * 70000 + '\n' + outside.read_text())
            self.assertEqual(read_progress(state, {'main_log': str(path)})['files'], '1')
            self.assertEqual(read_progress(state, {'main_log': str(outside)}), {})
            link = logs / 'link.log'
            link.symlink_to(path)
            self.assertEqual(read_progress(state, {'main_log': str(link)}), {})

    def test_final_stats_and_duration(self):
        status = {'archive_stats': {'original_size': 1230000000, 'compressed_size': 900000000,
                                   'deduplicated_size': 1000000, 'nfiles': 5678},
                  'started_at': '2026-12-21T12:50:00+00:00',
                  'finished_at': '2026-12-21T13:51:01+00:00'}
        self.assertEqual(archive_metrics(status)['files'], '5.678')
        self.assertEqual(archive_metrics(status)['original'], '1,23 GB')
        self.assertEqual(duration(status), '01:01:01')
        self.assertEqual(duration({'started_at': status['started_at']},
                                  now=datetime(2026, 12, 21, 12, 51, tzinfo=timezone.utc)), '00:01:00')

    def test_completion_requires_verified_archive_and_restore(self):
        status = {'phase': 'finished', 'exit_code': 0, 'archive_created': True, 'restore_verified': True}
        self.assertEqual(headline(status)[1], 'good')
        self.assertEqual(headline(dict(status, restore_verified=False))[1], 'error')
        self.assertEqual(headline(dict(status, exit_code=1))[1], 'warning')
        self.assertEqual(headline({'phase': 'borg'}, True)[1], 'muted')
        self.assertEqual(headline({'phase': 'borg'}, False)[1], 'warning')
        self.assertEqual(headline(status, failure='Fehler')[1], 'error')

    def test_completed_warning_bar_is_not_empty_or_green(self):
        status = {'phase': 'finished', 'exit_code': 1, 'archive_created': True, 'restore_verified': True}
        self.assertEqual(progress_display(status), (1, 'Abgeschlossen mit Warnungen', 'warning'))
        self.assertEqual(progress_display(dict(status, archive_created=False))[0], 0)
        self.assertEqual(progress_display(dict(status, exit_code=2))[0], 0)
        self.assertIsNone(progress_display({'phase': 'borg'}, active=True)[0])
        self.assertEqual(progress_display(dict(status, exit_code=0)), (1, 'Abgeschlossen', 'good'))
