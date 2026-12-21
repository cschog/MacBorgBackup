import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine/python'))
from macborg.result import evaluate

class ResultTests(unittest.TestCase):
    def setUp(self):
        self.actual = (ROOT / 'tests/fixtures/merlin-2026-12-15.log').read_text()
        self.compensated = '\n'.join(l for l in self.actual.splitlines() if ': scandir:' not in l)

    def test_real_merlin_regression(self):
        result = evaluate(self.actual, 1)
        self.assertEqual(result['result_status'], 'WARNUNG')
        self.assertEqual(len(result['file_diagnostics']), 2)
        self.assertEqual(result['borg_exit_code'], 1)

    def test_complete(self):
        self.assertEqual(evaluate(self.compensated, 1)['result_status'], 'OK_NACHSICHERUNG')

    def test_incomplete_and_unknown(self):
        for old, new in [('Verifiziert: 1/1', 'Verifiziert: 0/1'),
                         ('VERIFIZIERT: ', 'FEHLER bei Archivprüfung: '),
                         ('Andere Fehler: 0', 'Andere Fehler: 1'),
                         ('Archive name: Merlin-Fallback', 'Unknown: Merlin-Fallback'),
                         ('Quellen: 28', 'Quellen: 28\nUnknown new Borg warning'),
                         ('===== AUTOMATISCHE NACHSICHERUNG =====', 'WARNUNG: Cleanup fehlgeschlagen\n===== AUTOMATISCHE NACHSICHERUNG ====='),
                         ('KANDIDAT: ', 'UNBEKANNT: ')]:
            with self.subTest(old=old):
                self.assertEqual(evaluate(self.compensated.replace(old, new), 1)['result_status'], 'WARNUNG')

    def test_exit_codes(self):
        for code, expected in [(0, 'OK'), (2, 'FEHLER')]:
            self.assertEqual(evaluate(self.compensated, code)['result_status'], expected)

    def test_missing_evidence(self):
        self.assertEqual(evaluate('', 1)['result_status'], 'WARNUNG')
        self.assertEqual(evaluate(self.compensated.split('===== AUTOMATISCHE')[0], 1)['result_status'], 'WARNUNG')

    def test_mail_and_status_contract(self):
        import importlib.util
        import json
        import os
        import subprocess
        from unittest.mock import patch
        module_spec = importlib.util.spec_from_file_location('result_mail', ROOT / 'engine/merlin/mail-client.py')
        mail = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(mail)
        assessment = evaluate(self.compensated, 1)
        report = dict(machine='Merlin', exit_code=1, run_id='regression', summary='test', **assessment)
        with patch.dict(os.environ, {'MB_MAIL_SENDER': 'test@example.org', 'MB_MAIL_RECIPIENT': 'test@example.org', 'MB_MSMTP': '/unused', 'MB_MAIL_ACCOUNT': 'test'}), patch.object(mail.subprocess, 'run') as send:
            mail.send_report('Merlin', json.dumps(report))
            from email import policy
            from email.parser import BytesParser
            message = BytesParser(policy=policy.default).parsebytes(send.call_args.kwargs['input'])
            self.assertIn('OK – nachgesichert', str(message['Subject']))
            self.assertIn('Exit-Code: 1', message.get_content())
        from macborg.shell_adapter import result_summary
        self.assertIn('OK – nachgesichert', result_summary(dict(exit_code=1, **assessment)))
