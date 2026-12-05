# Vollständige Referenzanalyse

Alle 17 Dateien (2.360 Zeilen) in `reference/Merlin/` und `reference/Blackpearl/` wurden vor der Implementierung gelesen. `reference-sha256.json` dokumentiert ihre SHA256-Werte. Die Referenzen wurden nicht geändert. Die Git-Ausschlussregeln für Referenzen und lokale Profile bleiben bestehen.

## Gemeinsamkeiten

Beide Varianten verwenden Bash mit strenger Fehlerbehandlung, Benutzer-Schlüsselbund, Benutzer-SSH-Master, bestehende verschlüsselte Borg-Repositorys, `tmutil localsnapshot`, schreibgeschützte `mount_apfs`-Mounts, lz4 und 600 Sekunden Checkpoint-Intervall. Eine erfolgreiche Archivabfrage ersetzt keine Dateiintegritätsprüfung. Borg-Warnungen bleiben Warnungen. Mailclients besitzen eine lokale Outbox mit atomarer Ersetzung und begrenztem Versandbatch.

## Dateiweise Befunde und Entscheidungen

| Referenz | Befund | Übernahme / Änderung |
|---|---|---|
| Merlin `merlin-agent.sh` | Start ab 05:00, Tagesversuch, ein Retry; Passphrase wird an Root-Pipeline gegeben, obwohl der aktuelle Root-Zweig sie nicht verwendet; fester Socket | Schlüsselbund/SSH/Repository-Vorprüfung übernommen. Keine Passphrase an Root. Zeitsteuerung später; individuelle Sockets |
| Blackpearl `blackpearl-agent.sh` | Deckelprüfung, Tageserfolg/-versuche, eigene Logdateien, Nachsicherung als Benutzer | Benutzergrenze und getrennte Log-Schnittstellen übernommen; Scheduling/Live-Hooks später |
| Merlin `merlin-backup.sh` | Früher aktiver Snapshot-Zweig vor älterem Live-Code; doppelte, teilweise unerreichbare Verfahren und abweichende Passphrasenbehandlung | Ein gemeinsamer Snapshot-Ablauf; kein Live-Ersatz. Keine alten Live-Codepfade übernommen |
| Blackpearl `blackpearl-backup.sh` | Dünner Root-Wrapper mit caffeinate und Snapshotaufruf | Orchestrierung zum Benutzer verlagert; Root nur APFS |
| Merlin `merlin-backup-snapshot.sh` | Zwei Volumes; fester `/private/tmp/merlin-borg`-Baum; 28 Quellen fest erwartet; Snapshotprüfung über Textsuche | Beliebig viele Volumes und Quelllisten; sichere eindeutige Sitzungen und strukturierte Prüfung |
| Blackpearl `blackpearl-backup-snapshot.sh` | mktemp, relative Quellen, Sperre bleibt nach fehlgeschlagenem Unmount erhalten | Schutzprinzip übernommen. Root-Journal bleibt bei Cleanupfehler bestehen |
| Merlin `merlin-docker.sh` | Desktop-/Backend-Erkennung, Containerliste, Stop Clients vor Datenbank; Wiederstart mit Health-Abfrage | Generische Abhängigkeitsliste in Konfiguration. Dauerhaftes Journal vor erstem Stop. Vorbereitungsfehler brechen ab |
| Merlin Snapshot-Skript mit Docker | Fehlgeschlagener Stopp ist nur Warnung und Backup läuft weiter | Bewusst verschärft: ohne erfolgreichen Stopp kein Snapshotbackup |
| Merlin `merlin-config-backup.sh` | tar in temporäre Datei, Listenprüfung, atomare Ersetzung; verlangt auch historische Sicherungskopien und App | Benutzerwerkzeug mit expliziter Engine-/Config-Dateiliste; keine historischen Dateien zwingend erforderlich; automatische Integration später |
| Merlin `merlin-borg-fallback.py` | Nur Documents/read/Errno60; Größenlimits; eindeutiger Hauptarchivname; Verifikation per extract --stdout; flock | Unverändert erhalten für Spec 02. Grenzen und Streaming-Verifikation als bevorzugte Basis dokumentiert |
| Blackpearl `blackpearl-borg-fallback.py` | Documents/Desktop/Mobile Documents/CloudStorage; read/open Errno60/11; strikte Symlinkprüfung; files-cache disabled; komplette Extraktion in temporären Ordner | Breitere Cloud-Erkennung und Symlinkprüfung für Spec 02; komplette Extraktion künftig durch gezieltes Streaming ersetzen |
| Beide `borg-mail-client.py` | Sehr ähnliche deutsche Berichte, lokale Outbox, SHA256-Schlüssel; Blackpearl erkennt zusätzlich Timeout und verwendet durchgehend lokalen msmtp-Versand | Unverändert erhalten. Spec 02 vereinheitlicht Transport/Outbox und kombinierten Bericht |
| Merlin `de.chris.merlin-borg.plist` | RunAtLoad, täglich 05:00 und 900-Sekunden-Intervall | Nur analysiert. Kein LaunchAgent angelegt, installiert oder geändert |
| Beide Include-/Exclude-Dateien | Siehe Umfang unten | Vollständig übernommen; technische Prefixumsetzung dokumentiert |

## Fehler und Risiken der Referenzen

Feste Benutzernamen, Rechnernamen, Programme, Pfade, Socketnamen und Lock-Verzeichnisse verhindern Wiederverwendung. mkdir-Sperren/Sockets können nach Abstürzen übrigbleiben. Merlin entfernt die Sperre auch nach fehlgeschlagenem Aushängen; dadurch könnte ein weiterer Lauf auf unbereinigten Zustand treffen. Blackpearl ist hier konservativer. Shell-Auswertung lokalisierter diskutil-Ausgaben und ungenaue Snapshot-Textsuche werden durch Plists ersetzt.

Beide Snapshotvarianten führen Homebrew-/Benutzerprogramme unter Root-Orchestrierung aus. Die gemeinsame Engine verschiebt diese vollständig zum Benutzer. Die Referenzen setzen `BORG_RELOCATED_REPO_ACCESS_IS_OK=yes` breit; die neue Engine aktiviert keine automatische Freigabe und verlangt eine unabhängig geprüfte Repository-ID.

Merlins Fallback kann bei keinen passenden Kandidaten erfolgreich enden, obwohl andere Fehler fortbestehen. Blackpearls Fallback berücksichtigt nicht alle sonstigen Warnungsarten in seiner Kandidatenbilanz. Eine erfolgreiche Nachsicherung darf in Spec 02 deshalb niemals pauschal den Hauptstatus auf 0 setzen. Merlins Fallback-Archivname stammt aus englischer Borg-Statistik; Blackpearl verwendet eine eigene Archivname-Zeile. Die neue Engine stellt den Archivnamen strukturiert bereit.

Die Mail-Outbox besitzt keine eigene flock-Serialisierung; gleichzeitiges Flush/Versenden wäre vor Integration abzusichern. Zusammenfassungen von Haupt- und Fallback-Statistik können ohne klare Grenzen irreführend sein. Die Referenzen enthalten zudem unbenutzte SSH-Mailtransportzweige, obwohl lokal msmtp versendet wird.

## Sicherungsumfang

Merlin behält sämtliche 28 Includes bei: gezielte Benutzerordner inklusive `.ssh`, Schlüsselbund, Mail, ausgewähltem Application Support, Containers/Group Containers und dem gesamten zusätzlichen Volume. Die vorhandenen OneDrive-, Build-, Docker-Migrationsrollback- und technischen Excludes bleiben erhalten. Nur die festen `private/tmp/merlin-borg/Data/`- beziehungsweise `private/tmp/merlin-borg/`-Präfixe werden aus der Konfiguration entfernt und zur Laufzeit passend ergänzt. Archivpfade bleiben ohne Snapshot-Mountpräfix.

Blackpearl behält das gesamte Benutzerverzeichnis und alle bestehenden Regeln bei. Documents, Desktop, Downloads, Pictures, Movies, Music, persönliche Verzeichnisse, Mail, Keychains, Application Support, Containers, Group Containers sowie OneDrive/Dropbox/iCloud bleiben enthalten. Papierkörbe, Caches, Logs, Spotlight, technische Apple-Einstellungen und FileProvider-Tombstones werden wie zuvor ausgeschlossen. Es wurden keine zusätzlichen pauschalen Datenausschlüsse eingeführt.

## Offene Angaben

Repository-IDs fehlen in beiden Referenzen. Blackpearls privater SSH-Schlüsselpfad wird nur indirekt durch den SSH-Alias aufgelöst und ist in den gelieferten Dateien nicht enthalten. Merlin verwendet direkt `chris@192.168.100.20`; ein separater SSH-Alias ist nicht belegt. Der lokale Merlin-Entwurf übernimmt genau dieses Ziel und erfindet keinen Alias.

Der serverseitige Guard-Code und der Nachweis, dass er Mount, Datenträger-UUID `590e524b-8df1-4898-b254-fa0315a455db` sowie Repository-ID tatsächlich prüft, sind nicht enthalten. `guard_verified` bleibt daher false. Kein Netzwerkzugriff auf Legolas wurde zur Ermittlung dieser Werte durchgeführt.
