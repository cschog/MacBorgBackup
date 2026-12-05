# Implementierungsstand – Spec 03

Stand: 02.12.2026. App 0.3.0, Engine 1.0.0-spec03.

## Ergebnis

Spec 03 ist als Entwicklungsimplementierung umgesetzt: versionierte inaktive Installationspakete, native Privilegiengrenze, überprüfbare Aktivierung mit Rückfallverhalten, konfigurations-/releasegebundene Betriebsfreigaben und die native Appansicht **Einrichtung**.

Die produktive Einführung ist damit ausdrücklich nicht abgeschlossen. Kein Paket wurde installiert, keine Aktivierung oder Migration durchgeführt und kein echtes Backup/Snapshot-/Docker-/Mailtest gestartet. Die bisherigen Sicherungen und alle 17 Referenzdateien bleiben unverändert.

## Neue und erweiterte Dateien

| Bereich | Ergebnis |
|---|---|
| `installer/build-release.py` | Paketbau, vollständige Versionsdateien, SHA256, eindeutige Release-ID/Paketkennung, Prüfbericht und Strict-Modus |
| `installer/native/SnapshotGateway.swift` | Eng begrenztes natives Rootgateway mit frischem Exec-Environment |
| `installer/native/MaintenanceLock.swift` | Root-Aktivierungssperre mit flock und FD-Vererbung |
| `installer/macborg-activate.sh` | Geschützte Aktivierung, Wartung, eigene sudoers-Regel, Rollback und explizite Abnahme |
| `installer/README.md` | Konkreter späterer Installations-/Aktivierungs-/Abnahmeablauf |
| `engine/python/macborg/deployment.py` | Offlineintegrität und verbindliche Laufzeitfreigaben |
| `engine/python/macborg-readiness.py` | JSON-Schnittstelle für die native Einrichtungsansicht |
| `agent.py`, `snapshot.py`, `macborg-snapshot.sh` | Feste Gatewayanbindung, Release-ID und gebundener Konfigurationshash |
| `config.py`, `system.py` | Vollständige offene Betriebsgründe und Entfernung geerbter Shellhooks |
| `app/Sources/MacBorgBackup/` | Einrichtung, getrennte reale Aktionen, Bestätigung, Status und begrenzte feste Befehle |
| `app/Info.plist`, `app/Tests/ModelTests.swift` | Version 0.3.0 und zusätzliche Freigabe-/Befehlstests |
| `tests/test_spec03.py`, `test_snapshot_helper.py` | Neue Deployment-/Aktivierungs-/Native-/Pakettests und geänderter Helpervertrag |
| `docs/SPEC-03.md` und aktuelle Betriebsdokumente | Spezifikation, Architektur, Sicherheit, Tests, Konfiguration und Grenzen |

Die `.app`, je ein lokales Paket für Merlin/Blackpearl und die zugehörigen `.review.json`-Berichte liegen unter `releases/` und bleiben Git-ignoriert. Lokale Profilentwürfe bleiben unverändert offen und ebenfalls Git-ignoriert. Keine Schlüsseldateien oder Passwörter werden in Pakete aufgenommen.

## Sicherheits- und Betriebsverhalten

Pakete legen ausschließlich eine Version unter `/Library/Application Support/MacBorgBackup/versions/<Release-ID>/` ab. Sie enthalten keine Installationsskripte, keine aktive sudoers-Datei und keine Agenten. Ihre tatsächliche Installation wäre ein gesonderter bewusster macOS-Installer-Schritt.

Eine spätere Rootaktivierung darf ausschließlich aus dem installierten Rootbaum erfolgen. Sie kontrolliert Besitzer, Modi, Symlinks und Dateihashes. Wartungsmarker und flock verhindern reguläre parallele Engine-/Aktivierungsvorgänge; vorhandene Snapshotzustände blockieren die Aktivierung. Vorherige aktive Dateien bleiben geschützt erhalten; kontrollierte Fehler stellen sie sowie die eigene sudo-Regel wieder her. Auch ein Rückwechsel setzt die Abnahme zurück.

Die eigene Regel erlaubt nur den festen nativen Gatewaypfad. Das Gateway prüft Aktion, Token, PID und Konfigurationshash, verwirft geerbte Umgebungsvariablen und führt ausschließlich den festen APFS-Helfer über Apple bash aus. Es gibt keine allgemeine NOPASSWD-Rootshell und keinen frei wählbaren Programmpfad. Root führt weiterhin keinen Homebrew-/Python-/Borg-Code aus.

Der feste Benutzereinstieg dispatcht in den unveränderlichen Versionsbaum. Aktive Kopien und Versionsdateien müssen beide zum Manifest passen. Nach Erwerb der Engine-Sperre werden Release-ID und Konfigurationshash erneut geprüft, damit ein Aktivierungsrennen keinen Lauf mit vermischten Versionen startet.

Die App prüft die Einrichtung lokal. Reale Aktionen werden nur am festen installierten Engine-Einstieg ausgeführt. Die Engine erzwingt die Freigabe unabhängig von der App erneut. Check, Snapshot-Test und echtes Backup sind getrennt. Snapshot-Test und Backup erläutern ihre tatsächlichen Auswirkungen und benötigen die Bestätigung in der Oberfläche. Ein Projektprofil kann die Rootfreigabe nicht durch eigene Werte ersetzen.

Ein erfolgreiches Dry-Run-Ergebnis muss zu Release-ID und Konfigurationshash passen. Erst eine bewusste Rootbestätigung von Hardware-, Restore- und Alt-Automatik-Prüfung erlaubt manuelle Backups. Benutzerstatusdateien sind veränderbar; diese Bestätigung ist eine persönliche Administrationsentscheidung und keine fälschungssichere Hardwarebescheinigung.

## Tests und Nachweise

- **126 Python-Tests erfolgreich**, inklusive optionalem lokalen Borg-Test mit synthetischen Daten.
- **42 Swift-/App-Prüfungen erfolgreich**, inklusive Einrichtungsprüfung, Freigabestufen, festem Enginebefehl und Ablehnung echter Jobs ohne Installation.
- Echte erzeugte Testpakete wurden expandiert: ausschließlich Versionspayload, Rootbesitzer aus dem BOM und keine Installationsskripte bestätigt.
- Native Originalprogramme auf Protokoll-/Rootgrenzen geprüft. Positive Environment-/flock-/Execprüfungen liefen ausschließlich mit kompilierten temporären Standardbenutzer-Testkopien; ausgelieferte Programme enthalten keinen Testbypass.
- Aktivierung und Rollback anhand einer temporären Kopie mit simulierten Systemkommandos geprüft; die Rootquelle wurde nicht als root ausgeführt.
- Alle Shellskripte syntaktisch und alle Pythondateien durch compile() geprüft; ARM64-App gebaut und lokal signiert; Referenzprüfsummen unverändert.

Es wurden keine produktiven Repository-, Schlüsselbund-, SSH-, APFS-, Docker- oder SMTPprüfungen als Ersatz für die spätere Betriebsabnahme ausgeführt. Eine reine Zertifikatsidentitätsabfrage ergab keine gültige Code-Signieridentität. Pakete sind deshalb ausdrücklich unsignierte lokale Entwicklungsartefakte. Die App besitzt nur eine lokale Ad-hoc-Signatur.

## Aktuell blockierte Betriebsschritte

Für beide Rechner fehlen unabhängig bestätigte Repository-IDs und der Guard-Nachweis. Blackpearls tatsächlicher Schlüsselpfad ist in den Referenzen nicht enthalten. Die Paketentwürfe enthalten diese offenen Werte unverändert; Aktivierung lehnt sie ab. Es wurde kein Wert geraten oder ein Nachweis pauschal auf true gesetzt.

Darüber hinaus fehlen tatsächliche Rootinstallation/sudo-Abnahme, APFS-/TCC-/Docker-Hardwaretest, persönliche Restoreprüfung und Entscheidung zur bisherigen Automatik. Die App zeigt diese Trennung an; Verbindung/Snapshot-Test/Backup sind entsprechend nicht pauschal freigegeben.

## Verbleibende Grenzen

- Kein eigener XPC-/SMAppService-Installer und keine automatische Administratorabfrage in der App. Die bewusst getrennte Gateway-/Paketarchitektur vermeidet eine breitere privilegierte Oberfläche.
- Noch keine eigenständig verteilbare App mit eingebetteter Pythonlaufzeit, Developer-ID und Notarisierung. Die App bleibt im Projekt und nutzt die vorhandene Benutzerlaufzeit.
- Ohne signierten Herausgeberkanal ersetzt der Paketprüfbericht nur den Vergleich mit dem bewusst geprüften lokalen Build, keine Authentizitätsgarantie.
- Rootaktivierung und globale sudo-Wirksamkeit sind erst auf einem vollständig konfigurierten Zielrechner tatsächlich zu bestätigen.
- Ein harter Abbruch während der Dateitransaktion kann einen Wartungsmarker/unvollständigen Transaktionsbestand zurücklassen. Dann ist manuelle Administratorprüfung erforderlich; keine automatische Entfernung unbekannter Rootzustände.
- Abnahmeflags sind manuelle Nachweise. Live-Nachsicherung bleibt nicht atomar; die Grenzen aus Spec 02 gelten weiter.
- Keine Zeitsteuerung, automatische Migration, Archivlöschung oder Änderung bisheriger Agenten.

## Nächster konkreter Betriebsschritt

Zuerst die offenen Repository-/SSH-/Guard-Parameter unabhängig vervollständigen. Danach genau ein neues Strict-Paket prüfen und eine Installation ausdrücklich freigeben. Erst anschließend Verbindung, bewusst erlaubter Snapshot-Test und persönliche Hardware-/Restore-Abnahme durchführen. Der ausführbare Ablauf steht in `installer/README.md`.

Eine spätere Spec 04 kann nach dieser Betriebsabnahme die Zeitsteuerung und Migration behandeln. Solange die Nachweise fehlen, bleibt die bisherige produktive Sicherung unabhängig aktiv.
