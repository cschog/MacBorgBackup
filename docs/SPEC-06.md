# MacBorgBackup – Spec 06

## Erste manuelle Inbetriebnahme

Zielversion: App 0.6.0, Engine 1.0.0-spec06. Stand: 03.12.2026.

Diese Phase liefert eine tatsächlich für die manuelle Inbetriebnahme vorbereitete Merlin-Version. Die neue Zeitsteuerung bleibt deaktiviert. Blackpearl erhält die gemeinsame Engine, aber keine erfundenen Zugangsparameter.

### Anforderungen

1. Merlin-Repository-ID, Servermedium und vorhandenen SSH-Zwangsbefehl unabhängig von der lokalen Borg-Historie rein lesend überprüfen. Nachweise im lokalen Profil festhalten. Keine Serveränderung.
2. Einen Strict-Paketbau für Merlin ermöglichen. Ein pro Rechner erzeugter Startbefehl und ein JSON-Beleg binden Paket-SHA256, Release-ID, Startdatei und die drei Profildateien. Abweichungen verhindern den Start.
3. Native Einrichtung um den Einstieg in einen geführten Terminalablauf ergänzen. Dort Schritte einzeln bestätigen; Administratorpasswörter ausschließlich durch sudo im Terminal abfragen.
4. Bisherige Backupdienste und ihre Sperren aus Konfiguration erfassen. Nur nach ausdrücklicher Bestätigung deaktivieren und entladen; laufende Sicherungen verhindern das Entladen. Ausgangszustand dokumentieren. Keine bisherigen Skripte oder Archive löschen.
5. Ausschließlich Apple Installer und den anschließend rootgeschützten Aktivierer mit erhöhten Rechten ausführen. Kein Python-/Projektprogramm als root. Keine automatische neue Agentregistrierung.
6. Verbindung prüfen, anschließend bewusst bestätigten Snapshot-Test einschließlich Docker und Cleanup ausführen. Warnungen/Fehler stoppen den geführten Ablauf.
7. Eine vorhandene reguläre Archivdatei begrenzt per `extract --stdout` lesen. Exakte Pfadauswahl, Größe und SHA256 gegen eine unveränderte lokale Referenz prüfen. Keine Dateien extrahieren oder überschreiben. Ein gesonderter Bericht bindet Ergebnis an aktive Version und Konfiguration.
8. Erst nach persönlicher Hardware-, Restore- und Legacy-Abnahme rootgeschützt freigeben. Vor dem echten `--once` nochmals ausdrücklich bestätigen.
9. Die gemeinsame Engine verweigert mutierende Läufe, solange konfigurierte alte Dienste geladen oder nicht dauerhaft deaktiviert sind oder bekannte alte Sperren bestehen. Keine automatische Entfernung alter Sperren.

### Nachweise und Grenzen

Die Quellverweise und der frühe Lese-/Restoretest ersetzen keine Hardwareabnahme der neuen Installation. Diese erfolgt vor Ort. macOS-Datenschutz kann Festplattenvollzugriff für den Benutzerprozess und das native Snapshot-Gateway verlangen. Der Ablauf darf fehlende Quellen, Dockerfehler, unzugängliche Daten oder Restore-Abweichungen nicht als Erfolg darstellen.

Installation, Legacy-Pause, Snapshot-Test, Rootfreigabe und erstes echtes Backup werden in dieser Entwicklungsaufgabe vorbereitet, jedoch erst vom Benutzer im ausgelieferten Ablauf ausgeführt. Eine spätere Wiederaufnahme alter Dienste erfolgt ausdrücklich anhand des protokollierten Ausgangszustands.
