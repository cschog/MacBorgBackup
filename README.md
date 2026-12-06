# MacBorgBackup

macOS-/BorgBackup-Engine mit nativer SwiftUI-Menüleisten-App.

## Aktueller Entwicklungsstand

GUI und Engine stehen gemeinsam auf **0.7.7**. Merlin ist für täglich **05:00 Uhr** mit 15-Minuten-Nachholprüfung konfiguriert. Bei geschlossenem Deckel ist Netzstrom erforderlich; bei offenem Deckel dürfen manuelle und automatische Backups auf Akku ab **50 %** starten. Die [Akkuregel](docs/BATTERY-START-0.7.7.md) bestand 307 Tests (zwei optionale Tests ausgelassen), den installierten Snapshot-Test mit 28 Quellen, beide SHA256-Restore-Stichproben sowie Docker-/Cleanup-Prüfungen. Nach dem Neubau der GUI müssen ihre macOS-Datenschutzfreigaben erneuert werden. Die versionsgebundene manuelle Abnahme der Engine steht noch aus; die Automatik ist bis dahin pausiert. Der vollständige [Weck- und Backup-Test bei geschlossenem Deckel](docs/CLOSED-LID-WAKE-0.7.6.md) ist für Engine 0.7.6 nachgewiesen. Die [begrenzten Vorprüfungen nach Schlafunterbrechung](docs/PREFLIGHT-RECOVERY-0.7.5.md) bleiben erhalten. Die endgültige Phase-1-Abnahme bleibt separat; dies ist ein Entwicklungszwischenstand, kein Abnahme-Release.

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
