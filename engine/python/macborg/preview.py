"""Synthetic UI simulator. Does not import or call any backup/system components."""
import argparse
import os
import re
import signal
import sys
import time
import uuid
from pathlib import Path
from .status import atomic_json, lock, now, private_directory

def simulate(output, host, scenario, delay=0.7):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', host):
        raise ValueError('Invalid host label')
    if scenario not in ('success', 'warning', 'failure'):
        raise ValueError('Unknown scenario')
    directory = private_directory(Path(output) / host)
    with lock(directory):
        run_id = uuid.uuid4().hex
        log_path = directory / (run_id + '.log')
        status = {'schema_version': 1, 'run_id': run_id, 'host': host, 'mode': 'simulation',
                  'simulation': True, 'phase': 'preflight', 'started_at': now(), 'finished_at': None,
                  'exit_code': None, 'main_log': str(log_path), 'fallback_log': None, 'archive': None,
                  'progress': 0, 'warnings': [], 'fallback': {'state': 'simulated'}, 'mail': {'state': 'simulated-not-sent'}}
        phases = [('preflight', 'Konfiguration geprüft'), ('config-backup', 'Konfigurationsbackup simuliert'),
                  ('docker-prepare', 'Anwendungsvorbereitung simuliert – kein Docker-Aufruf'),
                  ('snapshots', 'APFS-Snapshots simuliert – kein Mount'), ('borg', 'Dateisicherung simuliert – kein Repositoryzugriff'),
                  ('fallback', 'Live-Nachsicherung simuliert'), ('verification', 'SHA256-Verifizierung simuliert'),
                  ('cleanup', 'Bereinigung und Mailbericht simuliert – kein Versand')]
        code = 0
        with log_path.open('x') as log:
            log.write('MacBorgBackup – SIMULATION. Keine produktiven Operationen.\n'); log.flush()
            try:
                for i, (phase, message) in enumerate(phases):
                    status.update(phase=phase, progress=i / len(phases))
                    atomic_json(directory / 'status.json', status)
                    log.write(f'[{now()}] {message}\n'); log.flush()
                    time.sleep(delay)
                    if scenario == 'failure' and phase == 'preflight':
                        status['error'] = 'Simulierter Verbindungsfehler: Backup zurückgestellt.'
                        code = 2; break
                if scenario == 'warning':
                    code = 1
                    status['warnings'] = ['Simulierte Cloud-Lesewarnung. Ergänzung geprüft; Hauptwarnung bleibt erhalten.']
            except KeyboardInterrupt:
                code = 130; status['error'] = 'Simulation abgebrochen.'
            finally:
                status.update(phase='finished', exit_code=code, finished_at=now(), progress=1)
                log.write(f'Ergebnis der Simulation: {code}\n'); log.flush()
                atomic_json(directory / 'status.json', status)
        return code

def main():
    parser = argparse.ArgumentParser(description='Offline simulation, no backup actions')
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--host', required=True)
    parser.add_argument('--scenario', choices=['success', 'warning', 'failure'], default='success')
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error('Simulation runs as standard user only')
    os.umask(0o077)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        return simulate(args.output_dir, args.host, args.scenario)
    except (OSError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr); return 2
