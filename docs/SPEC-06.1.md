# MacBorgBackup – Spec 06.1

Stand: 05.12.2026. Ausgangsversion App 0.6.0 / Engine 1.0.0-spec06. Ziel: App 0.6.1 bei unveränderter Engine-Version.

## Paketprüfung

Die vorhandene Paketprüfung tatsächlich ausführen, währenddessen Fortschritt anzeigen und Ergebnis unmittelbar darstellen. Erfolg enthält Paketname, App-/Engine-Version, Rechnerprofil, SHA256, Profilbindung, Operational Ready und lokale Prüfzeit. Fehler konkret anzeigen. Jeden Prüfversuch persistent protokollieren. Kein Installer, keine Aktivierung und keine Änderung bestehender Backups durch die Prüfung.

## Protokollansicht

Reale Dateien statt statischer Beispieldaten anzeigen. Simulation gesondert kennzeichnen und auswählen. Kategorien: Paketprüfung, Einrichtung, Verbindungstest, Snapshot-Test, Restore-Test, Backup-Läufe und System-/Engine-Meldungen. Datum und Uhrzeit lokal darstellen. Filter nach Datum und Kategorie, Aktualisieren, Kopieren und Finder-Zugriff anbieten. Fehlende Protokolle ausdrücklich benennen. Keine Betriebsergebnisse erfinden.

## Benutzerführung

Bereit, Wird ausgeführt, Erfolgreich abgeschlossen, Mit Warnungen abgeschlossen und Fehlgeschlagen sichtbar unterscheiden. Fehlende Voraussetzungen bei gesperrten Aktionen erklären.

## Sicherheit

Spec 06 bleibt gültig. In dieser Umsetzung keine produktiven Backup-Läufe, Dienstdeaktivierung, Installation, Automatikaktivierung oder Änderungen auf Legolas. Der vorhandene ausdrücklich bestätigte Inbetriebnahmeablauf bleibt für die spätere Benutzerabnahme erhalten.

## Qualitätssicherung und Auslieferung

Bestehende Tests vollständig einschließlich lokalem Borg-Integrationstest ausführen, Fehler-/Erfolgsfälle und Protokollfilter ergänzen. App 0.6.1 sowie Implementierungsbericht zur manuellen Abnahme bereitstellen.
