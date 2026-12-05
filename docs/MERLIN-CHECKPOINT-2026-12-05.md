# Merlin: geprüfter Entwicklungszwischenstand vom 05.12.2026

Dieser erste Git-Commit sichert auf ausdrücklichen Benutzerwunsch den erreichten Stand vor der Automatik-Abnahme. Er ist kein Release-Tag und keine endgültige Phase-1-Abnahme.

## Nachgewiesen

- GUI 0.7.3 und aktive Engine 0.7.2; Integritätsprüfung und manuelle Backup-Freigabe erfolgreich.
- Snapshot-Test der aktiven Engine erfolgreich, 28 konfigurierte Quellen.
- Manuelles Archiv `Merlin-2026-12-05_20-08-18`, Code 0, 652.056 Dateien. Borg-Dauer 3 Minuten 7,46 Sekunden; gesamter GUI-Aufruf etwa 234 Sekunden.
- Drei Dateien aus System-Datenvolume und Merlin_Daten per `borg extract --stdout` und SHA256 gegen unveränderte lokale Referenzen verglichen. Keine Dateisystem-Extraktion.
- Alle 28 Quellwurzeln in den Archivmetadaten vorhanden. Konfigurierte Ausschlüsse gelten weiter, insbesondere OneDrive. Dies ist keine vollständige Inhaltsprüfung aller Dateien.
- Alle fünf zuvor laufenden Docker-Container wieder aktiv; beide Datenbanken healthy. Die übrigen Container haben keine konfigurierten Healthchecks. Anwendungstests über die jeweiligen Weboberflächen sind damit nicht nachgewiesen.
- Snapshot-Mounts entfernt, Laufsperren frei, SSH-Master geschlossen.
- Mailtransport erfolgreich, Outbox leer und Empfang des passenden Berichts vom Benutzer bestätigt.
- 279 Python-Tests durchgelaufen, davon ein optionaler Borg-Test übersprungen; 88 Swift-Modell-/App-Prüfungen bestanden.

## GUI-Änderungen

Installation und manuelle Tests sind getrennt. Die persönliche Backup-Abnahme erfolgt über einen GUI-Dialog mit nativer macOS-Administratorbestätigung. Backup-Starts zeigen ein kompaktes Fortschrittsfenster; Schließen unterbricht das Backup nicht. Docker wird beim Wiederstart von der GUI verborgen. Borg-Warnungen bleiben auch nach erfolgreicher Nachsicherung erhalten und werden im JSON-Status und Abschlussbericht benannt.

## Offen

Die neue Automatik ist deaktiviert. Aktivierung, Nachweis eines regulären automatischen Laufs, endgültige Phase-1-Abnahme und Release-Tag stehen aus. Blackpearl ist noch nicht abgenommen. Lokale Prüfberichte, Paketdateien und Rechnerprofile bleiben außerhalb von Git.
