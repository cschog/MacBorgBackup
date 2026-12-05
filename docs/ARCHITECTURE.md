# Architektur – Merlin Phase 1

Stand 05.12.2026. Maßgeblich sind die [Architekturkorrektur und ihre einzeln begründeten Abweichungen](MERLIN-PHASE1.md). Die früheren Spec-Architekturen sind historische Entwicklungsstände.

## Schnittstelle und Kern

Die bestehende SwiftUI startet weiterhin den festen geschützten `engine/python/macborg-agent.py` mit `--check`, `--dry-run`, `--once` oder `run`. Der installierte Einstieg dispatcht wie bisher in die unveränderliche Version. Die vorhandenen Installations-, Profil-, Benutzer- und Abnahmeprüfungen bleiben wirksam.

`agent.main` ruft nun `shell_adapter.execute` auf. Dieser hält die vorhandene Engine-Sperre, startet `engine/merlin/agent.sh`, überträgt Shell-Ausgaben in das Haupt-/Fallbackprotokoll und schreibt denselben atomaren JSON-Status. Die SwiftUI benötigt dafür keine Neuentwicklung.

Die Backup-Technik liegt im abgeleiteten Merlin-Shell-Ablauf:

| Datei | Grundlage / Aufgabe |
|---|---|
| `agent.sh` | Originaler Merlin-Benutzer-Agent: Schlüsselbund, SSH-Master, Repositoryprüfung, Tagesversuch, ein Retry, Outbox |
| `core.sh` | Aktiver Rootzweig des originalen `merlin-backup.sh`: Snapshotlauf, Nachsicherung, Bericht |
| `snapshot.sh` | Originaler Zwei-Volume-Ablauf mit tmutil, diskutil, Read-only-Mounts, Borg als Benutzer und Cleanup |
| `docker.sh` | Originale Stoppreihenfolge, Desktop-Stopp, Wiederanlauf und Datenbank-Health-Prüfung; profilseitig optional |
| `config-backup.sh` | Originales atomares tar-Verfahren, ergänzt um die neue Installation |
| `fallback.py` | Originale Documents-Nachsicherung mit Größenlimits und SHA256-Streamingprüfung |
| `mail-client.py` | Originaler SMTP-/Outbox-Ablauf, mit getrennten Haupt-/Fallbackangaben |

Das native `CoreGateway.swift` behält den festen Binärpfad `bin/macborg-snapshot`, um die vorhandene Installationsschnittstelle weiterzuverwenden. Es akzeptiert nur `backup`, `dry-run`, `probe`, einen 32-stelligen Token, eine PID und den 64-stelligen Profilhash. Es übergibt eine neue minimale Umgebung an den festen installierten Root-Kern. Der Root-Kern prüft Benutzer, Host, Profilhash und für echte Backups die vorhandene versionsgebundene Freigabe.

## Profil und Installation

`host.json`, `includes.txt` und `excludes.txt` bleiben die bearbeiteten Profilquellen. Beim Paketbau erzeugt `installer/merlin_profile.py` die gequotete `core-profile.sh` und die zu den originalen Snapshotpfaden passenden Include-/Exclude-Dateien. Diese sind Teil der Prüfsummen und nach Installation rootgeschützt. Die 28 Merlin-Quellen und die bisherigen Ausschlüsse bleiben bestehen.

Borg behält seine Originalparameter und den Standard-Dateicache. Repositorypfad, Benutzer-Schlüsselbund und ursprünglicher SSH-Master-Socket bleiben bestehen. Die neue APFS-/Docker-/Backup-Orchestrierung in Python wird vom operativen Einstieg nicht mehr verwendet. Es wird keine neue APFS-Technik entwickelt.

Die neue Automatik verwendet den originalen launchd-Takt statt des früher entwickelten Ereignis-Watchers. Der Shell-Agent entscheidet über Tagesversuch und einmaligen Retry. Die Automatikansicht liest diese Marker. Der Zeitplan bleibt bis zur gesonderten Freigabe deaktiviert.

Pakete legen ausschließlich einen inaktiven Versionsbaum ab und enthalten keine automatisch ausgeführten Installationsskripte. Aktivierung, Testbackup und Automatik benötigen die ausdrücklich bestätigten Schritte. Während dieser Entwicklung wird nichts produktiv installiert. Blackpearl-Paketbau ist bis zur Merlin-Abnahme gesperrt.
