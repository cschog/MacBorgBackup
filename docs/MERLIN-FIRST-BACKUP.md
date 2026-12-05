# Manuelles Merlin-Backup

Aktuelle Bedienung: [README](../README.md). Der [Zwischenstand vom 05.12.2026](MERLIN-CHECKPOINT-2026-12-05.md) dokumentiert die realen Prüfungen.

1. GUI aus `releases/MacBorgBackup Preview.app` öffnen und unter Einrichtung das Paket prüfen beziehungsweise installieren.
2. Einrichtung prüfen, Verbindungstest und Snapshot-Test einzeln starten. Installation startet diese Tests nicht automatisch.
3. Protokolle, Quellabdeckung, Docker, Cleanup und Wiederherstellungsvergleich persönlich prüfen; bei Warnungen oder fehlenden Daten nicht freigeben.
4. „Manuelles Backup freigeben …“ wählen und die persönliche Abnahme bestätigen. macOS fragt bei Bedarf nach dem Administratorpasswort. Es wird dabei kein Backup gestartet und keine Automatik aktiviert.
5. „Backup starten“ wählen. Das Fortschrittsfenster zeigt den tatsächlichen Status; Schließen lässt das Backup weiterlaufen.
6. Das neue Archiv ausdrücklich für einen Restore-Test auswählen. SHA256-Stichproben ersetzen keine vollständige Wiederherstellungsprüfung.
7. Automatik später separat freigeben und einen regulären vollständigen Lauf nachweisen. Erst anschließend die endgültige Phase-1-Abnahme mit Release-Tag festhalten.

Der erste Entwicklungscommit vor der Automatik-Abnahme erfolgt ausdrücklich auf Benutzerwunsch. Die neue Automatik bleibt aus. Die Wiederaufnahme alter Dienste über `installer/resume-original-merlin.sh` ist eine separate ausdrücklich freizugebende Aktion.
