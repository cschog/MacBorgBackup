# Konfiguration

`config/schema.json` ist ein JSON-Schema für Version 1. Der mitgelieferte Validator prüft dessen verwendete Schlüsselwortmenge ohne zusätzliche Bibliotheken. Alle Objekte sind geschlossen: unbekannte Schlüssel, fehlende Felder, doppelte JSON-Schlüssel, falsche Typen und unzulässige Pfade führen zum Abbruch. Zusätzlich werden Volumezuordnung und Übereinstimmung mit `includes.txt` semantisch geprüft. Das Schema ist bei Änderungen gemeinsam mit dem Validator weiterzuentwickeln; es ist kein allgemeiner JSON-Schema-Interpreter.

## Dateien und Profile

- `config/Merlin/` und `config/Blackpearl/`: lokale, weiterhin Git-ignorierte Entwürfe mit den belegten Referenzwerten.
- `config/examples/multi-volume/`: anonymisierte Konfiguration für mehrere Volumes.
- `config/examples/home-only/`: anonymisierte Konfiguration eines vollständigen Benutzerverzeichnisses einschließlich Cloud-Daten.
- Jedes Profil besteht aus `host.json`, `includes.txt` und `excludes.txt`.

Offline validieren, ohne Netzwerk, Schlüsselbund oder APFS anzusprechen:

```bash
python3 engine/python/macborg-config.py --config config/Merlin/host.json
python3 engine/python/macborg-config.py --config config/Blackpearl/host.json
```

Strukturell gültige Entwürfe dürfen offene Werte mit `null` enthalten. Jeder operative Aufruf bricht vor dem Backup ab, wenn `repository.id`, `ssh.key_path` oder der Guard-Nachweis fehlen. Die Validatorausgabe unterscheidet ausdrücklich Strukturprüfung von Betriebsbereitschaft.

## Felder

| Bereich | Bedeutung |
|---|---|
| `schema_version`, `host`, `user`, `home` | Version, zulässiger Archivnamenspräfix, Benutzeridentität und Home |
| `repository.url`, `.id`, `.guard_verified` | Vorhandenes SSH-Repository, geprüfte 64-stellige Hex-ID und expliziter Guard-Nachweis |
| `ssh.alias`, `.key_path` | Bestehendes SSH-Ziel und vorhandener Schlüsselpfad; keine Schlüsseldatei im Projekt |
| `keychain_service` | Dienstname des Benutzer-Schlüsselbunds; Account ist `user` |
| `volumes` | Beliebig viele APFS-Volumes, siehe unten |
| `docker.mode`, `.dependency_order` | Automatische Erkennung; Abhängigkeiten zuerst starten und zuletzt stoppen |
| `programs` | Absolute Benutzerprogramm-Pfade für Borg, Docker und zukünftigen msmtp-Aufruf |
| `backup` | lz4, Checkpoint 600, Dateicache deaktiviert, expliziter Legacy-Exit-Code-Modus |
| `schedule`, `retry` | Seit Spec 04 wirksam; lokale Profile bleiben deaktiviert |
| `mail`, `fallback` | Seit Spec 02 aktivierbar; lokale Profile bleiben deaktiviert |
| `state_dir`, `log_dir` | Benutzereigene Verzeichnisse mit Modus 0700 |

Das neue optionale Objekt `config_backup.enabled` aktiviert seit Spec 02 die Sicherung der eigenen Konfiguration vor dem Snapshot. Bisherige Profile ohne dieses Objekt bleiben gültig; dann ist diese Sicherung aus. Ältere strikte Validatoren lehnen neue Schlüssel bewusst ab.

`mail.enabled=true` verlangt vollständige, gültige Absender-/Empfängeradressen und einen msmtp-Account. `fallback.enabled=true` verlangt mindestens eine erlaubte Live-Wurzel. Die Profilentwürfe aktivieren diese beiden Funktionen nicht automatisch.

Die Zustandsverzeichnisse müssen kurz genug sein, um das macOS-Limit für Unix-ControlSockets einzuhalten. Vorgeschlagen ist `~/Library/MacBorgBackup`; Protokolle liegen unter `~/Library/Logs/MacBorgBackup`.

## Volumes und Quellen

Ein Volume besitzt `id`, absoluten `mountpoint`, `identity`, `uuid`, `required`, `snapshot_required`, relative `sources` und relativen `archive_path`. Für die interne Data-Partition gilt die stabile Systemzuordnung `/System/Volumes/Data`, APFS und `Internal=true`; eine Gerätekennung wird niemals gespeichert. Für weitere Volumes gilt `identity=uuid` mit zwingender UUID. Verzeichnisexistenz allein genügt nicht: diskutil muss genau den konfigurierten Mountpoint als tatsächlich eingehängt bestätigen.

Interne Quellen lauten beispielsweise `Users/example/Documents` mit leerem `archive_path`; `includes.txt` enthält dazu `/Users/example/Documents`, da macOS die Data-Pfade über Firmlinks bereitstellt. Ein zusätzliches Volume verwendet etwa `archive_path=Volumes/ExampleData` und `sources=["."]` mit Include `/Volumes/ExampleData`.

Fehlende Pflichtvolumes führen zu Status `deferred=true`, Exit 2 und keinem Archiv. Fehlende optionale Volumes/Snapshots erzeugen einen dokumentierten Warnstatus 1. Eine falsche UUID führt konservativ auch bei einem optionalen Volume zum Abbruch. Live-Sicherung anstelle eines Pflicht-Snapshots ist ausgeschlossen.

Ausschlüsse sind ausschließlich explizite `pp:`-/`sh:`-Muster in stabilen Archivpfaden. Die Engine ergänzt die temporären Quellpräfixe. Kommentare beginnen in Spalte 1 mit `#`; Leerzeilen werden ignoriert. Keine Shell-Expansion und keine Umgebungsvariablen in JSON oder Regeldateien.

## Vor Inbetriebnahme zu klären

1. Beide Repository-IDs unabhängig aus der bekannten Infrastruktur abgleichen und eintragen.
2. Blackpearls bestehenden Schlüsselpfad aus dessen tatsächlicher SSH-Konfiguration ermitteln; keinen neuen Schlüssel erzeugen.
3. Guard-Nachweis einschließlich korrekter Backupplatten-UUID prüfen, danach `guard_verified=true` setzen.
4. Auf den Zielrechnern vorhandene Programmversionen und Pfade sowie Leserechte/TCC prüfen.
5. Geschützte Installation und exakt begrenzte Helper-Autorisierung in einer späteren Phase umsetzen.

Keiner dieser Punkte wurde durch erfundene Werte ersetzt. Mailadressen und lokale Parameter bleiben in den Git-ignorierten Profilen. Passwörter oder private Schlüssel gehören weder in JSON noch in Git.

## Betriebsvoraussetzungen seit Spec 03

Projektprofile bleiben lokal validierbar. Operative `--check`-/`--dry-run`-/`--once`-/`run`-Aufrufe benötigen die feste, geprüfte Rootinstallation. `macborg-readiness.py --config <Profil>` liefert eine rein lokale JSON-Prüfung ohne sudo/SSH. Sie prüft zusätzlich Schlüssel-Metadaten (regulär, 0400/0600, lesbar), vorhandene Benutzerprogramme und die zur Release-ID beziehungsweise zum Konfigurationshash gehörende Freigabe. Schlüsseldateiinhalte werden nicht gelesen oder kopiert.

Eine Änderung der Konfiguration erfordert einen neuen geprüften Releasebau und Aktivierung. Manuelle Änderungen aktiver Dateien brechen den Hashnachweis. Ein einfacher boolescher Schalter in einem benutzerveränderbaren Projektprofil kann keine operative Backupfreigabe erteilen.

## Zeitsteuerung seit Spec 04

`schedule.enabled` erlaubt nun eine bewusste Aktivierung im geschützten Profil. Die ausgelieferten lokalen Profile setzen weiterhin false. Bei Aktivierung ist `schedule.timezone` als gültiger IANA-Name zwingend; für die vorhandenen Profile Europe/Berlin. `hour=8`, `minute=0` und `check_interval_seconds=900` bilden den täglichen Beginn und regulären Prüfabstand ab.

`retry.max_daily_attempts=2` begrenzt tatsächliche automatische Vorbereitungs-/Sicherungsversuche, nicht zurückgestellte Netzwerk-/Volumeprüfungen. `retry.interval_seconds=900` gilt ab Ende eines schweren Fehlers. Warnungen werden am selben Tag nicht automatisch wiederholt; erfolgreicher manueller Abschluss erfüllt ebenfalls die Tagesanforderung.

Das optionale `schedule.require_open_lid=true` schützt bekannte Notebooks auch bei fehlenden Sensordaten; Blackpearl und das Notebookbeispiel verwenden es. Bei false wird Notebook/Deckel automatisch ermittelt; ein Desktop benötigt keinen Sensor. Keine neuen Pauschalausschlüsse oder Energieänderungen.

Der Rootschalter verlangt weiterhin ein neues geprüftes Paket und erneute Abnahme. Eine zusätzliche separate Pause unter `state_dir/automation-control.json` darf der konfigurierte Benutzer setzen. Sie aktiviert keine geschützte Automatik und setzt keine Tagesgrenze zurück.

## Spec 05: Projektassistent

Die native Seite **Assistent** bearbeitet ausschließlich das lokale Projektprofil. Alternativ: `python3 engine/python/macborg-onboarding.py --project "$PWD" --config "$PWD/config/Merlin/host.json" --action read` (oder `discover`, rein lesend). `save` erwartet einen begrenzten JSON-Auftrag über stdin mit der zuvor gelesenen Revision; die App übernimmt dies.

Optionaler Block `verification`: Repository-Bestätigung mit Quellenverweis sowie Guard-Bestätigung mit eigenem Quellenverweis und Server-Datenträger-UUID. Unvollständige Angaben können ohne Bestätigung gespeichert werden. Geheimnisse gehören weder in Referenzfelder noch in die JSON-Datei. Geprüfte Änderungen erfordern einen neuen Paketbau; die aktive Installation wird im Assistenten nicht verändert.

Beispiel für einen noch unbestätigten Nachweisblock (optional, keine automatische Freigabe):

```json
"verification": {
  "repository_confirmed": false,
  "repository_reference": "",
  "guard_confirmed": false,
  "guard_reference": "",
  "server_volume_uuid": ""
}
```

Für bestätigte Einträge müssen Quellenverweise, die bestehende Repository-ID und die tatsächlich unabhängig geprüfte Server-Datenträger-UUID vorhanden sein. `repository.guard_verified` muss zu den Bestätigungen passen. Bestehende Profile ohne diesen optionalen Block bleiben kompatibel.


## Spec 06: Legacy- und Restorevorgaben

Optionaler Block `legacy` enthält `services` (je `domain`: `gui` oder `system`, `label`) und absolute `lock_paths`. Mutierende Engine-Aufrufe verlangen, dass alle aufgeführten Dienste entladen und dauerhaft deaktiviert sind und keine der alten Sperren existiert. Die Engine selbst verändert diese Dienste nicht. Nur der ausdrücklich bestätigte Inbetriebnahmeablauf pausiert sie.

Optionaler Block `commissioning` enthält `restore_member` (kanonischer relativer Archivpfad) und `restore_reference` (absolute unveränderte reguläre lokale Vergleichsdatei). Der interaktive Ablauf erlaubt andere Vergleichswerte. Ein fehlender oder abweichender Vergleich verhindert die geführte Freigabe. Referenzdateien werden nicht in Pakete kopiert.
