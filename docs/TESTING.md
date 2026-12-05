# Tests und Validierung

Alle Standardtests verwenden temporäre Testverzeichnisse und simulierte Systembefehle. Es werden keine produktiven Repositorys, Docker-Container, Snapshotkonfigurationen, LaunchAgents, Schlüsselbundeinträge oder Guards verwendet.

## Standardtests

Aus dem Projektverzeichnis:

```bash
python3 -m unittest discover -s tests -v
```

`test_engine.py` prüft Konfigurationsfehler, beide Profilformen, offene Parameter, Include-Abweichungen, alle Volumevarianten, Docker-Zustände/-Reihenfolge/-Wiederherstellung, SSH-/Repositoryfehler, Borg-Codeweitergabe, Check/Dry-Run, Signalbereinigung, Sperren einschließlich SIGKILL-Freigabe und sichere Quellen-/Exclude-Übersetzung. Externe Befehle laufen über FakeRunner.

`test_snapshot_helper.py` führt den tatsächlichen Shell-Kontrollfluss einer temporären Kopie aus. Ausschließlich in dieser Kopie werden Installations-/Laufzeitpfade, Eigentümerprüfungen und APFS-/Prozess-Systembefehle ersetzt. Apple plutil verarbeitet echte synthetische Plists. Getestet werden Read-only-Mount, UUID-Fehler, fehlende Snapshots/Volumes, Mount-/Unmount-Fehler, Tokenbindung und Wiederanlauf mit lebendem beziehungsweise totem Besitzer. Diese Tests benötigen macOS und werden auf anderen Plattformen übersprungen.

## Optionaler lokaler Borg-Test

```bash
MACBORG_TEST_LOCAL_BORG=/opt/homebrew/bin/borg python3 -m unittest discover -s tests -v
```

Dieser ausdrücklich aktivierte Zusatztest initialisiert ausschließlich ein neues, unverschlüsseltes Testrepository unter einem von tempfile erzeugten `/private/tmp/mb-borg-*`-Verzeichnis. HOME, Borg-Basisverzeichnis und Cache liegen ebenfalls dort. Er verwendet synthetische Daten, keinen SSH-Transport und keinen Schlüsselbund. Das Testrepository wird danach durch TemporaryDirectory entfernt. Die produktive Engine besitzt keinen init-Aufruf.

Geprüft werden interne und externe Archivpfade, übersetzte `pp:`-/globale `sh:`-Ausschlüsse, zwei verschiedene Snapshotwurzeln, wiederverwendete Datenchunks und Byte-genaue Wiederherstellung per extract --stdout.

## Syntax und Kompilierbarkeit

```bash
bash -n engine/scripts/macborg-agent.sh
bash -n engine/scripts/macborg-snapshot.sh
bash -n engine/scripts/macborg-config-backup.sh
python3 -m compileall -q engine/python tests
```

Zusätzlich wurden alle 17 unveränderten Referenzdateien mit dem SHA256-Manifest abgeglichen, sämtliche Referenz-Shellskripte mit bash -n und sämtliche Referenz-Pythondateien durch compile() geprüft. Die Referenzen werden dabei nicht verändert und es werden dort keine pyc-Dateien erzeugt.

## Durchführung am 02.12.2026

Ergebnisse und genaue Testanzahl stehen in `SPEC-01-IMPLEMENTATION.md`. Lokaler Borg: 1.4.5; Python-Testinterpreter: 3.15.0. Shell-Prüfung mit dem vorhandenen macOS `/bin/bash`.

Nicht durchgeführt: produktive Backups/Dry-Runs/Checks, echter APFS-Snapshot-/Mounttest, produktiver Docker-Stopp, Netzwerkverbindung zu Legolas, Installation oder Migration. Der Sandboxprozess kann zudem das DiskManagement-Framework nicht verwenden; der rein lesende diskutil-Aufruf wurde daher nicht als Hardwarevalidierung gewertet.

## Erweiterung Spec 02

`tests/test_spec02.py` ergänzt Kandidaten-/Pfad-/Symlinkgrenzen, SHA256, Änderungen, Größenlimits, doppelte Archive, Mail-Queue/Belege/Parallelität, automatische Konfigurationssicherung, Status-/Hook-Kombination und Simulatorzustände. Der optionale lokale Borg-Test prüft zusätzlich eine echte Nachsicherung einschließlich Streaming-SHA256 ausschließlich mit synthetischen Daten.

`./app/test-preview.sh` baut Swift-Modell-/Prozessprüfungen und erzeugt ein temporäres Projekt mit anonymisierten Profilen. Es testet die App gegen den echten Python-Simulator und Offline-Validator, einschließlich Abbruch und Trennung echter/simulierter Status-/Logdaten. Es werden keine produktiven Statusverzeichnisse gelesen. Aktuelle Testergebnisse und App-Buildanleitung: [Spec-02-Bericht](SPEC-02-IMPLEMENTATION.md), [App-Anleitung](../app/README.md).

## Erweiterung Spec 03

`tests/test_spec03.py` prüft Release-/Konfigurationsbindung, Hashes/Modi/Symlinks, Wartung, Schlüsselmetadaten, Programme, Freigaben, kontrollierte Aktivierung und Rollback. Die echte Rootquelle wird nicht als root ausgeführt. Aktivierungstests verwenden eine temporäre Skriptkopie mit simulierten Systemkommandos. Native Argumentprüfungen laufen mit den tatsächlich kompilierten Gateways; für positive Environment-/flock-/Execprüfungen werden nur temporäre Standardbenutzer-Testkopien mit entferntem Rootguard und festem harmlosen Testskript kompiliert. Die ausgelieferten Programme haben keine Test-Bypassoption.

Pakettests bauen und expandieren ein synthetisches `.pkg`, kontrollieren Rootbesitzer aus dem BOM und bestätigen, dass keine Installationsskripte oder aktiven Systempfade enthalten sind. Es wird niemals `/usr/sbin/installer` ausgeführt. Die Swift-Appprüfungen testen zusätzlich Freigabestufen, feste Befehle und die Ablehnung echter Jobs ohne Installation.

Die tatsächliche Rootinstallation, sudo-Integration, APFS-Hardware und Restore-Abnahme sind damit ausdrücklich noch nicht bestätigt. Aktueller Bericht: [Spec 03](SPEC-03-IMPLEMENTATION.md).

## Erweiterung Spec 04

`tests/test_spec04.py` verwendet fiktive UTC-/IANA-Uhren und simulierte Bedingungen/launchctl-Befehle. Es deckt Tagesquote, manuelle Erfolge, Preflight ohne Versuchszählung, Warnung/Retry, DST, Clock-Rollback, Mitternacht, Pause, Crash-Recovery, Parallelität und eigene Agentverwaltung ab. Reine native `EventRules` werden in den Swift-Appprüfungen getestet. Der Watcher wird in Tests nicht als Benutzer-Agent registriert oder gegen echte Hardwareereignisse gestartet.

Die Pakettests expandieren ein temporäres Paket und kontrollieren Rootbesitzer, inaktive Vorlage und Bibliotheksabhängigkeiten: nur der Benutzerwatcher erhält AppKit/IOKit, nicht die Rootgateways. Der optionale Borg-Test bleibt auf ein synthetisches Wegwerf-Repository begrenzt. Aktuelle Zahlen stehen im [Spec-04-Bericht](SPEC-04-IMPLEMENTATION.md).

## Erweiterung Spec 05

`tests/test_spec05.py` prüft den Projekteditor in Wegwerfprofilen: atomare Teilprofile, vollständige manuelle Nachweise, ungültige oder unbekannte Eingaben, Konflikte bei Host-/Regeländerungen, Symlinks, Eigentümer-/Rechtegrenzen, Rootablehnung, den macOS-Systemalias `/tmp`, fremde Benutzerprofile und rein lesende lokale Borg-Hinweise. Die nativen Modelltests verwenden die tatsächliche JSON-Schnittstelle für Laden, fehlerhaftes Speichern und erfolgreiches Speichern eines synthetischen Profils. Aktuelle Ergebnisse stehen im [Spec-05-Bericht](SPEC-05-IMPLEMENTATION.md).


## Spec 06

`tests/test_spec06.py` prüft alte Dienstzustände und Sperren, unbekannte launchctl-Fehler, Pausierungsreihenfolge und Rennen mit startenden Jobs, begrenzte Restoremetadaten, reguläre Dateiauswahl, Symlink-/Pfad-/SHA256-Fehler, unveränderte Referenzen, Streamlimits/-deadlines, Schutz vor operativem Restore aus dem Projekt, Paket-/Profil-/Startdateibindung und die Reihenfolge der ausdrücklich bestätigten Inbetriebnahme. Installations- und Dienstaktionen werden in diesen Tests ausschließlich aufgezeichnet. Der optionale lokale Borg-Test führt den tatsächlichen Restoreprüfer gegen ein synthetisches Wegwerf-Repository aus.
