import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine/python'))
from macborg.linux_onedrive import LIVE, LIVE_FILES, STAGED, prepare_snapshot, extra_excludes, digest_file
from macborg.system import CommandError


class OneDriveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        (self.home/LIVE).parent.mkdir(parents=True)
        (self.home/STAGED).parent.mkdir(parents=True, mode=0o700)

    def test_wal_snapshot_with_open_writer(self):
        source = self.home/LIVE
        with closing(sqlite3.connect(source)) as conn:
            conn.execute('PRAGMA journal_mode=WAL')
            conn.execute('PRAGMA wal_autocheckpoint=0')
            conn.execute('CREATE TABLE data (value TEXT)')
            conn.execute("INSERT INTO data VALUES ('committed')")
            conn.commit()
            self.assertTrue(Path(str(source)+'-wal').exists())
            conn.execute("INSERT INTO data VALUES ('not committed')")
            report = prepare_snapshot(self.home, [])
            self.assertTrue(report['sqlite_verified'])
            self.assertFalse(report['archive_verified'])
            target = self.home/STAGED
            self.assertEqual(digest_file(target), (report['sha256'],report['bytes']))
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            with closing(sqlite3.connect(target)) as copied:
                self.assertEqual(copied.execute('SELECT value FROM data').fetchall(), [('committed',)])
                self.assertEqual(copied.execute('PRAGMA integrity_check').fetchall(), [('ok',)])
            self.assertEqual(conn.execute('SELECT count(*) FROM data').fetchone()[0], 2)
            conn.rollback()
        self.assertEqual(extra_excludes(report), LIVE_FILES)

    def test_absence_and_explicit_exclusion_preserve_live_scope(self):
        self.assertIsNone(prepare_snapshot(self.home, []))
        self.assertEqual(extra_excludes(None), (STAGED,))
        (self.home/LIVE).write_bytes(b'bad sqlite')
        self.assertIsNone(prepare_snapshot(self.home, ['.config/onedrive']))
        with self.assertRaises(CommandError):
            prepare_snapshot(self.home, [])

    def test_excluded_target_and_orphan_wal_fail(self):
        (self.home/Path(str(LIVE)+'-wal')).touch()
        with self.assertRaises(CommandError):
            prepare_snapshot(self.home, [])
        with closing(sqlite3.connect(self.home/LIVE)) as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS data (x)')
            conn.commit()
        with self.assertRaises(CommandError):
            prepare_snapshot(self.home, [str(STAGED)])

    def test_running_service_restarted_before_backup(self):
        from unittest.mock import Mock, call, patch
        from macborg.linux_onedrive import prepare_managed_snapshot
        (self.home/LIVE).touch()
        service = Mock()
        service.state.return_value = 'active'
        service.arm_restart.return_value = 'resume.timer'
        with patch('macborg.linux_onedrive.prepare_snapshot', return_value={'sqlite_verified': True}) as snapshot:
            report = prepare_managed_snapshot(self.home, [], service=service)
        self.assertTrue(report['service_resumed'])
        snapshot.assert_called_once_with(self.home, [])
        self.assertEqual(service.method_calls, [call.state(), call.arm_restart(), call.stop(),
                                                 call.start(), call.disarm_restart('resume.timer')])

    def test_failure_still_restarts_and_does_not_cancel_fallback_on_restart_failure(self):
        from unittest.mock import Mock, call, patch
        from macborg.linux_onedrive import prepare_managed_snapshot
        (self.home/LIVE).touch()
        service = Mock()
        service.state.return_value = 'active'
        service.arm_restart.return_value = 'resume.timer'
        with patch('macborg.linux_onedrive.prepare_snapshot', side_effect=CommandError('SQLite')):
            with self.assertRaisesRegex(CommandError, 'SQLite'):
                prepare_managed_snapshot(self.home, [], service=service)
        service.start.assert_called_once()
        service.disarm_restart.assert_called_once_with('resume.timer')
        service.reset_mock()
        service.start.side_effect = CommandError('Restart')
        with patch('macborg.linux_onedrive.prepare_snapshot', return_value={}):
            with self.assertRaisesRegex(CommandError, 'Restart'):
                prepare_managed_snapshot(self.home, [], service=service)
        service.disarm_restart.assert_not_called()

    def test_stopped_service_not_started_and_timer_failure_does_not_stop(self):
        from unittest.mock import Mock, patch
        from macborg.linux_onedrive import prepare_managed_snapshot
        (self.home/LIVE).touch()
        service = Mock()
        service.state.return_value = 'inactive'
        with patch('macborg.linux_onedrive.prepare_snapshot', return_value={}):
            prepare_managed_snapshot(self.home, [], service=service)
        service.stop.assert_not_called()
        service.start.assert_not_called()
        service.state.return_value = 'active'
        service.arm_restart.side_effect = CommandError('no timer')
        with self.assertRaisesRegex(CommandError, 'no timer'):
            prepare_managed_snapshot(self.home, [], service=service)
        service.stop.assert_not_called()
