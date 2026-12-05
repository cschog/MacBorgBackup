# MacBorgBackup

macOS-/BorgBackup-Engine mit nativer SwiftUI-Menüleisten-App.

## Aktueller Entwicklungsstand

GUI und Merlin-Engine **0.7.4** sind für Merlin installiert. Der Zeitplan um 05:00 Uhr mit 15-Minuten-Nachholprüfung ist ausdrücklich freigegeben und registriert. Die manuelle Sicherung auf Merlin wurde mit Snapshot-Test, neuem Archiv, SHA256-Restore-Stichprobe aus beiden Volumes, Quellabdeckung, Docker-Wiederanlauf, Cleanup und empfangenem Mailbericht geprüft. Der erste Zeitplan-Aufruf wurde korrekt vor 05:00 Uhr zurückgestellt; ein vollständiger automatischer Archivlauf und die endgültige Phase-1-Abnahme stehen noch aus. Dieser Commit ist ein Entwicklungszwischenstand, kein Abnahme-Release.

Im Finder `releases/MacBorgBackup Preview.app` öffnen. Die App bleibt im Projektordner.

- **Einrichtung → Paket installieren …** installiert und aktiviert nur das geprüfte Paket; kein Backup oder Test startet automatisch.
- Verbindung und Snapshot-Test anschließend einzeln in der GUI starten. macOS-Festplattenvollzugriff für die aktuelle App kann erforderlich sein.
- **Manuelles Backup freigeben …** erfasst die ausdrückliche persönliche Hardware-/Snapshot-, Restore- und Legacy-Abnahme über einen macOS-Administratorpasswortdialog. Der Snapshot-Test muss zur aktiven Engine passen.
- **Backup starten** zeigt Phase, Laufzeit, Archiv und Ergebnis im kleinen Fortschrittsfenster. Schließen des Fensters lässt die Sicherung weiterlaufen. Docker wird von der GUI beim Wiederstart im Hintergrund gehalten.
- Die Automatik bleibt getrennt freizugeben. Ein GUI-Update benötigt keine Engine-Aktivierung; eine neue Engine-Aktivierung setzt die versionsgebundene Abnahme zurück.

## Bauen und prüfen

```bash
./app/build-preview.sh
./app/test-preview.sh
python3 -m unittest discover -s tests -v
python3 installer/build-release.py --profile config/Merlin/host.json --strict
```

Das Rechnerprofil unter `config/Merlin` ist lokal und nicht versioniert. Pakete, App-Bundles und Prüfberichte unter `releases` werden ebenfalls nicht eingecheckt. Der Paketbau installiert oder aktiviert nichts. Tests verwenden temporäre Daten und simulierte Systemaufrufe; der optionale lokale Borg-Test verwendet ein Wegwerf-Repository.

## Dokumentation

[Automatik vorbereiten](docs/AUTOMATION-MERLIN.md) · [Geprüfter Zwischenstand](docs/MERLIN-CHECKPOINT-2026-12-05.md) · [Bedienung](docs/MERLIN-FIRST-BACKUP.md) · [Phase 1](docs/MERLIN-PHASE1.md) · [Installation](installer/README.md) · [Konfiguration](docs/CONFIGURATION.md) · [Sicherheit](docs/SECURITY.md)

Historische Spezifikationen und Implementierungsberichte bleiben unter `docs` erhalten. Sie beschreiben teilweise frühere Entwicklungsphasen. Blackpearl und die endgültige V1.0-Abnahme stehen aus. Die Entwicklungs-App und Pakete sind nicht mit einem Apple-Developer-Zertifikat signiert.
