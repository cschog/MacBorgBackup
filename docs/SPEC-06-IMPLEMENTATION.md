# Umsetzung Spec 06

Stand: 03.12.2026. App 0.6.0, Engine 1.0.0-spec06.

## Ergebnis

Merlin erhält ein vollständig ausgefülltes Betriebsprofil mit deaktivierter neuer Automatik, einen Strict-Paketbau und einen geführten Einstieg in das erste manuelle Backup. **Einrichtung** in der nativen SwiftUI-App prüft den Paketbeleg und öffnet den passenden Terminal-Startbefehl. Die konkrete Bedienung beschreibt [Merlin: erstes manuelles Backup](MERLIN-FIRST-BACKUP.md).

`macborg.commissioning` prüft Paket-/Profilbindung und führt den interaktiven Ablauf als Standardbenutzer aus. Nur Apple Installer, launchctl für konfigurierte Systemdienste und der nach Installation rootgeschützte Aktivierer erhalten bei ausdrücklichen Schritten sudo. Das Projekt-Pythonprogramm wird niemals als root ausgeführt. Die Freigabe der alten Automatik wird vor dem Snapshot-Test dauerhaft zurückgenommen; Ausgangszustand und Sperren bleiben nachvollziehbar. Kein bisheriges Skript wird verändert. Finder-Metadaten (`.DS_Store`, AppleDouble-Dateien) werden bereits vor Manifest-/Prüfsummenbildung ausgeschlossen, weil Apple Installer sie bei der Paketbildung filtert. Ein Regressionstest deckt diesen Fall ab.

`macborg.legacy` liest Lade-/Deaktivierungszustände und konfigurierte Sperrpfade. Die neue Engine prüft sie vor jeder mutierenden Vorbereitung. `macborg.restore` liest exakt eine reguläre Archivdatei mit begrenzter Metadaten-/Datenmenge und vergleicht SHA256 und Größe mit einer vor/nach der Prüfung unveränderten Referenzdatei. `pf:` verhindert die versehentliche Auswahl ähnlich beginnender Dateipfade. Es gibt keine Dateiextraktion. Die operative CLI verlangt die geschützte aktive Version, Standardbenutzer und Engine-Sperre. Der Restorebericht überschreibt den Snapshot-Teststatus nicht.

## Tatsächlich ausgeführte Leseprüfungen

Unabhängiger Vergleich des rootgeschützten bestehenden Clientchecks mit Legolas: erwartetes Servermedium tatsächlich eingehängt, bestehende Repository-ID identisch. Guard-Code und alle Vorfahren rootgeschützt und ohne Gruppenschreibrecht; Guard prüft Mount-UUID, Repository-ID und laufendes Foto-Backup vor eingeschränktem Borg-Serve. Fingerabdruck des erzwungenen SSH-Schlüssels entspricht Merlins lokalem öffentlichen Borg-Schlüssel. Kein Serverzustand verändert.

Zusätzlich bestätigte der tatsächliche Borg-Zugang Repository-ID und einen SHA256-Vergleich der vorhandenen Testdatei aus `Merlin-2026-12-02_05-00-31` (309 Byte). Das ist ausdrücklich ein Lese-Vortest, keine fingierte Hardware-/Restore-Abnahme einer noch nicht installierten Version. Lokale Nachweise liegen im ignorierten Merlin-Profilverzeichnis.

## Offene Vor-Ort-Schritte

Die ausgelieferte Anleitung verlangt bewusste Legacy-Pause, Installation/Aktivierung, Verbindungstest, tatsächlichen APFS-/Docker-Test, erneuten Restoretest, persönliche Abnahme und expliziten Backupstart. In der Entwicklung wurden keine Dienste deaktiviert, keine neue Engine installiert, keine APFS-Operation und kein produktiver Backupstart ausgeführt. Blackpearls fehlende Werte bleiben offen.

## Validierung

**239 Python-Tests und 80 native Swift-/App-Prüfungen erfolgreich.** Einschließlich synthetischem lokalem Borg-Repository, tatsächlichem Restoreprüfer, Pakettests und injizierten Installations-/Dienstkommandos. 49 Pythondateien einschließlich unveränderter Referenzquellen kompilierbar; 14 Shellskripte sowie die beiden neuen Terminalstarter syntaktisch gültig. Alle 17 Referenzdateien sind SHA256-identisch.

Ausgelieferte Pakete:

- Merlin: `MacBorgBackup-Merlin-0.6.0-d34cd8b564a9.pkg` – Strict-Bau, `operational_ready: true`.
- Blackpearl: `MacBorgBackup-Blackpearl-0.6.0-e916f3d7ed6b.pkg` – Entwurf mit weiterhin offenen Angaben, `operational_ready: false`.

Beide Pakete bleiben zunächst inaktiv, enthalten keine Installationsskripte und werden gegen ihre Review- und internen Datei-Prüfsummen geprüft. Die native App ist lokal ad-hoc-signiert; Paketbelege und Terminalstarter sind kein Ersatz für eine Herausgebersignatur. Merlin kann die Inbetriebnahme jetzt beginnen; der echte Backupstart folgt erst den konkreten Prüfungen und Bestätigungen im Terminal.
