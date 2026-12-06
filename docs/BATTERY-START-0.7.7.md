# Akkugrenze für Backup-Starts

Engine 0.7.7 ergänzt im Merlin-Profil `schedule.minimum_battery_percent: 50`. Diese Startbedingung gilt für automatische und manuell gestartete echte Backups (`run` und `--once`). Verbindungs- und Snapshot-Tests bleiben getrennte Prüfungen.

Bei offenem Deckel darf ein Backup am Netzteil unabhängig vom Akkustand beginnen. Auf Akku sind mindestens 50 Prozent erforderlich, genau 50 Prozent sind zulässig. Unter 50 Prozent oder bei nicht sicher erkannter Stromquelle/Akkuladung wird der Lauf vor Netzwerkzugriffen und Tagesmarkern zurückgestellt. Die Meldung nennt den Akkustand und den erforderlichen Mindestwert. Bei geschlossenem Deckel ist weiterhin sicher erkannter Netzstrom erforderlich, unabhängig vom Akkustand.

Die Grenze wird beim Start geprüft. Ein laufendes Backup wird bei späterem Unterschreiten nicht abgebrochen. Die Engine hält `caffeinate -i -s` bis zum Prozessende aktiv: Die Idle-Schlafsperre gilt im Akkubetrieb, die Systemschlafsperre laut Apple nur am Netzteil. Nach Anschließen und sicherer Erkennung des Netzteils sollte deshalb auch während eines bereits laufenden Backups das Schließen des Deckels möglich sein. Der vollständige geschlossene Netzteilbetrieb wurde mit Engine 0.7.6 geprüft; der Übergang von Akku zu Netzteil mitten im Lauf ist noch nicht praktisch geprüft. Das Netzteil muss nach dem Schließen angeschlossen bleiben.

Die Umsetzung verwendet dieselbe Prüfung im Zeitplan-Dispatcher und in der Engine. Die GUI wurde auf Wunsch ebenfalls auf Version 0.7.7 (Build 77) angehoben und neu gebaut. Dadurch müssen ihre macOS-Datenschutzfreigaben erneuert werden. Ohne den optionalen Profilwert bleibt das bisherige Verhalten der anderen Profile erhalten.

Validierung: 307 Tests bestanden, zwei optionale Tests ausgelassen. Abgedeckt sind 49/50/51 Prozent, Netzbetrieb trotz niedrigem Akku, unbekannte/ungültige/fehlgeschlagene Messungen, geschlossener Deckel auf Akku und Rückstellung manueller/automatischer Starts ohne Netzwerkzugriff oder Änderung des Tagesmarkers. Die echte nur lesende Prüfung auf Merlin erkannte offenen Deckel und 100 Prozent im Akkubetrieb korrekt. Nach Ergänzung des Anzeigetexts bestanden zusätzlich die 73 Zeitplan-/Verwaltungstests.

Apple-Referenzen:
- https://github.com/apple-oss-distributions/PowerManagement/blob/main/caffeinate/caffeinate.8
- https://github.com/apple-oss-distributions/PowerManagement/blob/main/caffeinate/caffeinate.c

Installation und manuelle Abnahme der neuen Version werden getrennt protokolliert. Die Freigabe der vorherigen Engine wird nicht übernommen.

## Installierte Prüfung

Engine `0.7.7-057a74d8df07` ist installiert. Snapshot-Test `e0e1d39d10a04c5aad325fe08f2684b5` endete am 06.12.2026 mit Code 0, ohne Warnungen und mit 28 Quellen. Beide SHA256-Stichproben aus `Merlin-2026-12-06_11-50-38` sind verifiziert. Alle fünf Container laufen wieder; beide Datenbankcontainer sind healthy. Keine verbleibenden Snapshot-Mounts oder Backup-/Startlocks.

Lokaler Prüfbericht: `releases/battery-start-0.7.7.json`. Die versionsgebundene manuelle Abnahme steht noch aus; die Automatik ist bis dahin pausiert.

Der gemeinsame GUI-/Engine-Stand 0.7.7 enthält eine neu signierte GUI (Build 77), deren 100 Modell-/App-Integrationsprüfungen erfolgreich sind. Die App wurde am bisherigen kanonischen Pfad neu geöffnet. Vor weiteren operativen App-Prüfungen erneuert der Benutzer ihre Datenschutzfreigaben.
