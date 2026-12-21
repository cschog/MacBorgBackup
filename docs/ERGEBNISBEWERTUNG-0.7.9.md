# Ergebnisbewertung – Kandidat für 0.7.9

Separater Entwicklungsstand auf Basis der sauberen Merlin-Referenz 0.7.7. Keine Installation oder Änderung auf Blackpearl. Versionskandidat 0.7.9 (App Build 79) nach lokalen Prüfungen vorbereitet; produktive Installation und Merlin-Abnahme stehen aus.

## Fachlicher Vertrag

`result_status`: `OK`, `OK_NACHSICHERUNG`, `WARNUNG`, `FEHLER`. UI und Mail zeigen für `OK_NACHSICHERUNG` „OK – nachgesichert“. `exit_code` bleibt der unveränderte Prozessstatus. `borg_exit_code` bezeichnet separat den aus der vorhandenen Borg-Meldung ermittelten ursprünglichen Exit-Code (null ohne eindeutigen Nachweis). Schema bleibt 1; Felder sind additiv, ältere Statusdateien bleiben lesbar.

Der neue Status erfordert Hauptarchivnachweis, Borg-Warnstatus und Gesamtergebnis 1, ausschließlich bekannte read/Errno60-Timeouts, identische Mengen diagnostizierter Live-Pfade, Fallback-Kandidaten und einzeln SHA256-verifizierter Dateien, vollständige Zähler, keine anderen Fehler und das tatsächlich fertig gemeldete Fallback-Archiv. Unbekannte Borg-/Fallback-Ausgaben verhindern die Hochstufung. Auswertung rein anhand vorhandener Protokollnachweise; keine erneute Sicherung oder neue SHA256-Methode.

`file_diagnostics` enthält Snapshot-Pfad, Live-Pfad, Operation, Errno und Ursache. Mail nennt die betroffenen Pfade und Operation timed out als Diagnosekategorie. Live-Nachsicherung kann vom Snapshot-Zeitpunkt abweichen; Hinweis in Mail, JSON und Erfolgszusammenfassung.

## Tatsächlicher Lauf vom 15.12.2026

Archiv Merlin-2026-12-15_05-00-37: zwei Fehler, nicht einer:

- Desktop/KanuMonitoring/KanuMonitoring.xcodeproj: scandir / Errno 60 / Operation timed out: 10. Kein Nachsicherungsnachweis.
- Documents/ChatGPT/KanuControl/perf-001-diagnose/.git/index 2: read / Errno 60 / Operation timed out. Erfolgreich nachgesichert und SHA256-verifiziert.

Dieser Lauf MUSS WARNUNG bleiben. Der bestehende Fallback-Parser ignoriert scandir; seine Meldung „Andere Fehler: 0“ beweist deshalb keine Vollständigkeit. Der Mechanismus bleibt unverändert. Die neue Diagnose liest alle Operationen unabhängig davon.

Regression: gekürzte Originalprotokoll-Fixture mit Quellenhash; zusätzlich synthetischer vollständig kompensierter Fall, fehlende Kandidaten/Archive, unvollständige Verifizierung, SHA256-Fehler, unbekannte Meldungen, Cleanupfehler, Status-/Mailvertrag und Exit-Codes.

## Monitoring und Rollout

Shell-Tagesmarker/Retry und bisherige numerische Auswertung bleiben unverändert: Code 1 verursacht weiterhin keinen Retry. Vorhandenes Monitoring, das nur exit_code auswertet, sieht weiterhin eine Warnung. Für fachliche Erfolgsauswertung explizit result_status in {OK, OK_NACHSICHERUNG} verwenden, unbekannte Werte konservativ behandeln. Keine externen Monitor-Konfigurationen verändert oder deren Live-Abnahme behauptet. Swift liest das neue optionale Feld und behält bisherige Labels bei fehlenden/unbekannten Werten.

Vor Release: neue UI auf Merlin installieren und Anzeige prüfen, einen realen Lauf einschließlich Mail und Cleanup beobachten. Erst danach den Versionskandidaten 0.7.9 freigeben und separat in den aktuellen Blackpearl-Stand übernehmen. Die Blackpearl-Kopie enthält eigene jüngere Änderungen und wird nicht durch diese Merlin-Kopie ersetzt. Snapshot-Erstellung, Borg-Aufrufe, Fallback, SHA256, Repo, Retention, LaunchAgents und Zeitpläne bleiben bytegleich.

## Prüfergebnis und Kandidat

312 Python-Tests erfolgreich (1 optional übersprungen), 102 Swift-/App-Prüfungen erfolgreich, 6 gezielte Ergebnis-/Mailtests erfolgreich. Sicherungskern, Snapshot, Fallback und Agent bytegleich zur Referenz. Strict-Paketbau und App-Build erfolgreich. Kandidat: releases/result-0.7.9/MacBorgBackup-Merlin-0.7.9-d53b8577b40a.pkg; SHA256 e36309049f9c97ffcc0a0bd4d2dd2fe136625710e1b10b1f4276c76c7926d2cb. Paket entpackt und 66 Engine-/Installer-Quelldateien gegen Entwicklungsstand verglichen. Kein Paket installiert, keine App geöffnet, kein neuer produktiver Lauf gestartet. Prüflogs: releases/result-validation/.

## Korrigierter Installationskandidat

Nach dem GUI-Installationsversuch zeigte sich: Der Hauptordner enthielt noch den bei einem vorzeitigen Build erzeugten 0.7.7-Deskriptor. Der separate 0.7.9-Unterordner wurde von der vorhandenen Paketauswahl nicht gelesen. Hauptordner jetzt mit dem bestehenden Builder neu erstellt; verbindliche Auswahl ist 0.7.9-f4001f1ee383, SHA256 0b4a9f1a1408edac12dcf95efdc479da750e10452df421c40a7d6f8d130945e1. Der frühere Kandidat d53b8577b40a ist damit überholt.

GUI-Installer kopiert geprüfte Paketbytes vor dem nativen Administratordialog in ein privates temporäres Verzeichnis unter /private/tmp, prüft dort erneut SHA256 und entfernt die Kopie nach Abschluss. Damit benötigt der privilegierte installer keinen direkten Zugriff auf Documents. Kein Änderung an Backupablauf, Zeitplan oder Berechtigungsumfang. Offline-Paketprüfung bestätigt can_start=true, beide Versionen 0.7.9, Profilbindung korrekt. Administratorinstallation weiterhin durch Benutzer auszuführen.

## GUI-Diagnose Snapshot-Berechtigung

Nach fehlgeschlagenem Engine-Aufruf liest die GUI asynchron die letzten maximal 64 KiB des Hauptprotokolls im erlaubten Logordner. Bei konkreter mount_apfs-Meldung „volume could not be mounted: Operation not permitted“ erscheint im vorhandenen orangefarbenen GUI-Fehlerfeld ein Hinweis auf Festplattenvollzugriff, App-Neustart und erneuten Snapshot-Test. Code 77 allein löst diesen Hinweis nicht aus; andere Diagnosen bleiben erhalten. Nur App geändert und neu gebaut; kein Engine-Paketwechsel und kein Snapshot-Test gestartet. Drei zusätzliche App-Tests prüfen die Zuordnung.

## Sichtbarer Snapshot-Checkpunkt

Einrichtung zeigt einen eigenen technischen Checkpunkt „Snapshot-Test bestanden“, „mit Warnungen (Code 1)“, „fehlgeschlagen“ oder „steht aus“. Grün ausschließlich bei beendetem, nicht simuliertem und nicht zurückgestelltem Test ohne Warnungen mit Code 0, passender aktiver Release-ID und Konfigurationsprüfsumme. Die persönliche Hardware-/Snapshot-Abnahme bleibt separat und wird nicht automatisch erteilt.

Abgeschlossene Testergebnisse werden GUI-seitig unter app/Logs/SnapshotTests/<Host>.json gespeichert und nach Neustart wieder eingelesen, auch nach einem späteren Verbindungstest. Dies ist ein Anzeigebeleg, keine privilegierte Freigabe. Bei Fehlern wird die konkrete Diagnose aus dem erlaubten Hauptprotokoll geladen und am Checkpunkt angezeigt. Dazu zählen mount_apfs-Zugriffsfehler und Errno-Lesewarnungen. Neuer Release oder geänderte Konfiguration entwertet den bisherigen grünen Checkpunkt. Kein Eingriff in Snapshot-/Backup-Engine.

Der reale Lauf 27c9fb93f7e7492b88ce6fe98e11a51d vom 15.12.2026 11:54 endete mit Code 1: Snapshot eingebunden, Borg-Dry-Run mit scandir/Errno60-Timeout bei Desktop/KanuMonitoring/KanuMonitoring.xcodeproj. Kein Archiv erstellt, keine erfolgreiche Testabnahme. Docker laut Protokoll wiederhergestellt.
