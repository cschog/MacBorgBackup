# Umsetzung Spec 06.1

Stand: 05.12.2026. App 0.6.1 / Engine 1.0.0-spec06.

## Ursache und Paketprüfung

Der SwiftUI-Button rief bereits `refreshCommissioning()` und den tatsächlichen Python-Prüfer auf. Im manuellen Einrichtungsblock fehlten jedoch eine Fortschrittsanzeige und eine ausdrückliche Abschlussmeldung. Bei erfolgreichem Prüfen erschienen nur der Paketname und eine leere Fehlerliste. stderr wurde vom allgemeinen Prozesshelfer verworfen.

Der Block zeigt nun einen laufenden Indikator, Abschlusszustand, Paket, Versionen aus dem Paketreview, Profil, tatsächlich berechneten SHA256, Paket-Profilbindung, Operational Ready, lokal formatierte Prüfzeit sowie konkrete Fehler. Rechner-/Benutzerabweichungen stehen in den Fehlern und verhindern den manuellen Start. Prozessstartfehler und fehlende Prozessausgabe enthalten Diagnose und Exitcode. Alte Reviews ohne Engine-Versionsfeld werden ausdrücklich als unbekannt angezeigt.

Jeder Prüfversuch wird als eigenes JSON unter `app/Logs/package-<UUID>.json` mit UTC-Zeit und tatsächlichem Ergebnis atomar und mit privaten Dateirechten gespeichert. Ein Schreibfehler wird angezeigt und verhindert die Startfreigabe. Die Prüfung kontrolliert Paket-SHA256, Review, Deskriptor, Profildateien und Terminalstarter. Sie startet weder Installer noch Backup oder Dienstverwaltung.

## Protokollansicht

Produktive Dateien sind die Standardquelle. Die Ansicht liest `app/Logs`, das konfigurierte aktive Protokollverzeichnis und Zustandsverzeichnis. Simulation liegt getrennt unter `app/PreviewData/<Host>` und muss ausdrücklich gewählt oder gestartet werden. Simulationsmarker werden aus regulären Einträgen ausgeschlossen; fremde Rechnerprofile und symbolische Links werden nicht eingelesen.

Die sieben Kategorien sind auswählbar. JSON-Berichte und abschließende JSON-Zeilen tatsächlicher Engine-Protokolle bestimmen die Kategorie, beispielsweise `--check`, `--dry-run`, `--once` und `run`. Nicht eindeutig zuordenbare vorhandene Dateien bleiben System-/Engine-Meldungen; eine erfolgreiche Prüfung wird daraus nicht abgeleitet. Protokollansicht und Metadaten lesen höchstens die letzten 128 KiB pro Datei, zusätzlich wird der Dateianfang auf Simulationsmarker geprüft. Ein kurzer Ausschnitt ist bei sehr langen Protokollen daher keine vollständige Archivansicht.

Dateiübersicht mit lokaler Änderungszeit, Kategorie-/Tagesfilter, Aktualisieren, Kopieren und Finder-Zugriff sind vorhanden. Filteränderungen verwerfen die Auswahl. Fehlende Dateien ergeben einen ehrlichen Leerzustand. Die periodische Statusabfrage überschreibt die bewusst gewählte Protokolldatei nicht mehr.

## Benutzerführung

Gemeinsame Zustandszeile für laufende Aktionen und deren Ergebnisse; spezifische Hinweise in Profilbearbeitung, Paketprüfung, Einrichtung, Automatik und Protokollansicht. Fehlendes Python, fehlende Paket-/Einrichtungsfreigaben und fehlendes Profil für die Hinweissuche sind erklärt. Simulationsergebnisse sind als Simulation gekennzeichnet.

## Tests

- 243 Python-Tests erfolgreich, ohne übersprungene Tests; einschließlich echtem Borg in einem ausschließlich temporären lokalen Repository (`MACBORG_TEST_LOCAL_BORG=/opt/homebrew/bin/borg`).
- 88 native Swift-Modell-/App-Integrationstests erfolgreich. Neue Prüfungen: reale Standardquelle, ehrlicher Leerzustand, persistierter Paketfehler, sichtbarer Fehlerzustand, Prüfdatum und Kategorie-/Datumsfilter.
- Neue Python-Regressionen: erfolgreicher Bericht mit tatsächlicher SHA256 und Metadaten, persistierter Manipulationsfehler, keine erfundene Engine-Version, sichtbarer Protokollierungsfehler.
- SwiftUI-App unter Swift 6 erfolgreich gebaut und lokal ad-hoc signiert. Der Bau erfolgt in einem temporären Verzeichnis, damit Finder-/Dateianbieterattribute die Signierung nicht verhindern.
- Beide Pakete mit `pkgutil --expand-full` rein lokal entpackt: sämtliche internen SHA256-Prüfsummen korrekt, keine Installationsskripte.
- Python- und Shellsyntax geprüft; alle 17 Referenzdateien SHA256-identisch.
- Reale Offline-Paketprüfung Merlin erfolgreich: Profilbindung, Rechner/Benutzer und Operational Ready bestätigt. Keine Installation oder produktive Engine-Ausführung.

## Auslieferung und manuelle Abnahme

`releases/MacBorgBackup Preview.app` enthält App 0.6.1. Merlin: `MacBorgBackup-Merlin-0.6.1-dc529b7d99a7.pkg` (Strict, Operational Ready). Blackpearl: `MacBorgBackup-Blackpearl-0.6.1-0f2fc56c6f8b.pkg` (Entwurf mit offenen Parametern). Vorherige Pakete bleiben erhalten.

Zur Abnahme die App neu starten, Einrichtung → Paket prüfen ausführen, Fortschritt und sämtliche Ergebnisfelder kontrollieren. Danach Protokolle → Produktive Protokolle → Paketprüfung wählen, aktualisieren, Datum filtern, kopieren und im Finder zeigen. Fehlerfall ausschließlich mit einer separat angelegten Testkopie prüfen; eine Paketänderung muss als SHA256-Fehler erscheinen. Simulation ausdrücklich separat wählen und anschließend zur produktiven Ansicht zurückwechseln.

Offen bleibt die persönliche visuelle App-Abnahme einschließlich Finder-/Zwischenablagebedienung. Der automatische Bildexport lieferte in dieser Sitzung keine Bilddatei; eine visuelle Abnahme wird deshalb nicht behauptet. Pakete sind weiterhin unsigniert, die App ist lokal ad-hoc signiert. Hardware-, Snapshot-, Restore- und Produktivabnahme sowie jede Automatikfreigabe bleiben bewusst separat. Keine produktiven Dienste, Backups oder Legolas wurden verändert.
