# Merlin – Ergebnisbewertung

## Zweck und Architektur

Eigenständiger Entwicklungszweig auf Basis der Merlin-Referenz 0.7.7, mit Kandidat 0.7.9. Maßgeblich für den jüngeren Stand ist `docs/ERGEBNISBEWERTUNG-0.7.9.md`; die Versionsangaben im README sind teilweise älter. Blackpearl besitzt eigene jüngere Änderungen und darf nicht durch diese Kopie ersetzt werden.

`app/` enthält SwiftUI und Statusmodelle, `engine/python/macborg/result.py` die fachliche Ergebnisauswertung, `shell_adapter.py` die Shell-/Statusanbindung, `engine/merlin/` den vorhandenen Backupkern und Mailclient, `installer/` Paketbau und geschützte Aktivierung. Lokale Hostprofile liegen unter `config/Merlin/`; erzeugte Artefakte und Prüflogs unter `releases/`.

## Ergebnisvertrag

- Schema 1 bleibt kompatibel: `result_status` ist additiv mit `OK`, `OK_NACHSICHERUNG`, `WARNUNG`, `FEHLER`. `exit_code` bleibt Prozessstatus; `borg_exit_code` bezeichnet separat den belegten Borg-Code.
- `OK_NACHSICHERUNG` setzt vollständige, übereinstimmende Diagnose-/Kandidaten-/SHA256-Nachweise und ein abgeschlossenes Fallback-Archiv voraus. Unbekannte oder nicht kompensierte Fehler bleiben Warnung/Fehler. Der reale Fall in `tests/fixtures/` mit zusätzlichem scandir-Timeout muss `WARNUNG` bleiben.
- Retry-/Tagesmarker werten weiterhin den numerischen Status aus. Fachliche Erfolgsauswertung und numerische Monitoring-Auswertung nicht gleichsetzen.
- Gespeicherte GUI-Snapshot-Ergebnisse unter `app/Logs/SnapshotTests/` sind Anzeigebelege, keine privilegierte Backupfreigabe. Release-ID und Profilhash müssen passen.

## Prüfungen und Release

Aus diesem Repository-Root:

```bash
python3 -m unittest discover -s tests -v
./app/test-preview.sh
./app/build-preview.sh
python3 installer/build-release.py --profile config/Merlin/host.json --strict
```

Gezielte Regressionen: `tests/test_result.py`, Ergebnis-/Mailprüfungen in `tests/test_spec06.py` und `app/Tests/ModelTests.swift`. App-Tests benötigen Xcode/Swift 6 und `/opt/homebrew/bin/python3`; optionale lokale Borg-Integration benötigt `MACBORG_TEST_LOCAL_BORG` und verwendet ein Wegwerf-Repository.

Paketauswahl liest den Hauptordner `releases/`; ein Kandidat in einem Unterordner aktualisiert dessen Deskriptor nicht automatisch. Paket-/App-Version, Profilbindung und SHA256 gemeinsam prüfen. Paketbau installiert nichts; Installations-/Rollbackablauf in `installer/README.md`, aktuelle Kandidaten und offene reale Abnahmen im Ergebnisbericht nachlesen.

Gateway-, Host-, Benutzer-, Profilhash- und versionsgebundene Abnahmeprüfungen erhalten. Snapshot-Tests sind reale Systemeingriffe, keine Simulation. Ein GUI-Update kann erneuten Festplattenvollzugriff benötigen. Snapshot-/Backupkern, Repository, Retention und Zeitpläne nicht im Rahmen reiner Ergebnisauswertung verändern.
