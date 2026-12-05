"""Combined local SMTP report and serialized durable outbox. No transport secrets."""
import hashlib
import json
import os
import subprocess
from email.message import EmailMessage
from pathlib import Path
from .status import atomic_json, lock, private_directory
from .system import environment

def report_message(config, status):
    msg = EmailMessage()
    code = status['exit_code']
    label = 'OK' if code == 0 else 'WARNUNG' if code == 1 else 'FEHLER'
    msg['From'] = config['mail']['sender']; msg['To'] = config['mail']['recipient']
    msg['Subject'] = f'MacBorgBackup {status["host"]} – {label}'
    stable = hashlib.sha256(status['run_id'].encode()).hexdigest()
    msg['Message-ID'] = f'<macborg-{stable}@macborgbackup.local>'
    fallback = status.get('fallback', {})
    text = [f'Backup-Bericht – {status["host"]}', '', f'Sicherungsergebnis: {label} (Exit {code})',
            f'Hauptbackup: Exit {status.get("main_exit_code", "nicht ausgeführt")}',
            f'Hauptarchiv: {status.get("archive") or "nicht erstellt"}',
            f'Beginn: {status.get("started_at", "unbekannt")}', f'Ende: {status.get("finished_at", "unbekannt")}', '',
            'NACHSICHERUNG', f'Zustand: {fallback.get("state", "disabled")}',
            f'Ergänzungsarchiv: {fallback.get("archive") or "keines"}',
            f'SHA256 verifiziert: {fallback.get("verified", 0)}/{fallback.get("candidates", 0)}', '', 'WARNUNGEN / BEREINIGUNG']
    text += status.get('warnings', []) + fallback.get('unresolved', [])
    if status.get('error'): text.append(status['error'])
    if code == 1: text.append('Die Hauptwarnung bleibt trotz erfolgreicher Nachsicherung erhalten.')
    text += ['', 'PROTOKOLLE', str(status.get('main_log') or 'keines'), str(status.get('fallback_log') or 'keines')]
    msg.set_content('\n'.join(text) + '\n')
    return msg

def submit(config, status, *, transport=None):
    directory = private_directory(Path(config['state_dir']) / 'mail-outbox')
    # flock spans queue creation and transmission; concurrent flush cannot double-send.
    with lock(directory):
        if status is not None:
            key = hashlib.sha256(status['run_id'].encode()).hexdigest()
            target = directory / (key + '.json')
            if not target.exists() and not (directory / (key + '.sent')).exists():
                # Immutable config snapshot binds queued report to original recipients.
                message = report_message(config, status)
                atomic_json(target, {'schema_version': 1, 'message': message.as_string(),
                                     'account': config['mail']['account'], 'run_id': status['run_id']})
        sent = 0
        for item in sorted(directory.glob('*.json'))[:20]:
            try:
                if item.is_symlink(): raise ValueError('Outbox symlink')
                receipt = item.with_suffix('.sent')
                if receipt.exists():
                    item.unlink(); continue
                report = json.loads(item.read_text())
                if report.get('schema_version') != 1: raise ValueError('Outbox schema')
                if transport:
                    success = transport(report)
                else:
                    p = subprocess.run([config['programs']['msmtp'], '-a', report['account'], '-t'],
                                       input=report['message'].encode(), capture_output=True, timeout=60, env=environment())
                    success = p.returncode == 0
                if not success: break
                atomic_json(receipt, {'run_id': report['run_id'], 'state': 'accepted-by-local-smtp'})
                item.unlink(); sent += 1
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                break
        pending = sum(1 for _ in directory.glob('*.json'))
    return {'state': 'queued' if pending else 'sent', 'pending': pending, 'sent': sent}
