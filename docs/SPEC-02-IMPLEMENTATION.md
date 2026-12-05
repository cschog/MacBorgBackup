# Implementierungsstand – Spec 02

Stand: 02.12.2026. Native App-Vorschau 0.2.0; gemeinsame Engine mit Nachsicherung und Mailintegration.

## Sichtbares Ergebnis

`releases/MacBorgBackup Preview.app` ist eine native ARM64-App aus Swift und SwiftUI mit Menüleistensymbol, Übersicht, Rechnerauswahl, Konfigurationsprüfung und Protokollansicht. Sie ist lokal ad-hoc-signiert und kann direkt aus dem Projekt gestartet werden. Ein Swift-Package und Buildskript liegen unter `app/`.

Der Testlaufknopf startet einen separaten Python-Simulator. Erfolg, Cloud-Warnung, Verbindungsfehler und kontrollierter Abbruch werden als echte Prozess-/Dateiinteraktion dargestellt. Die App pollt versionierte Statusdateien und liest begrenzte Protokollausschnitte. Simulationen sind durchgehend gekennzeichnet und getrennt von vorhandenen echten Ergebnissen. Die Protokollansicht unterscheidet Simulation, echtes Hauptbackup und echte Nachsicherung. Echte Dateien werden nur innerhalb der jeweiligen konfigurierten Logverzeichnisse angezeigt.

Produktive Backupstarts sind in der App nicht freigegeben. Keine Installation oder Migration, keine Änderungen an Dockereinstellungen, APFS, LaunchAgents, sudoers, SSH-Konfigurationen oder Legolas.

## Neue und erweiterte Komponenten

| Bereich | Ergebnis |
|---|---|
| `app/Sources/MacBorgBackup/` | App-Einstieg, Swift-Datenmodelle, Prozess-/Statusmodell, SwiftUI-Ansichten |
| `app/Package.swift`, `Info.plist`, `build-preview.sh` | Xcode-/Buildgrundlage, natives Bundle und lokale Signatur |
| `app/Tools/MakeIcon.swift` | Lokales App-Icon aus einem SF Symbol, PNG-/ICNS-Ausgabe |
| `app/Tests/`, `test-preview.sh` | Swift-Modellprüfung und App-/Python-Prozessintegration mit anonymisierten temporären Profilen |
| `engine/python/macborg/preview.py`, `macborg-preview.py` | Rein synthetischer Simulator, keine System-/Backupoperationen |
| `engine/python/macborg/fallback.py`, `macborg-fallback.py` | Gemeinsame sichere Kandidatenerkennung, Live-Ergänzung und SHA256-Verifikation; separate Nur-Plan-CLI |
| `engine/python/macborg/mail.py`, `borg-mail-client.py` | Kombinierter Bericht, lokale Outbox, Belege und explizite Vorschau-/Flush-CLI |
| `engine/python/macborg/config_backup.py` | Gemeinsames automatisches Konfigurationsbackup vor Snapshots |
| `agent.py`, `backup.py`, `system.py`, `ssh.py` | Einbindung der neuen Phasen, JSON-Borg-Logs, begrenzte Streaming-Verifikation, getrennte Exit-Code-Felder |
| `config.py`, `schema.json`, Profile | Aktivierbare Mail-/Fallbackfelder, optionales `config_backup.enabled`, strengere Mailparameterprüfung |
| `tests/test_spec02.py`, `test_local_borg.py` | Neue Fehler-/Integrationsprüfungen einschließlich echtem lokalem Ergänzungsarchiv |
| Dokumentation | Spec 02, App-Anleitung, Implementierungsbericht und aktualisierter Einstieg |

Die Referenzen bleiben unverändert. Die lokalen Rechnerprofile bleiben Git-ignoriert. Mail und Fallback bleiben in diesen Profilen deaktiviert; offene Betriebsparameter bleiben offen. `.gitignore` schließt zusätzlich lokale Vorschauzustände und Swift-Package-Benutzerdaten aus.

## Ablauf der Nachsicherung

Nach echtem Hauptbackup mit Code 1 und `fallback.enabled=true` wird das abgeschlossene Hauptprotokoll ausgewertet. Erlaubt sind nur read/open mit Errno 60/11 in konfigurierten Quell-/Cloudgrenzen. Symlinks, Pfadtraversierung, nicht reguläre Dateien und Größenüberschreitungen werden abgelehnt.

Der Hauptarchivname wird vom Agenten strukturiert übergeben. Er muss in der Repositoryliste vorkommen; ein bereits vorhandenes `<Hauptarchiv>-live` wird niemals überschrieben. Die Live-Dateien werden vor der Sicherung gehasht, als Ergänzungsarchiv gesichert und einzeln per extract --stdout mit Ausgabe-/Zeitlimit geprüft. Abschließend werden Live-Inhalt und Dateiidentität erneut geprüft. Nicht bestätigte Dateien bleiben Warnungen. Der Hauptstatus 1 bleibt auch bei vollständiger Verifikation bestehen.

Nachsicherungsprotokolle enthalten keine Hauptstatistik; Hauptprotokolle werden nicht nachträglich als Eingabe mit Fallback-Ausgaben vermischt. Die Engine-Sperre gilt auch während Ergänzung und Verifikation.

## Mail und Konfigurationsbackup

Der kombinierte Bericht entsteht nach der Bereinigung und enthält Hauptstatus, Ergänzungsarchiv, SHA256-Zahlen, offene Fehler und Logpfade. `main_exit_code` bewahrt den Borg-Hauptstatus; `backup_exit_code` das Ergebnis nach Nachsicherung/Cleanup; `exit_code` berücksichtigt zusätzlich Versandprobleme als Warnung. Der Mailtext bezeichnet das Sicherungsergebnis, da ein Versandfehler erst während der Übergabe festgestellt werden kann.

Eine separate flock-Sperre schützt Einreihung und Flush. Wartende Nachrichten enthalten die ursprünglichen Adressen und den ursprünglichen msmtp-Account. Reguläre Wiederholungen derselben Run-ID werden anhand von Belegen nicht erneut versendet. SMTP-Annahme bedeutet keine nachgewiesene Zustellung an das Zielpostfach. Ein Absturz exakt zwischen Annahme und Beleg kann weiterhin zu einer Wiederholung führen.

Das optionale Konfigurationsbackup schreibt vor dem Snapshot ausschließlich Code, Schema und ausgewählte öffentliche Konfigurationsdateien atomar nach `~/.config/MacBorgBackup/config.tar.gz`. Dieser Pfad liegt im bisherigen Umfang beider Profile. Keine Schlüsseldateien und keine SMTP-Geheimnisse werden aufgenommen.

## Validierung

- 80 Python-Tests erfolgreich, einschließlich des optionalen echten Borg-Tests auf ausschließlich temporärem lokalem Repository.
- 30 Swift-Modell-/App-Prozessprüfungen erfolgreich: Statusdekodierung, Versions-/Bereichsfehler, Profilwahl, echte lokale Konfigurationsprüfung sowie Erfolg/Warnung/Fehler/Abbruch über den Simulator.
- ARM64-App mit Swift 6.4.2 gebaut, Bundle-/Signaturprüfung und gerenderte SwiftUI-Ansicht geprüft.
- Alle Engine-/Test-Pythondateien auf Kompilierbarkeit und alle Shellskripte auf Syntax geprüft; unveränderte Referenzprüfsummen abgeglichen.
- Kein produktiver Backup-, Nachsicherungs-, Docker-, APFS- oder Mailtest.

Reproduzierbare Befehle stehen in `app/README.md` und der Projekt-README. Der Swift-Test erzeugt ein temporäres Projekt mit anonymisierten Profilen und temporären Statuspfaden; er liest keine produktiven Statusverzeichnisse.

## Kompatibilität, Abweichungen und Grenzen

Die neue Engine akzeptiert bisherige Profile ohne `config_backup`; es bleibt dann ausgeschaltet. Neue Profile setzen diesen optionalen Parameter. Ältere strikte Validatoren lehnen den neuen Schlüssel bewusst ab. Statusversion 1 wird additiv erweitert; die App ignoriert unbekannte Zusatzfelder.

Die Swift-App verwendet ObservableObject/Published statt Makro-basierter Observation, damit der Build auch ohne zusätzlichen Makro-Sandboxprozess reproduzierbar ist. Das ändert die native SwiftUI-Ausführung nicht. Für die Xcode-Entwicklung genügt ein Swift-Package; es wurde noch kein separates `.xcodeproj` erzeugt.

Der Vorschau-Build bleibt im Projekt und nutzt die dortigen Engine-/Config-Dateien sowie Homebrew-Python. Er ist noch kein eigenständig verteilbares, notarisiertes Produkt. Bei fehlendem Python bleiben Prozessaktionen deaktiviert. Die derzeitige feste Pythonpfad-Erkennung und die produktive Helper-Anbindung sind vor Verteilung weiterzuentwickeln.

Offen aus Spec 01: beide Repository-IDs, Blackpearls tatsächlicher Schlüsselpfad und unabhängiger Guard-Nachweis. Vor produktivem Betrieb fehlen weiterhin Hardware-/TCC-/APFS-/Docker-Abnahme und ausdrücklich freigegebene Rechteintegration. Keine Werte wurden erfunden.

Die Fallback-Sicherung ist ein Live-Zusatz mit Erkennung von Änderungen, keine atomare Cloud-Sicherung. Ein aktiv konkurrierend verändertes Dateisystem kann weiterhin zwischen Prüfung und Borg-Lesezugriff wechseln; abweichende Inhalte werden nicht als erfolgreich verifiziert. Die Limits begrenzen Datenumfang, nicht die Gesamtdauer der anfänglichen Cloud-Dateilesung. Es gibt keine automatische Archivbereinigung.

## Nächste Phase

Spec 03 sollte die produktive App-/Helper-Anbindung, vertrauenswürdige versionierte Installation, offene Identitäts-/Guard-Werte und eine explizite Hardware-/Restore-Abnahme behandeln. Erst danach echte Backupbuttons und anschließend Zeitsteuerung mit Deckelstatus, Tagesquote und Wiederholungen freigeben. Die vorhandenen produktiven Sicherungen bleiben bis dahin unabhängig unverändert aktiv.
