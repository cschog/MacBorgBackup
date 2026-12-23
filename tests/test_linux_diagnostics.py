import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine/python'))
from macborg.linux_diagnostics import scan_lines, scan_log, diagnostic_messages


class LinuxDiagnosticsTests(unittest.TestCase):
    def test_changed_files_and_io_errors(self):
        report = scan_lines([
            '/home/example/.config/sync/state.sqlite: file changed while we backed it up\n',
            '/home/example/.config/sync/state.sqlite-wal: file changed while we backed it up\n',
            '/home/example/private: read: [Errno 13] Permission denied\n',
            '1 MB O 1 MB C 1 MB D 5 N home/example/file\n'])
        self.assertEqual(report['count'], 3)
        self.assertEqual(report['examples'][0]['category'], 'changed')
        self.assertEqual(report['examples'][2]['errno'], 13)
        self.assertIn('Datei während der Sicherung geändert', '\n'.join(diagnostic_messages(report, 1)))

    def test_full_log_not_just_tail_and_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            (state/'logs').mkdir()
            path = state/'logs'/'run.log'
            path.write_text(''.join(f'/home/example/file{i}: file changed while we backed it up\r'
                                    for i in range(25)) + ('ordinary progress\r' * 30000))
            report = scan_log(state, {'main_log': str(path)})
            self.assertTrue(report['scanned'])
            self.assertEqual(report['count'], 25)
            self.assertLess(len(report['examples']), report['count'])
            self.assertIn('Weitere 13 Einträge', '\n'.join(diagnostic_messages(report, 1)))

    def test_no_misleading_success(self):
        self.assertIn('Vollständiges Protokoll prüfen', diagnostic_messages(scan_lines(['unknown warning']), 1)[0])
        self.assertFalse(scan_log(Path('/tmp'), {'main_log': '/etc/passwd'})['scanned'])
        self.assertIn('nicht verfügbar', diagnostic_messages({'scanned': False}, 1)[0])
        self.assertEqual(diagnostic_messages(scan_lines([]), 0), [])
