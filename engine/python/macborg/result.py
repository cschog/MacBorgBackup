"""Conservative, read-only interpretation of the existing shell transcript."""
import re

LABELS = {'OK': 'OK', 'OK_NACHSICHERUNG': 'OK – nachgesichert',
          'WARNUNG': 'WARNUNG', 'FEHLER': 'FEHLER'}
LIVE_NOTE = ('Die Nachsicherung erfolgt aus dem Live-Dateisystem und kann daher '
             'vom Snapshot-Zeitpunkt abweichen.')

def evaluate(text, code):
    lines = text.splitlines()
    main, separator, fallback = text.partition('===== AUTOMATISCHE NACHSICHERUNG =====')
    errors = []
    expected = set()
    for line in main.splitlines():
        match = re.fullmatch(r'(/[^\n]+): (\w+): \[Errno (\d+)\] (.+)', line)
        if match:
            path, operation, errno, cause = match.groups()
            prefix = '/private/tmp/merlin-borg/Data/'
            live = '/' + path[len(prefix):] if path.startswith(prefix) else None
            errors.append(dict(path=path, live_path=live, operation=operation,
                               errno=int(errno), cause=cause))
            if live and operation == 'read' and errno == '60' and cause == 'Operation timed out':
                expected.add(live)
    # Every nonempty Borg-output line must be a known stats/progress line or an
    # explicitly diagnosed error. Unknown messages cannot be silently cleared.
    borg = main.partition('===== BORG backup =====')[2]
    known = re.compile(r'^(?:Archivname:|Quellen:|Initializing cache transaction:|Saving (?:files cache|chunks cache|cache config)|-+$|Repository:|Archive (?:name|fingerprint):|Time \((?:start|end)\):|Duration:|Number of files:|Utilization of |Original size|This archive:|All archives:|Unique chunks|Chunk index:|Borg: WARNUNGEN – Logauswertung erforderlich\.$|Comment:|Hostname:|Username:|Working Directory:|Command line:|Gesamtergebnis: 1$|[\d.]+ \S+ O [\d.]+ \S+ C [\d.]+ \S+ D \d+ N(?: |$))')
    diagnosed = {e['path'] + ': ' + e['operation'] + ': [Errno ' + str(e['errno']) + '] ' + e['cause'] for e in errors}
    unknown = [line.strip() for line in borg.splitlines()
               if line.strip() and line not in diagnosed and not known.match(line.strip())]
    fallback_known = re.compile(r'^(?:===== (?:MERLIN BORG FALLBACK|GROESSEN- UND LESEPRUEFUNG|FALLBACK-ARCHIV: .+|WIEDERHERSTELLUNG PRÜFEN) =====$|Rückfallkandidaten:|Andere Fehler:|KANDIDAT:|GEPRUEFT:|Fallback-Datenumfang:|Hauptarchiv:|VERIFIZIERT:|Verifiziert:|Andere, nicht behobene Fehler:|Fallback-Archiv:)')
    fallback_output = fallback.partition('===== MAILBERICHT =====')[0]
    unknown += [line.strip() for line in fallback_output.splitlines()
                if line.strip() and not known.match(line.strip())
                and not fallback_known.match(line.strip())]
    candidates = set(re.findall(r'^KANDIDAT: (.+)$', fallback, re.M))
    verified = set(re.findall(r'^VERIFIZIERT: (.+)$', fallback, re.M))
    counts = re.findall(r'^Verifiziert: (\d+)/(\d+)$', fallback, re.M)
    archives = re.findall(r'^Archive name: (.+)$', main, re.M)
    supplements = re.findall(r'^Fallback-Archiv: (.+)$', fallback, re.M)
    fallback_archives = re.findall(r'^Archive name: (.+)$', fallback, re.M)
    # The single generic Borg warning is expected; all other warning/error
    # messages, including failures outside Borg, remain unresolved.
    extra = [l for l in lines if re.search(r'WARNUNG|FEHLER|failed|Traceback|Abbruch|Nicht lesbar|Nachsicherung fehlgeschlagen', l)
             and l != 'Borg: WARNUNGEN – Logauswertung erforderlich.']
    complete = (code == 1 and 'Borg: WARNUNGEN – Logauswertung erforderlich.' in main.splitlines()
                and 'Gesamtergebnis: 1' in main.splitlines() and bool(borg) and bool(separator) and bool(expected)
                and len(expected) == len({e['path'] for e in errors})
                and len(set(archives)) == 1 and len(supplements) == 1
                and fallback_archives == supplements
                and candidates == verified == expected
                and counts == [(str(len(expected)), str(len(expected)))]
                and 'Andere Fehler: 0' in fallback.splitlines()
                and 'Andere, nicht behobene Fehler: 0' in fallback.splitlines()
                and not unknown and not extra)
    result = 'OK_NACHSICHERUNG' if complete else 'OK' if code == 0 else 'WARNUNG' if code == 1 else 'FEHLER'
    borg_code = 1 if 'Borg: WARNUNGEN – Logauswertung erforderlich.' in main.splitlines() else 0 if 'Borg: OK' in main.splitlines() else None
    failure = re.search(r'^Borg: FEHLER \((\d+)\)$', main, re.M)
    if failure:
        borg_code = int(failure[1])
    return dict(result_status=result, borg_exit_code=borg_code, file_diagnostics=errors,
                unresolved_diagnostics=unknown + extra, live_fallback_note=LIVE_NOTE if separator else None)
