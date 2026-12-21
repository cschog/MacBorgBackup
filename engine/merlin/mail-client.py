#!/usr/bin/env python3
"""Gemeinsamer Mail-Hook: Exit-Code/Log zusammenfassen, bei Ausfall lokal puffern."""
import argparse
from email.message import EmailMessage
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from macborg.result import evaluate, LABELS

def summarize(path, code):
    stats = {}; warnings = Counter(); supplemental = []; in_fallback = False
    if path and path.is_file():
        with path.open(errors='replace') as f:
            for line in f:
                if "===== AUTOMATISCHE NACHSICHERUNG =====" in line: in_fallback = True
                if in_fallback:
                    supplemental.append('Nachsicherung | '+line.rstrip())
                    continue
                for tag in ['Archive name:', 'Time (start):', 'Time (end):', 'Duration:', 'Number of files:', 'This archive:', 'All archives:']:
                    if line.startswith(tag): stats[tag] = line.strip()
                for tag in ['file changed while we backed it up', 'Operation not permitted', 'Permission denied', 'Resource deadlock avoided', 'Input/output error', 'Operation timed out']:
                    if tag in line: warnings[tag] += 1
    parts = list(stats.values())
    parts += ['\nWarnungen/Fehler im Protokoll:'] + [f'{key}: {count}' for key,count in warnings.items()]
    if not warnings: parts.append('Keine der erfassten Diagnosekategorien gefunden; maßgeblich ist der Exit-Code.')
    if code == 1: parts.append('Mit Warnungen beendet: vollständige Sicherung nicht bestätigt.')
    if code > 1: parts.append('Fehlgeschlagen oder abgebrochen: Protokoll und Archiv prüfen.')
    parts += ['\nNACHSICHERUNG UND SHA256-PRÜFUNG'] + supplemental if supplemental else []
    parts.append('\nLokales Protokoll: ' + os.environ.get('MB_REPORT_LOG', str(path or 'nicht verfügbar')))
    return '\n'.join(parts), stats.get('Archive name:')

def transport(machine):
    if machine == 'Merlin':
        args = ['/usr/bin/ssh','-i','/Users/chris/.ssh/id_ed25519','-o','IdentitiesOnly=yes','borg-mail@192.168.100.20']
        if os.geteuid() == 0: args = ['/usr/bin/sudo','-H','-u','chris'] + args
    else:
        args = ['/usr/bin/ssh','legolas-borg-mail']
    # Optionen müssen vor dem Ziel stehen; kein RemoteCommand vom Borg-Alias.
    options = ['-T','-o','BatchMode=yes','-o','UseKeychain=yes','-o','StrictHostKeyChecking=yes','-o','RemoteCommand=none','-o','ConnectTimeout=10','-o','ServerAliveInterval=10','-o','ServerAliveCountMax=2']
    pos = args.index('/usr/bin/ssh')+1
    args[pos:pos] = options
    return args



def format_mail_body(report, status):
    """Nur Darstellung: vorhandene Zusammenfassung deutsch aufbereiten."""
    import re

    summary = report.get('summary', '')
    stats = {}
    diagnostics = []
    log_path = 'Nicht verfügbar'
    tags = ('Archive name:', 'Time (start):', 'Time (end):', 'Duration:',
            'Number of files:', 'This archive:', 'All archives:')
    for line in summary.splitlines():
        line = line.strip()
        if not line:
            continue
        for tag in tags:
            if line.startswith(tag):
                stats[tag] = line[len(tag):].strip()
                break
        else:
            if line.startswith('Lokales Protokoll:'):
                log_path = line.split(':', 1)[1].strip()
            elif line != 'Warnungen/Fehler im Protokoll:':
                diagnostics.append(line)

    def value(tag):
        return stats.get(tag) or 'Nicht verfügbar'

    def date(tag):
        raw = value(tag)
        # Borg-Datum unabhängig von der eingestellten Systemsprache lesen.
        match = re.fullmatch(r'[A-Za-z]+, (\d{4})-(\d{2})-(\d{2}) (\d{2}:\d{2}:\d{2})', raw)
        if match:
            year, month, day, clock = match.groups()
            return f'{day}.{month}.{year}, {clock} Uhr'
        return raw

    duration = value('Duration:')
    for english, german in [('days', 'Tage'), ('day', 'Tag'), ('hours', 'Std.'),
                            ('hour', 'Std.'), ('minutes', 'Min.'), ('minute', 'Min.'),
                            ('seconds', 'Sek.'), ('second', 'Sek.')]:
        duration = re.sub(r'\b' + english + r'\b', german, duration)
    duration = re.sub(r'(\d)\.(\d)', r'\1,\2', duration)
    files = value('Number of files:')
    if files.isdigit():
        files = f'{int(files):,}'.replace(',', '.')

    def sizes(tag, label):
        raw = stats.get(tag, '')
        match = re.fullmatch(r'\s*(\d+(?:\.\d+)?\s*\S+)\s+(\d+(?:\.\d+)?\s*\S+)\s+(\d+(?:\.\d+)?\s*\S+)\s*', raw)
        if not match:
            return [label + ': ' + (raw or 'Nicht verfügbar')]
        original, compressed, deduplicated = (v.replace('.', ',') for v in match.groups())
        return [label, f'  Original: {original}', f'  Komprimiert: {compressed}',
                f'  Dedupliziert: {deduplicated}']

    translations = {
        'file changed while we backed it up': 'Datei während der Sicherung geändert',
        'Operation not permitted': 'Vorgang nicht erlaubt',
        'Permission denied': 'Zugriff verweigert',
        'Resource deadlock avoided': 'Ressourcenblockade vermieden',
        'Input/output error': 'Ein-/Ausgabefehler',
    }
    for index, line in enumerate(diagnostics):
        for english, german in translations.items():
            if line.startswith(english + ':'):
                diagnostics[index] = german + line[len(english):]
                break

    is_test = str(report.get('run_id', '')).startswith('test-')
    parts = ['Backup-Bericht – ' + str(report.get('machine', 'Merlin')), '',
             'STATUS', 'Ergebnis: ' + ('TESTMAIL' if is_test else status),
             f"Exit-Code: {report.get('exit_code', 2)}"]
    if is_test:
        parts += ['Test des Mailversands. Dies ist kein Backup-Ergebnis.']
    parts += ['', 'ARCHIV', value('Archive name:'), '', 'ZEITEN',
              'Beginn: ' + date('Time (start):'), 'Ende: ' + date('Time (end):'),
              'Dauer: ' + duration, '', 'DATEIEN', 'Anzahl: ' + files, '', 'GRÖSSEN']
    parts += sizes('This archive:', 'Dieses Archiv:')
    if 'This archive:' in stats:
        parts += ['Dedupliziert bezeichnet den zusätzlichen Datenumfang dieses Archivs.']
    parts += sizes('All archives:', 'Alle Archive:')
    parts += ['', 'WARNUNGEN UND FEHLER']
    parts += diagnostics or ['Keine erfassten Diagnoseangaben; maßgeblich ist der Exit-Code.']
    parts += ['', 'PROTOKOLL', log_path, '']
    return '\n'.join(parts)

def send_report(machine, data):
    if machine != 'Merlin':
        return subprocess.run(
            transport(machine),
            input=data,
            capture_output=True,
            timeout=60
        )

    report = json.loads(data)
    code = report.get('exit_code', 2)
    status = LABELS.get(report.get('result_status'), 'OK' if code == 0 else 'WARNUNG' if code == 1 else 'FEHLER')

    msg = EmailMessage()
    msg['From'] = os.environ['MB_MAIL_SENDER']
    msg['To'] = os.environ['MB_MAIL_RECIPIENT']
    msg['Subject'] = f'Borg Backup {machine} - {status}'

    msg.set_content(format_mail_body(report, status))

    return subprocess.run(
        [os.environ['MB_MSMTP'], '-a', os.environ['MB_MAIL_ACCOUNT'], '-t'],
        input=msg.as_bytes(),
        capture_output=True,
        timeout=60
    )

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--machine',choices=['Merlin','Blackpearl'],required=True)
    p.add_argument('--exit-code',type=int)
    p.add_argument('--log',type=Path)
    p.add_argument('--test',action='store_true')
    p.add_argument('--flush',action='store_true')
    p.add_argument('--preview',action='store_true')
    a=p.parse_args()
    if a.exit_code is not None and not 0<=a.exit_code<=255:p.error('Exit-Code muss zwischen 0 und 255 liegen')
    if not a.flush and a.exit_code is None and not a.test:p.error('--exit-code oder --test erforderlich')
    code = 0 if a.test else a.exit_code
    if a.test:
        report={'machine':a.machine,'exit_code':0,'run_id':'test-'+datetime.now(timezone.utc).isoformat(),'summary':'Test des Mailversands. Dies ist kein Backup-Ergebnis.'}
    elif code is not None:
        summary,archive=summarize(a.log,code)
        run_id=(archive or str(a.log or 'backup')) + '|' + (str(a.log.stat().st_mtime_ns) if a.log and a.log.exists() else datetime.now(timezone.utc).isoformat())
        report={'machine':a.machine,'exit_code':code,'run_id':run_id[:250],'summary':summary}
    else:report=None
    if report and not a.test:
        assessment = evaluate(a.log.read_text(errors='replace') if a.log and a.log.is_file() else '', code)
        report.update(assessment)
        details = [f"{e['path']}: {e['operation']}: Errno {e['errno']} – {e['cause']}" for e in assessment['file_diagnostics']]
        report['summary'] += '\n' + '\n'.join(details)
        if assessment['live_fallback_note']:
            report['summary'] += '\n' + assessment['live_fallback_note']
        if assessment['result_status'] == 'OK_NACHSICHERUNG':
            report['summary'] = report['summary'].replace('Mit Warnungen beendet: vollständige Sicherung nicht bestätigt.', 'OK – nachgesichert; alle erfassten Dateilesefehler SHA256-verifiziert kompensiert.')
    if a.preview:
        print(json.dumps(report,ensure_ascii=False,indent=2));return 0
    if a.machine=='Merlin' and os.geteuid()==0:outbox=Path('/var/db/merlin-borg/mail-outbox')
    else:outbox=Path.home()/'Library/Application Support/BorgMail/outbox'
    outbox.mkdir(mode=0o700,parents=True,exist_ok=True)
    if report:
        data=json.dumps(report,ensure_ascii=False).encode()
        key=hashlib.sha256(data).hexdigest()
        target=outbox/(key+'.json');tmp=outbox/(key+'.tmp')
        tmp.write_bytes(data);tmp.replace(target)
    failed=False
    for item in sorted(outbox.glob('*.json'))[:20]:
        try:
            result=send_report(a.machine,item.read_bytes())
            if result.returncode:
                print('Mailbericht wartet lokal auf Versand; Transport-Status: '+str(result.returncode),file=sys.stderr)
                if result.stderr:
                    print('Versanddiagnose: '+result.stderr.decode(errors='replace')[:1000],file=sys.stderr)
                failed=True
                break
            item.unlink()
            print('Backup-Mailbericht vom Versanddienst bestätigt.')
        except (OSError,subprocess.TimeoutExpired):
            print('Mailversand derzeit nicht möglich; Bericht bleibt lokal gespeichert.',file=sys.stderr);failed=True;break
    return 1 if failed else 0

if __name__=='__main__':
    os.umask(0o077)
    sys.exit(main())
