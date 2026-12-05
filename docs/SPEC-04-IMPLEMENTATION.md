# Implementierungsstand – Spec 04

Stand: 02.12.2026. App 0.4.0, Engine 1.0.0-spec04.

## Ergebnis

Die automatische Steuerung und native Automatikansicht sind als Entwicklungsstand implementiert. Die Automatik ist in beiden Rechnerprofilen deaktiviert. Kein neuer Agent wurde registriert oder gestartet, keine bestehende Automatik verändert und keine produktive Sicherung ausgeführt.

## Komponenten

| Datei/Bereich | Aufgabe |
|---|---|
| `engine/python/macborg/scheduler.py` | Reine Kalenderentscheidungen, UTC-/Zeitzonenlogik, Tages-/Retryjournal, Abbruch-/Ergebniswiederherstellung |
| `engine/python/macborg/conditions.py` | Strukturierte read-only Konsolen-/Deckel-/Batterieabfrage |
| `engine/python/macborg/automation.py` | Offline-Zeitplanreport, explizite eigene Benutzer-Agentverwaltung und Pause |
| `engine/python/macborg-schedule.py` | Getrennte Vorschau-/Verwaltungs-CLI, immutable Dispatch bei echten Aktionen |
| `agent.py` | Automatische Entscheidungen unter Engine-flock, späte Versuchszählung, Vorbereitungs-Recheck, Tageserfolg auch aus manuellen Läufen |
| `installer/native/EventWatcher.swift` | Unprivilegierte NSWorkspace-/IOKit-Ereignisbrücke mit höchstens einem eigenen Kindprozess |
| `installer/native/EventRules.swift` | Isoliert testbare Erkennung von Tagesfenster, Aufklappen, Review, Fortsetzen und Intervall |
| `installer/build-release.py` | Version 0.4, Ereignisprogramm und inaktive Benutzer-Agentvorlage im Versionspayload |
| `config/schema.json`, Profile | Aktivierbare, aber weiterhin deaktivierte Steuerung; explizite IANA-Zeitzone; bekannte Notebook-Deckelpflicht |
| Native App | Automatikansicht, Szenarien, Freigaben, Pause/Fortsetzen und ehrliche Anzeige zurückgestellter Backups |
| `tests/test_spec04.py`, Paket-/Swift-Tests | Kalender, Wiederanlauf, Verwaltung, Status-/Prozess-/Ereignisregeln und Payloadprüfungen |

## Verhalten

Ab 08:00 in Europe/Berlin wird bei aktivem Konsolenbenutzer und geeignetem Deckelzustand geprüft. Ein bestätigter Erfolg – auch manuell – erfüllt die Tagesanforderung. Tatsächliche automatische Versuche zählen erst nach erfolgreicher Vorprüfung. Schwere Fehler können mit Abstand wiederholt werden; Warnungen stoppen automatische Wiederholungen für diesen Tag. Ein lediglich vorgemerkter Mailbericht erzeugt kein zweites Datenbackup.

Alle Trigger verwenden dieselbe flock-Sperre und dasselbe Journal. Sommerzeit, zurückgestellte Uhren, Mitternacht und parallele Aufrufe sind berücksichtigt. Kalenderentscheidungen bleiben getrennt von tatsächlichen Backupstatusdateien. Ein übersprungener Tick erzeugt keinen vorgetäuschten erfolgreichen Backupstatus.

Der eigene Benutzer-Agent arbeitet unabhängig von der geöffneten App. Der Watcher empfängt Wake-Meldungen und erkennt Lid-/Kalenderübergänge beim 15-Sekunden-Polling. Regelmäßige Prüfungen erfolgen alle 900 Sekunden; Ereignisse umgehen keinen Vorprüfungs-/Retry-Cooldown. Es gibt keine Änderung mit pmset und keine Aufweckplanung des Macs.

Die Paketpayload enthält nur die inaktive Vorlage `installer/launchd/scheduler.plist` und das Benutzerprogramm. Registrierung muss nach vollständiger Freigabe ausdrücklich im Benutzerkontext erfolgen. Bestehende fremde Dateien, Labels und die bisherigen Merlin-/Blackpearl-Agenten werden nicht verändert. Pause hat eine eigene Controlsperre und beendet keine laufende Sicherung. Abmeldung verweigert eine belegte Engine-Sperre.

## Wiederanlauf und Protokolle

`state_dir/scheduler.json` speichert aktuelle, identitätsgebundene Entscheidungen und einen rollierenden Zeitraum von 32 Tagen tatsächlicher Versuche. Erfolg/Warnung und zuletzt beobachtete Zeit werden gesondert erhalten. Eine andere Repositoryidentität oder unbekannte/beschädigte Struktur führt zum sicheren Stopp statt zum Reset.

Bei einem berechtigten Wiederanlauf wird verwaister Docker-/Snapshotzustand vor einer neuen Entscheidung bereinigt, auch bei Pause. Unterbrochene Versuche bleiben unbestätigte Fehler und erhalten einen Cooldown. Noch laufende Borg-Prozesse halten die geerbte Sperre. Ein bereits im Journal bestätigtes Endergebnis kann eine beim Prozessabbruch noch unfertige Statusdatei reparieren.

`scheduler-mail.json` begrenzt Outbox-Wiederholungen unabhängig von neuen Datenbackups. `scheduler-error.json` erhält Fehler vor Eröffnung des normalen Backuplogs. Die App zeigt einen solchen Fehler, solange keine neuere erfolgreiche Planentscheidung vorliegt. Es wurden in dieser Entwicklung keine Nachrichten versendet.

## Tests

**199 Python-Tests und 71 Swift-/App-Prüfungen erfolgreich.** Alle 14 Shellskripte bestanden die Syntaxprüfung, alle 39 Pythondateien die Kompilierbarkeitsprüfung. Die 17 Referenzdateien blieben unverändert. Geprüft werden:

- Alle bisherigen Engine-, Privilegien-, Aktivierungs-, Paket- und lokalen Borg-Fälle.
- Fiktive Uhrzeiten vor/nach 08:00, Tageslimit, manuelle Erfolge, Warnungen und Vorprüfungsfehler ohne Versuchszählung.
- Sommerzeitlücke, doppelte Herbststunde, zurückgestellte Uhr, Mitternacht und Retryabstand ab Laufende.
- Aktive/inaktive Sitzung, offener/geschlossener/unbekannter Deckel und Desktop ohne Sensor.
- Pause während Vorprüfung/Backup, Recovery vor Pause, beschädigte Journale, Repoidentitätswechsel und paralleler Aufruf.
- Registrierung/Abmeldung ausschließlich mit temporären Benutzerverzeichnissen und simuliertem launchctl; Bootstrap-/Kickstartfehler und fremde Definitionen.
- Swift-App-Szenarien und reine native Ereignisregeln ohne echte Ereignisregistrierung.
- Echte Testpakete und `otool`-Prüfung: Rootgateways bleiben ohne AppKit; nur der Benutzerwatcher erhält AppKit/IOKit.

Keine tatsächliche Rootinstallation, neue launchd-Registrierung, produktive APFS-/Docker-/Repository-/SMTP- oder Wake-/Lid-Hardwareprüfung.

## Offene Voraussetzungen und Grenzen

Die bekannten Repository-IDs, der unabhängige Guard-Nachweis und Blackpearls tatsächlicher Schlüsselpfad bleiben offen. Hardware-/TCC-/Restore-Abnahme und bewusste Entscheidung zur bisherigen Automatik fehlen weiterhin. Die neuen Pakete sind lokale unsignierte Entwürfe; die App ist lokal ad-hoc-signiert.

Die Tagesquote gilt für die gemeinsame neue Engine, nicht für unabhängig laufende bisherige Sicherungsskripte. Eine Migration oder das Abschalten alter Agenten wird nicht automatisch vorgenommen. Rootaktivierung setzt die bisherigen Freigaben weiterhin zurück.

Wake-/Lid-Ereignisse sind Anlässe zur Prüfung und keine Echtzeitgarantie. Aufklappen wird normalerweise innerhalb 15 Sekunden erkannt, wenn der Mac läuft und der Agent eingerichtet ist. Schlafen verhindert jede Ausführung; nach dem Aufwachen wird nachgeholt. Ein geschlossener oder unbekannter Notebookdeckel führt vor einem neuen Backup zum Aufschub. Ein Schließen während des bereits laufenden Backups bleibt eine mögliche Unterbrechung, deren Grenzen aus Spec 01 weiter gelten.

Die Appvorschau liest standardmäßig einen Plan mit angenommenem offenen Deckel und aktiver Sitzung; sie behauptet keine Live-Hardwareprüfung. Tatsächliche frühere Entscheidungen werden separat angezeigt. Die Dateipräsenz eines LaunchAgents ist keine Zusicherung seines aktuellen launchd-Prozesszustands.

## Nächster Betriebsschritt

Vor einer tatsächlichen Aktivierung zunächst die offenen Identitäten und Guard-Nachweise vervollständigen. Dann Strict-Paket, Installation, manuelle Verbindung-/Snapshot-/Restore-Abnahme und erst anschließend ein ausdrücklich freigegebener eigener Benutzer-Agent. Der genaue Ablauf steht in `installer/README.md`. Diese Entwicklungsphase führt keinen dieser produktiven Schritte automatisch aus.
