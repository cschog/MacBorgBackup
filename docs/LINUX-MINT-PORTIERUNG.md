# Linux Mint – Portierung von MacBorgBackup

Stand 21.12.2026 · Ausgangspunkt `b1531df` (Merlin 0.7.9), Branch `feature/linux-mint-support`.

## Ziel und Grenzen

Ein Repository mit gemeinsamem fachlichem Backup-Kern und separater Systemanbindung für macOS und Linux. Die bewährten macOS-Skripte, SwiftUI, Paket-/Freigabeverfahren und bestehenden Backup-Repositories bleiben unverändert. Neuere Blackpearl-Änderungen sind noch nicht integriert; dieser Branch ist daher kein gemeinsamer Abnahmestand.

Keine produktive Installation, automatische Dienstaktivierung, Repositoryanlage, Retentionänderung oder Übernahme von Zugangsdaten ohne ausdrückliche Freigabe. Nicht den GitHub-Schlüssel für den Backupserver verwenden. Keine lokalen Profile, Secrets oder weiteren realen Backup-Logs einchecken.

## Bestandsaufnahme Frodo

| Gegenstand | Beobachtung |
|---|---|
| Betriebssystem | Linux Mint 22.3 (Zena), Ubuntu noble-Basis |
| Python | 3.12.3 |
| Dateisystem `/` | ext4 auf `/dev/nvme0n1p2`; kein APFS/Btrfs-Dateisystem festgestellt |
| Borg | Nicht installiert; lokaler APT-Katalog bietet 1.2.8-1; Zielversion und Serverkompatibilität vor Installation klären |
| systemd | 255.4; `systemctl` und `systemd-inhibit` vorhanden |
| GUI-Basis | Python/PyGObject und GTK 3.24 importierbar |
| SSH | OpenSSH-Client vorhanden; GitHub-Zugang funktioniert laut Benutzer, kein Backupserver-Zugang getestet |
| Regression | `python3 -m unittest discover -s tests -p test_result.py -v`: 6/6 bestanden |

Die Entwicklungsumgebung läuft sandboxbedingt mit teilweise schreibgeschützten Mounts. Die beobachteten Mount-Optionen sind darum kein Nachweis eines Problems des produktiven Systems. Keine externe SSH-Verbindung getestet und keine Borg-Kommandos ausgeführt.

## Tatsächlich verwendete Architektur

`macborg.agent` → `macborg.shell_adapter.execute` → `engine/merlin/agent.sh` → geschützter nativer Gateway → `engine/merlin/core.sh` / `snapshot.sh`. `shell_adapter.execute` und `core.sh` sperren andere Hostnamen ausdrücklich. Die ältere Python-Orchestrierung (u.a. `backup.py`) ist nicht der operative Merlin-Kern; sie darf nicht versehentlich als gleichwertig abgenommener Ersatz behandelt werden.

| Teil | Entscheidung für Linux |
|---|---|
| `macborg/result.py` | Bestehende Ergebnisregeln beibehalten, Linux-Diagnosen explizit testen. Unbekannte Warnungen und unvollständige Nachsicherung nie zu OK hochstufen. |
| `macborg/status.py` | Atomaren JSON-Status und Prozesssperre wiederverwenden. |
| `macborg/system.py` | Vorhandene sichere Unterprozess- und begrenzte Streaming-Verifikation verwenden; `caffeinate` isolieren, keine Shell-Evaluation. |
| `macborg/restore.py:verify` | SHA256-Restore-Nachweis wiederverwenden; Aufruf/Gateway und Verbindung sind plattformspezifisch. |
| `macborg/shell_adapter.py` | Phasen-/Statusvertrag behalten; bestehende Merlin-Pipeline nicht umbiegen. |
| `engine/merlin/snapshot.sh` | Borg-Erstellungsparameter (lz4, Checkpoint 600, one-file-system, Ausschlüsse, Statistik, `borg info`) als Referenz. APFS-Teil nicht portierbar. |
| SSH / Keychain | Linux-SSH und separates passwortgeschütztes bzw. für unbeaufsichtigte Läufe geeignetes Secret-Verfahren festlegen; keine Secrets in Profil oder Logs. Hostschlüsselbindung und Repo-ID prüfen. |
| Mail | Vorhandenes Berichtsformat und Outbox wiederverwenden, Transport entkoppeln; `UseKeychain` und Pfade `/Users/...` sind nicht Linux-kompatibel. |
| Zeitsteuerung | systemd-User-Timer und bestehende Tages-/Retry-Entscheidungen; keine automatische Aktivierung. |
| GUI | GTK 3 als lokal verfügbare Basis; eigener Linux-Frontend-Adapter, gleiches Bedienkonzept (Übersicht, Einrichtung, Assistent, Automatik, Konfiguration, Protokolle). SwiftUI unverändert. |
| Installation | Erst nach Testabnahme DEB-Paket; für Benutzerdateien standardmäßig ohne Root-Backup-Prozess. |

## Offene Nutzerentscheidungen

- Wiederherstellungsziel (Benutzerwunsch): Frodo nach einem Ausfall mit möglichst wenig manueller Konfigurationsarbeit wieder in Betrieb nehmen. Nur Home-Dateien zu sichern reicht hierfür nicht aus.
- Vorgeschlagene Umsetzung (noch nicht freigegeben): regelmäßige verschlüsselte Borg-Dateisicherung des Home-Verzeichnisses plus ausgewählte Systemkonfiguration, Paket-/Flatpak-Inventar, dokumentierte Mounts/Dienste und Wiederherstellungsanleitung. Geschützte Systemdaten benötigen eine separat geprüfte, eng begrenzte Sicherungsmethode. Ergänzend ein periodisches vollständiges Offline-Abbild der System-SSD (inkl. EFI/Partitionen) mit externem Rettungsmedium; das Abbild ist kein Teil der Borg-Engine. Abbild/Rettungsmedium und einen Dateirestore getrennt prüfen. Umfang, Lagerort und Verfahren des Abbilds noch mit Benutzer bestätigen.
- Ziel: separates Frodo-Repository auf Legolas oder anderes Ziel? Repository-ID, Server-Guard, Datenträger und eigene Zugangsdaten erst bei Inbetriebnahme verifizieren.
- Konsistenz: ext4-Live-Sicherung ausdrücklich zulassen oder zuvor Snapshot-Infrastruktur planen? Bei Live-Sicherung dürfen keine Snapshot-Nachweise simuliert werden; laufend geänderte Dateien, Datenbanken und Berechtigungsfehler müssen wahrheitsgemäß behandelt werden.
- Zeiten, Retention, Ausschlüsse, Mailtransport und eventuelle Docker-Behandlung erst nach Quellen-/Zielentscheidung festlegen.

## Umsetzungs- und Abnahmereihenfolge

1. Linux-Profil separat entwerfen, lokal/ignoriert halten, nur synthetisches Beispiel versionieren. Bestehende strikte macOS-Profile nicht aufweichen. Offline-Validierung ohne Netzwerk oder sudo.
2. Kleinen Linux-Adapter auf Basis der bestehenden Borg-Referenz implementieren; Benutzerkontext, feste Quellen, kontrollierte Umgebung, Lock, Status, Logs und die konservative Exit-Code-Behandlung. Kein produktives Repo, keine Retention. Mock-Tests für Parameter, Warnung, Fehler, fehlende Quelle und Parallelität.
3. Borg-Zielversion prüfen, dann nach Freigabe installieren. Lokales Wegwerf-Repository mit kleinen synthetischen Testdateien: Dry-Run, tatsächliches Archiv, `borg info` und lesender SHA256-Restore. Kein Kontakt zu Legolas in diesem Schritt. Falls Live-Backup gewählt, Status und UI eindeutig als Live-Sicherung ausweisen.
4. Erst danach Linux-GUI mit denselben sechs Arbeitsbereichen und der gemeinsamen Status-/Ergebnislogik. Funktionen erst aktivieren, wenn sie technisch verfügbar sind; Einrichtung darf keine Abnahme vortäuschen.
5. Eigenes Frodo-Repository und überprüften Mailtransport anschließen. Echter Testlauf inklusive Restore und Bericht; Benutzer entscheidet über produktive Freigabe.
6. systemd-Timer/Retry, DEB-Paket und Installations-/Rollback-Anleitung. Timer bis zur Freigabe deaktiviert. Regressionsprüfung der macOS-Referenz auf Merlin; Blackpearl-Integration getrennt erhalten.

Offener Altbefund: Der SPEC03-Rollback-Test `test_failed_activation_rolls_back_first_install` wartete auf ein Bash-Kind ohne Timeout auf Merlin. Keine Ursache nachgewiesen; keine Installeränderung zur Behebung in diesem Portierungsbranch. Die 6 Ergebnis-, 31 SPEC06- und 116 Swift-Prüfungen waren auf Merlin erfolgreich; auf Frodo wurden bisher nur die 6 Ergebnistests wiederholt.

## Linux-Vorschau: erster Entwicklungsstand

Benutzer hat das Zwei-Ebenen-Sicherungskonzept und Legolas als Ziel grundsätzlich begrüßt; Rettungsstick/Offline-Image wird später vorbereitet. Vorerst keine produktive Freigabe und kein Zugriff auf Legolas.

`engine/python/macborg/linux_live.py` und `macborg-linux-test.py` implementieren einen begrenzten lokalen Integrationstest: frisches Wegwerf-Repository, synthetische Daten, Dry-Run, Archivbestätigung und SHA256-Restore mit dem bestehenden `restore.verify`. Wiederverwendet werden Status/Lock, Unterprozessgrenze und Ergebnisauswertung; an sämtlichen bestehenden Modulen wurde nichts geändert. 8 Mock-Tests und 6 bisherige Ergebnis-/Mailtests erfolgreich. Lokaler Borg fehlt noch; keine echte Archiv-/Restore-Abnahme behauptet.

`app/linux/main.py` ist eine erste GTK-Vorschau mit Übersicht, Einrichtung und Protokollen. Sie startet nur den beschriebenen lokalen Test und zeigt echte Prüfergebnisse. Der Start der GTK-Oberfläche ist im normalen Desktop erforderlich, da der Sandboxprozess keine GTK-Anzeige öffnen kann. Details: `app/linux/README.md`.

## Validierung auf Frodo

21.12.2026: Benutzer hat Borg 1.2.8 installiert und den GTK-Test erfolgreich ausgeführt. Lokale Statusdatei bestätigt Exit 0, Dry-Run, Archive-Erstellung und SHA256-Restore von 5248 Bytes. Wiederholung durch CLI mit isoliertem temporären Zustand ebenfalls vollständig erfolgreich. Damit ist der **lokale synthetische Test** bestanden; weder produktive Sicherung noch Snapshot oder Serverzugriff sind abgenommen.

Ergänzt: Linux-Systeminventar als separate lokale Funktion (`linux_inventory.py`) mit privatem JSON, 3 Mock-Prüfungen. Auch die GTK-Übersicht bietet die Erfassung an. In der Sandbox konnten APT, dpkg, Flatpak und Datenträger gelesen werden; systemd-Buszugriff ist dort nicht erlaubt. Ein unvollständiges Inventar wird entsprechend gekennzeichnet. Die produktive Erfassung muss im normalen Desktop erfolgen. `/etc`-Dateien, Datenbanken und weitere Dateisicherungen sind noch nicht implementiert.

## Legolas – produktives Ziel vorbereitet (noch kein Backup)

Benutzer meldet erfolgreiche Initialisierung des separaten Repositorys `borg-frodo@<Legolas>:/srv/backup10/borg-frodo` mit `repokey-blake2` durch lokalen Borg 1.2.8 gegen Legolas Borg 1.4.0. Der tatsächliche Repository-Schlüssel und die Passphrase gehören nicht in Git oder die App-Profil-JSON. Die Repository-ID wird vor echter Verwendung unabhängig geprüft, SSH-Hostkey und Datenträger-Guard bleiben verbindlich. Der Guard soll die lokal bestätigte Datenträger-UUID prüfen und den Schlüssel auf genau dieses Repository beschränken (Append-only; administrative Retention separat). Die erfolgreiche Initialisierung ersetzt keine Prüfung des Guards oder des Restore-Verfahrens; erst Schlüssel-Export sicher lagern, Repo-ID und Verschlüsselung abfragen, dann produktive Profilintegration und Dry-Run.

## Legolas-Verbindung im Linux-Frontend

Benutzer bestätigt den erfolgreichen Zugriff auf das neue Repository, lokal bestätigte Repository-ID, `repokey-blake2`. Dedizierter SSH-Hostkey in lokalem known_hosts gegen auf Legolas ermittelten Fingerabdruck unabhängig verglichen. Lokales Hostprofil und separate Hostkey-Datei unter `config/Frodo/` (neu Git-ignoriert, Modus 0600) eingerichtet; keine Passphrase gespeichert. Der neue Adapter `linux_remote.py` ermöglicht ausschließlich Verbindungskontrolle bzw. Home-Dry-Run. Strikte SSH-Hostkey-Bindung, eigene Repo-ID, Verschlüsselungsprüfung, keine Übergabe der Passphrase in Befehlsargumenten oder als Klartext-Umgebungsvariable (Borg liest einen kurzlebigen FD). Kein produktiver create-Modus, keine Retention. 7 neue Remote-Regressionen, insgesamt 18 Linux-Tests und 6 bisherige Ergebnis-/Mailtests erfolgreich. Echte Verbindung und Dry-Run aus der App stehen noch aus; keine Archive angelegt. Schlüssel-Export und sichere externe Aufbewahrung müssen separat bestätigt werden.

## Manuelle Legolas-Prüfung und lokale Passphrase für späteren unbeaufsichtigten Betrieb

Status auf Frodo nach Benutzertest gelesen: Repository-ID bestätigt, Home-Dry-Run beendet mit Exit 0, kein Archiv erstellt. Auf Benutzerwunsch optionale separate Klartext-Passwortdatei unter `~/.config/macborgbackup-linux/secrets/borg-passphrase` (0600, private 0700-Verzeichnisse) implementiert. Die Eingabe erfolgt ausschließlich lokal über die GTK-App; gespeichert erst nach bestätigter Verbindung bei aktiver Nutzeroption. Kein tatsächliches Passwort durch den Entwicklungsagenten gelesen oder angelegt. Separater Secret-Ordner ist ein erzwungener Ausschluss in der Borg-Kommandoerstellung. Fünf neue Tests für Berechtigungen, Austausch/Löschen und Link-/Zeilenumbruch-Schutz; 23 Linux-Tests + 6 Ergebnistests erfolgreich. Eine Klartextdatei ist kein Tresor; Schutz nur über lokale Dateirechte. Produktive Backups und Automatik weiterhin nicht aktiviert.

## Erster manueller Home-Backup-Lauf vorbereitet

Passphrase-Datei durch Benutzer hinterlegt; Existenz und Dateimodus 0600 bestätigt, Inhalt weder gelesen noch ausgegeben. Ein `dry-run-proof.json` bindet die erfolgreiche Vorprüfung an Profil-Hash, Repository-ID und ein Zeitfenster von 24 Stunden. Manuelles verschlüsseltes Home-Backup ist über gesonderten Bestätigungsdialog möglich, nicht über einen automatisch aktivierten Produktionsschalter. Jeder Lauf prüft das Repository erneut, sammelt das aktuelle Systeminventar und eine synthetische Restore-Markierung in einem privaten, mitgesicherten Home-Unterordner, bestätigt das Archiv mit `borg info` und verifiziert die Markierung lesend per SHA256. Warnung bleibt Warnung; fehlende Restore-Verifikation ist Fehler. Keine Archive gelöscht, kein System außerhalb Home gesichert und keine Automatik aktiviert. 4 zusätzliche Remote-Tests erfolgreich (insgesamt 27 Linux + 6 Ergebnistests). Mit echtem lokalem Borg 1.2.8 zusätzlich bestätigt: Pflichtausschluss des Secret-Ordners greift, Wiederherstellungs-Markierung liegt im Archiv und lässt sich exakt wieder lesen. Erster echter Remote-Backup-Lauf steht noch aus und wird ausschließlich vom Benutzer gestartet.

## Fortschrittsfenster für den manuellen Lauf

Separates nicht-modales GTK-Fenster öffnet sich beim bestätigten Backup-Start und kann beliebig ausgeblendet und von Übersicht oder Legolas erneut geöffnet werden. Es besitzt keine Steuerung des Borg-Prozesses. Das Hauptfenster muss während der Sicherung geöffnet bleiben (Minimieren möglich); eine echte Hintergrund-Engine nach App-Beendigung ist noch nicht implementiert. Die Anzeige liest Status und begrenzten Log-Tail des aktuellen Laufs, zeigt die Original-, komprimierten und deduplizierten Daten, Dateizähler, Laufzeit, Archiv und Sicherungsphase sowie den abschließenden SHA256-Stichprobenstatus. Keine Prozent- oder Restzeitschätzung ohne Gesamtumfang. Neuer Lauf setzt die Anzeige zurück. Fünf neue Präsentations-Regressionen; 32 Linux- und 6 bisherige Ergebnistests erfolgreich. Reale Borg-Fortschrittszeilen eines vom Benutzer gestarteten Frodo-Laufs konnten lesend ausgewertet werden. GTK-Fensterverhalten muss auf dem Desktop nach Ende des laufenden Backups getestet werden; keine Änderung am Sicherungskern, kein zusätzlicher Backup-Start.

## Erste reale Abnahme und Ergebnisauswertung (22.12.2026)

Frodo: erstes verschlüsseltes Home-Archiv auf Legolas am 21.12.2026 erstellt (517.815 Dateien, 658,51 GB Original, 518,33 GB dedupliziert, 6 h 16 min). Archiv und SHA256-Markierungsstichprobe bestätigt; Inventar vollständig; Borg-Exit 1 bleibt WARNUNG. Zwei OneDrive-SQLite-Dateien änderten sich während der Live-Sicherung (items.sqlite3 und items.sqlite3-wal). Kein Ausschluss, keine OneDrive-Dienständerung, kein Nachsicherungsnachweis. Separates Rescuezilla-Systemabbild vom 22.12.2026 auf mobiler SSD (548 GiB); beide Partitionen mit Partclone und pipefail erfolgreich überprüft. Kopie auf Legolas vorgesehen, Abschluss noch nicht bestätigt; vollständiger Wiederherstellungstest ausstehend.

Linux-Dateidiagnostik liest bei Warn-/Fehlerstatus das gesamte bestehende private Log zeilenweise und erfasst begrenzte Beispiele für geänderte Dateien und errno-Fehler, einschließlich vor dem Log-Tail auftretender Meldungen. Im Fortschritts-/Ergebnisfenster werden die Beispiele und Gesamtzahl angezeigt; ältere abgeschlossene Läufe werden lesend aus ihrem Protokoll nachgeladen, ohne den gespeicherten Befund zu ändern. Keine Erfolgshochstufung; unbekannte Diagnosen bleiben im Protokoll. 35 Linux- und 6 bisherige Ergebnistests erfolgreich, reale OneDrive-Warnungen erkannt. GUI-Abnahme noch im normalen Frodo-Desktop erforderlich.

## OneDrive – konsistente lokale Datenbankkopie

Die beiden realen Borg-Warnungen betreffen die SQLite-Synchronisationsdatenbank und WAL, nicht nachgewiesene Fehler der eigentlichen synchronisierten Dateien. Vor dem manuellen Backup erzeugt der Linux-Adapter mit der SQLite-Online-Backup-API aus der lesend geöffneten Datenbank eine separate Kopie unter `~/.config/macborgbackup-linux/inventory/onedrive-items.sqlite3` (0700/0600), einschließlich bestätigter WAL-Transaktionen. Die Kopie wird als eigenständige Datenbank abgeschlossen, mit `PRAGMA integrity_check` geprüft und ihr SHA256 ermittelt. Erst danach werden die vier veränderlichen Live-Datenbankdateien (DB, WAL, SHM, Rollback-Journal) durch die geprüfte Kopie im Archiv ersetzt. Andere Dateien und Konfigurationen bleiben im bisherigen Sicherungsumfang. Keine OneDrive-Dienstunterbrechung, kein Resync und keine Änderung der produktiven Datenbank. Bei fehlgeschlagener Vorbereitung wird vor Borg create abgebrochen; bei Archivprüfung/Mismatch kein OK. Der archivierte SQLite-Datenbestand wird mit begrenztem binären Hash-Stream geprüft, nicht auf das Dateisystem extrahiert. Der bereits vorhandene Marker-Restore bleibt bestehen. Für bestehende Dry-Run-Nachweise erzwingt die neue Quellpolicy eine erneute Vorprüfung.

Wiederherstellung: Die kopierte DB liegt im Wiederherstellungsinventar, nicht am ursprünglichen OneDrive-Pfad. Vor der Wiederinbetriebnahme von OneDrive müssen die wiederhergestellten Dateien und die zum Archiv gehörende Datenbankkopie überprüft werden. Die konsistente DB-Kopie ist vom Zeitpunkt der gesamten Live-Dateisicherung verschieden; keine anwendungsübergreifende Snapshot-Konsistenz behauptet. Keine automatische Rückschreibung oder Synchronisation. 42 Linux- und 6 bisherige Ergebnistests erfolgreich, inklusive WAL mit offenem Writer, Prüfsummen-Stream und Abbruch bei defekter DB. Echte Frodo-Abnahme steht aus.

### Reale OneDrive-Abnahme: Sperre und kontrollierte Kurzpause

Der erste Frodo-Test mit dem Online-Backup einer laufenden Datenbank erreichte das Zeitlimit und brach vor Borg create ab. Benutzer bestätigte am 22.12.2026 den aktiven systemd-Benutzerdienst `onedrive.service` (kein Systemdienst). Deshalb: bei aktiver Unit vor der Kopie einmaligen systemd-User-Notfalltimer (5 Minuten) einrichten und auf Aktivität prüfen, dann Dienst kontrolliert stoppen; die Kopie wird weiterhin mit der SQLite-Backup-API und Integritätsprüfung erstellt. Im finally-Block Dienst starten, Zustand aktiv/running prüfen und erst dann den Notfalltimer stoppen. Bei Startfehler bleibt Timer aktiv und es wird kein Archiv erstellt. Vorher inaktive Dienste werden nicht gestartet, der Dienst wird nicht dauerhaft deaktiviert oder geändert. Timer schützt bei Prozessabbruch solange der Benutzermanager läuft; kein universeller Schutz bei ausgeschaltetem Rechner. Kein sudo, kein Resync. 45 Linux- und 6 bisherige Ergebnistests erfolgreich, reale Dienststeuerung und erneuter Archiv-/SHA256-Test stehen aus.

Reale Frodo-Abnahme erfolgreich am 22.12.2026: Archiv `Frodo-2026-12-22_17-37-27-482bb36c`, beide Exit-Codes 0, 518.618 Dateien, 660,18 GB Originaldaten, 1,75 GB deduplizierte Daten, 4 min 51 s Gesamtlauf. Inventar vollständig, SHA256-Markierungsstichprobe bestätigt; OneDrive-SQLite-Kopie 157.581.312 Bytes, SQLite-Integrität und SHA256-Archivvergleich bestätigt, Benutzerdienst nach der Kopie als aktiv bestätigt. Keine Warnungen. Automatik/Veröffentlichung noch nicht freigegeben.

## Automatik Frodo (06:00 Europe/Berlin)

Nutzer wünscht 06:00 (Merlin/Blackpearl 05:00) und Nachholen beim Einschalten. Neuer separater Linux-Scheduler: zuletzt fälliger 06:00-Termin, erfolgreiche manuelle/automatische Sicherung seit diesem Termin zählt, verpasste Termine werden beim nächsten Benutzer-Login bzw. Timerlauf nachgeholt. Netzbetrieb muss explizit über Linux AC-Power-Supply bestätigt sein; Check vor Beginn und erneut vor Borg create. Kein automatischer Start bei unbekannter Stromversorgung. Keine laufenden Sicherungen beim Wechsel auf Akku abbrechen. Wiederholungsversuch frühestens nach 30 Minuten; systemd-User-Timer prüft viertelstündlich sowie nach 2 Minuten seit Start des Benutzermanagers, Persistent=true, WakeSystem=false. Ausgeschaltete Rechner werden nicht geweckt; ohne Linger läuft der Benutzermanager erst nach Anmeldung. Keine Änderung an Linger, AC- oder Schlafkonfiguration. Ausführung unabhängig von der GTK-App; gemeinsame Engine-Sperre verhindert Parallelität.

Explizite Freigabe an getesteten Profilhash und Repository-ID gebunden; aktuelle Dry-Run-Vorprüfung und danach erfolgreich belegtes Home-Backup erforderlich. Künftige Statusdateien enthalten Profilhash und Repo-ID. Bei älterem bestätigtem Status gilt der exakt freigegebene Archivname/Zeitstempel. Automatik liest nur die lokale geschützte Passphrase und nutzt den bestehenden Borg-/OneDrive-/Restore-Kern, erneute tägliche manuelle Dry-Run-Freigabe nicht erforderlich. Timer-Dateien können bereitgestellt werden, werden nicht ohne Nutzerentscheidung gestartet. GTK-Ansicht Automatik mit Fälligkeitsstatus und Anzeige der externen Backup-Läufe. E-Mail und DEB noch offen.

## E-Mail-Berichte Frodo (Vorbereitung)

Separates Linux-Berichtsmodul verwendet ausschließlich echte Backup-Statusdaten (Zeit, Archiv, Dateien, Größen, Ergebnis, Inventar/Restore/OneDrive-Nachweis, Anzahl bekannter Dateidiagnosen und lokaler Protokollpfad). Geplanter Transport: vorhandener `borg-mail`-Relay auf Legolas mit eigener dedizierter SSH-Identität im bereits obligatorisch ausgeschlossenen privaten Secret-Verzeichnis, gepinnter Hostkey aus Frodo-Profil, keine SMTP-Zugangsdaten auf Frodo und kein Remote-Shell-Befehl. Relay-Vertrag und Zulassung für Frodo noch auf Legolas zu prüfen. Vorschau ohne Netzwerk (`python3 engine/python/macborg-linux-mail.py --preview`). Versand gesperrt bis erfolgreicher expliziter Test und Freigabe. Nachrichten werden bei Ausfall lokal gepuffert (private Outbox, Belege je Run-ID, gemeinsame Outbox-Sperre); Automatik versucht nachträgliche Übertragung. Transportzustand separat vom Backup-Ergebnis. 57 Linux- und 6 bisherige Ergebnistests erfolgreich, reale Mail noch nicht versandt. Bestehende macOS-Mailclients unverändert.

## Linux-Release 0.8.0

Testmail auf Frodo wurde erfolgreich empfangen (22.12.2026). Berichtsversand ist separat explizit freizugeben. DEB-Bau und Übernahme der bestehenden Benutzerkonfiguration siehe app/linux/README.md. Installierte App und Timer verwenden /usr/lib/macborgbackup statt des Entwicklungsordners; macOS-Version bleibt 0.7.9. Migration verändert keine Repository-ID, kein Passwort und keine Freigabedatei. Keine Installation oder Aktivierung durch Paketbau. Reale Paketinstallation und GUI-Abnahme erfolgen separat auf Frodo.

### Anwenderabnahme am 23.12.2026

Der Anwender bestätigt die erfolgreiche Installation, den Start über das Linux-Mint-Anwendungsmenü, das automatische Backup um 06:00 Uhr und den Eingang der regulären Erfolgsmail. Die bisherige Freigabe und der Mailtransport wurden damit im Betrieb bestätigt. 61 Linux- und 6 gemeinsame Ergebnistests bestanden. Die Nachholfunktion nach ausgeschaltetem Rechner bleibt praktisch zu prüfen; kein vollständiger Bare-Metal-Restore wurde durchgeführt. Linux 0.8.0 wird separat auf feature/linux-mint-support versioniert; bestehende macOS-Zweige bleiben unverändert.
