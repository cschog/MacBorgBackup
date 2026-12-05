# Implementierungsstand – Spec 01

Datum: 02.12.2026. Zielversion 1.0; Entwicklungsphase 01.

Die gemeinsame Engine ist im Projekt implementiert. Es wurde keine produktive Installation geändert und weder Installation noch Migration durchgeführt. Produktive Backups, Archive, Docker-Container, SSH-Konfigurationen, Guards, sudoers und LaunchAgents wurden nicht verändert.

## Neue Dateien

- `engine/scripts/`: `macborg-agent.sh`, `macborg-snapshot.sh`, `macborg-config-backup.sh`.
- `engine/python/`: CLI-Einstiege `macborg-agent.py`, `macborg-config.py`, `macborg-status.py`, `macborg-config-backup.py`.
- `engine/python/macborg/`: `__init__.py`, `agent.py`, `backup.py`, `config.py`, `docker.py`, `snapshot.py`, `ssh.py`, `status.py`, `system.py`, `volumes.py`.
- `config/schema.json` und jeweils `host.json`, `includes.txt`, `excludes.txt` unter `config/examples/home-only/` und `config/examples/multi-volume/`.
- Je drei lokale Profilentwürfe unter `config/Merlin/` und `config/Blackpearl/`, weiterhin Git-ignoriert.
- `tests/test_engine.py`, `tests/test_snapshot_helper.py`, `tests/test_local_borg.py`.
- Die sechs geforderten Dokumente `ARCHITECTURE.md`, `REFERENCE-ANALYSIS.md`, `CONFIGURATION.md`, `SECURITY.md`, `TESTING.md`, `SPEC-01-IMPLEMENTATION.md`; zusätzlich Original-Spezifikation `SPEC-01.md`, Referenzprüfsummen `reference-sha256.json` und Projekt-`README.md`.

## Implementierte Funktionen

Eine Engine für beide Profile; strikte versionierte JSON-Konfiguration; offline Strukturprüfung; generische APFS-Volumeerkennung mit dynamischen Geräten, UUID-/Mountpointprüfung, Pflicht-/Optionalverhalten; generische Docker-Behandlung einschließlich geordnetem Stop, Wiederstart, Abhängigkeitsgesundheit und Absturzjournal; Benutzer-Schlüsselbund und individuelle SSH-Master; Borg-Versions- und Repository-ID-Prüfung; bestehende SSH-Repository-URLs; schreibgeschützte Snapshots mit geschütztem Mountbaum, Mountjournal und Wiederanlauf; stabile relative Archivpfade; vollständig übernommene Include-/Exclude-Regeln mit Laufzeitübersetzung; Borg-Codes und Warnungen; Archivinfo; caffeinate; flock mit Sperrvererbung an Borg; versionierter atomarer JSON-Status; sichere Benutzer-Konfigurationssicherung; CLI `--check`, `--dry-run`, `--once`, `run`.

Die Datei-/Funktionsaufteilung wurde zugunsten gemeinsamer Python-Module angepasst. Der privilegierte Teil bleibt ein separater Apple-System-Shell-Helfer. Keine duplizierten rechnerabhängigen Engines und keine festen Benutzernamen/Rechnernamen im gemeinsamen Code.

## Testergebnisse

49 Tests im vollständigen Lauf mit aktiviertem lokalem Borg-Zusatztest erfolgreich. Ohne Opt-in werden 48 Tests ausgeführt und der lokale Borg-Test übersprungen. Die Standardtests verwenden ausschließlich Fakes für produktiv relevante Systemoperationen.

Der optionale Zusatztest lief mit Borg 1.4.5 ausschließlich auf einem neu erzeugten temporären lokalen Testrepository mit synthetischen Dateien. Er bestätigte tatsächliche Ausschlusswirkung, interne/externe Archivpfade, Wiederverwendung von Daten und Byte-genaue Wiederherstellung über zwei wechselnde Snapshotwurzeln.

Alle 11 Shell-Skripte (3 neu, 8 Referenzen) bestanden bash -n. Alle 21 Python-Dateien (14 Engine, 3 Tests, 4 Referenzen) bestanden compile(). Die Prüfsummen aller 17 Referenzdateien blieben unverändert. Kein produktiver APFS-/Docker-/Repositorytest wurde durchgeführt. Ein rein lesender diskutil-Aufruf konnte in der Sandbox das DiskManagement-Framework nicht nutzen und zählt nicht als Hardwarevalidierung.

## Bewusste Abweichungen und Phasengrenzen

- Docker-/SSH-/Volumes-Funktionen sind gemeinsame Python-Module statt zusätzlicher Shellskripte.
- Eine feste geschützte Installation ist Voraussetzung für echte privilegierte APFS-Aufrufe. Aus dem benutzerbeschreibbaren Entwicklungsbaum sind diese absichtlich gesperrt. Die technische Kette wird hier mit simulierten Systembefehlen getestet.
- `run` führt denselben technischen Ablauf wie `--once` aus. Zeitsteuerung und automatische Wiederholungen bleiben entsprechend Abschnitt 16/17 inaktiv.
- Die bestehenden Nachsicherungs-/Mailprogramme sind unverändert in den Referenzen erhalten. Ihre automatische gemeinsame Anbindung erfolgt in Spec 02; das Schema erlaubt in Spec 01 keine Aktivierung. Im Status sind diese Schritte ausdrücklich als zurückgestellt gekennzeichnet.
- Konfigurationsbackup ist als separates Benutzerwerkzeug implementiert; die automatische Integration und Platzierung im Sicherungsumfang folgen Spec 02.
- Der Dateicache bleibt deaktiviert. Eine Optimierung ohne Restore-/Cache-Nachweis wird nicht aktiviert.
- Eine falsche UUID führt konservativ auch bei einem optionalen Volume zum Abbruch.
- Keine Löschung eigener oder fremder Snapshots; keine Archivaufbewahrung, prune/delete/compact/break-lock und keine Repository-Neuanlage im Engine-Code.

## Offene Betriebsparameter und Risiken

Beide Repository-IDs sind unbekannt. Blackpearls tatsächlicher Schlüsselpfad ist nicht in den Referenzen enthalten. Merlins SSH-Ziel ist ein belegtes direktes Ziel statt eines erfundenen Alias. Der serverseitige Guard-Nachweis für Datenträger-UUID und Repositoryidentität ist offen; `guard_verified=false` blockiert operative Läufe. Es wurden keine Zugangsdaten erfunden oder in Git aufgenommen.

Echte macOS-Hardwarevalidierung steht aus: Diskutil-Plists, tmutil-Abdeckung zusätzlicher Volumes, TCC/Leserechte, Docker-Desktop-Version/-CLI und spätere Helper-Autorisierung müssen in einer getrennt freigegebenen Phase geprüft werden. Ein nicht von tmutil versorgtes Pflichtvolume bricht ab. Ein APFS-Snapshot ist keine pauschale Anwendungskonsistenzgarantie und mehrere Volumes sind nicht gemeinsam atomar.

Nach SIGKILL/Neustart erfolgt Docker-Wiederherstellung beim nächsten zustandsändernden Aufruf. Ein noch laufender Borg-Prozess hält die geerbte Engine-Sperre. Seltene unvollständige Root-Journale aus dem Bootstrapfenster erfordern konservativ manuelle Prüfung; es werden keine Mounts oder fremden Prozesse erraten. Nach Unmountfehlern bleibt der Root-Zustand zur Wiederherstellung bestehen. Stale Sitzungen eines noch lebenden PID-/Startzeit-Paars werden nicht gewaltsam aufgelöst.

## Empfehlungen für Spec 02

1. Fallback auf strukturierte Borg-Ereignisse und eindeutige Run-/Archivzuordnung umstellen; Cloud-Erkennung beider Referenzen mit strengen Pfad-/Symlinkgrenzen kombinieren.
2. SHA256 vor/nach Sicherung und per gezieltem extract --stdout prüfen; ungelöste Warnungen getrennt erhalten.
3. Kombinierten Haupt-/Fallback-/Cleanup-Mailbericht und gegen Parallelversand geschützte Outbox implementieren.
4. Konfigurationsbackup vor dem Snapshot automatisch in einen tatsächlich eingeschlossenen Benutzerpfad schreiben.
5. Status-/Hook-Protokoll für SwiftUI/Vorta konkretisieren; Scheduler separat mit Deckelstatus, 08:00, 15-Minuten-Prüfung und Tagesquote spezifizieren.
6. Vor irgendeiner Installation offene Identitäten/Guard-Nachweise vervollständigen und APFS-/Docker-/Restore-Abnahme planen. Diese Phase führt selbst keine Installation oder Migration aus.
