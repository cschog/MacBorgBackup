# Installer – Merlin Phase 1

Der Installer baut den aus den Merlin-Originalskripten abgeleiteten Kern für die bestehende UI. Maßgeblich: [Architekturkorrektur, Abweichungen und Abnahme](../docs/MERLIN-PHASE1.md).

## Paketbau

```bash
python3 installer/build-release.py --profile config/Merlin/host.json --strict
```

`--strict` verlangt ein vollständig geprüftes Betriebsprofil. Das anonymisierte `config/examples/merlin-shell/` kann ohne `--strict` ein nicht aktivierbares Prüfpaket erzeugen. Blackpearl-Paketbau ist in Phase 1 gesperrt.

Ausgabe ist ein unsigniertes, inaktives `MacBorgBackup-Merlin-0.7.0-<Hash>.pkg` mit Prüfbericht, Profilbindung und manuellem Startbefehl. Die Payload enthält ausschließlich `/Library/Application Support/MacBorgBackup/versions/<Release-ID>/...`. Es gibt keine automatisch ausgeführten Installationsskripte, keine Agentregistrierung und keine Änderung der alten Installation beim Paketbau.

Der Builder übernimmt Engine und Installer, erzeugt aus dem bestehenden JSON-Profil die geschützten Shell-Konstanten und übersetzt die vorhandenen Ausschlüsse auf die originalen Merlin-Mountpfade. Er kompiliert das feste CoreGateway und die bisherige Aktivierungssperre. Der Scheduler erhält eine inaktive plist mit dem originalen Kalender-/900-Sekunden-Takt; ein Ereignis-Watcher wird nicht mehr gebaut.

## Installation und Abnahme

Während der Entwicklung keine produktive Installation ausführen. Erst nach ausdrücklicher Freigabe kann die vorhandene Oberfläche **Einrichtung → Manuelle Inbetriebnahme** den bestehenden bestätigungspflichtigen Ablauf öffnen. Er installiert nur das ausgewählte, gehashte Paket, aktiviert die geschützte Version und prüft zunächst die Verbindung. Alte Dienste werden erst unmittelbar vor dem bestätigten Snapshot-Test pausiert.

Der aktive Root-Kern verwendet das vorhandene native Gateway unter `bin/macborg-snapshot` mit `backup`, `dry-run` oder `probe`. Dieser Pfadname bleibt aus Kompatibilitätsgründen erhalten. Die sudo-Regel gewährt ausschließlich diesen festen Gateway; sie wird erst bei ausdrücklicher Aktivierung installiert.

Die bestehenden Freigaben `hardware_reviewed`, `restore_reviewed`, `legacy_reviewed`, `backup_authorized` sind technische Voraussetzungen für einen echten Testlauf. Sie ersetzen **keine endgültige Phase-1-Abnahme**. Nach dem neuen Backup müssen Wiederherstellung aus genau diesem Archiv, Mailzustellung, UI-Protokolle, Docker/Cleanup und ein später ausdrücklich freigegebener automatischer Lauf nachgewiesen werden. Erst danach Commit und Merlin-Release-Tag.

## Wiederaufnahme der alten Merlin-Automatik

```bash
bash installer/resume-original-merlin.sh --check
```

Dieser Standardmodus liest nur. Nach ausdrücklicher Freigabe darf derselbe Befehl mit `--resume` den alten regulären Benutzer-Agenten prüfen, aktivieren und laden. Test-Agent und alter Systemdaemon werden nicht eingeschaltet. SSH, Schlüsselbund, Originalskripte und Repository bleiben unverändert. Eine geladene neue Automatik, neue Backupfreigabe oder vorhandene Sperr-/Snapshotzustände verhindern die Wiederaufnahme. Die vorhandene sudo-Berechtigung wird vor dem Einschalten geprüft.

Es wurde im Rahmen dieser Architekturkorrektur nichts installiert, aktiviert oder eingeschaltet. Der auf dem Rechner schon vorhandene ältere Entwicklungsstand und die deaktivierte alte Automatik sind im Phase-1-Bericht dokumentiert.

## Installation ab 0.7.2

Der manuelle Starter installiert und aktiviert nur das geprüfte Paket. Die bisherigen Textabfragen entfallen; sudo kann das Administratorpasswort anfordern. Er pausiert keine Dienste und startet weder Tests noch Backups. Verbindungstest, Snapshot-Test und manueller Backup-Start stehen getrennt in der GUI bereit. Die versionsgebundene manuelle Backup-Abnahme bleibt erforderlich und wird nicht automatisch erteilt.

## Separate Backup-Abnahme in der GUI

Nach einem erfolgreichen Snapshot-Test der aktiven Engine kann unter Einrichtung „Manuelles Backup freigeben …“ gewählt werden. Der GUI-Dialog verlangt eine ausdrückliche persönliche Bestätigung von Hardware/Snapshot, Wiederherstellungsvergleich und bisheriger Automatik. Die GUI-Hilfsfunktion prüft Version, Konfigurationshash, Snapshot-Ergebnis ohne Warnungen und ruhende bisherige Dienste vor dem geschützten authorize-backup-Aufruf. Die Administratorbestätigung erfolgt im nativen macOS-Passwortdialog. Er startet kein Backup und ändert keinen Zeitplan. Die Einrichtungsansicht aktualisiert sich nach der Freigabe automatisch. Ein reines GUI-Update setzt die Engine-Abnahme nicht zurück.
