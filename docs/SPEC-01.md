# MacBorgBackup – Spec 01
## Gemeinsame Backup-Engine für macOS

**Zielversion:** 1.0<br>
**Entwicklungsphase:** 01 – Backup-Engine<br>
**Entwicklungsplattform:** macOS ARM64, Xcode 27.2, Swift 6.4.2<br>
**Backup-Technologie:** BorgBackup 1.4.x, APFS, SSH

## 1. Zielsetzung

MacBorgBackup soll eine einheitliche, zuverlässige und wartbare Backup-Lösung für mehrere macOS-Rechner werden.

Die bisher getrennten Backup-Implementierungen von Merlin und Blackpearl sollen durch eine gemeinsame Backup-Engine ersetzt werden.

Alle Rechner verwenden identische Programme und Skripte. Rechnerspezifische Unterschiede werden ausschließlich durch Konfigurationsdateien abgebildet.

Die spätere native macOS-Menüleisten-App verwendet dieselbe Engine.

## 2. Bestehende Referenzimplementierungen

Im Projekt befinden sich zwei bereits praktisch erprobte Implementierungen:

- `reference/Merlin/`
- `reference/Blackpearl/`

Diese müssen vor Beginn der Implementierung vollständig analysiert werden.

### Merlin

Die Merlin-Implementierung enthält insbesondere:

- APFS-Snapshot-Sicherung.
- Unterstützung mehrerer APFS-Volumes.
- Docker-Erkennung und Docker-Behandlung.
- SSH-Masterverbindung.
- Borg-Repository-Prüfung.
- Cloud-Nachsicherung.
- Lokalen SMTP-Versand.
- Konfigurationsbackup.
- Automatische Backup-Steuerung.

### Blackpearl

Die Blackpearl-Implementierung enthält insbesondere:

- APFS-Snapshot-Sicherung.
- Sicherung eines vollständigen Benutzerverzeichnisses.
- Erweiterte Ausschlussregeln für macOS.
- Unterstützung von OneDrive, Dropbox und iCloud.
- Automatische Erkennung bestimmter Cloud-Lesefehler.
- Live-Nachsicherung mit SHA256-Verifizierung.
- Lokalen SMTP-Versand.
- Getrennte Protokolle für Hauptbackup und Nachsicherung.
- Benutzer-Agent mit SSH-Masterverbindung.

Die Referenzimplementierungen dürfen nicht verändert werden.

Bei unterschiedlichen Implementierungen ist jeweils die zuverlässigere und sicherere Variante zu übernehmen. Abweichungen sind zu dokumentieren.

## 3. Projektstruktur

Die vorhandene Projektstruktur ist zu verwenden und bei Bedarf sinnvoll zu erweitern.

```text
MacBorgBackup/
├── engine/
│   ├── scripts/
│   └── python/
├── app/
├── config/
│   ├── Merlin/
│   └── Blackpearl/
├── installer/
├── tests/
├── docs/
├── reference/
│   ├── Merlin/
│   └── Blackpearl/
└── releases/
```

Die später installierte Engine soll sich unter folgendem Pfad befinden:

```text
/Library/Application Support/MacBorgBackup/
```

Die Implementierung in dieser Entwicklungsphase erfolgt ausschließlich innerhalb des Projektverzeichnisses.

## 4. Grundlegende Architektur

Die Backup-Engine ist modular aufzubauen.

Vorgesehene Komponenten:

```text
macborg-agent.sh
macborg-backup.sh
macborg-snapshot.sh
macborg-docker.sh
macborg-ssh.sh
macborg-volumes.sh
macborg-config.py
macborg-status.py
macborg-fallback.py
macborg-config-backup.sh
borg-mail-client.py
```

Die genaue interne Aufteilung darf angepasst werden, wenn dies die Wartbarkeit verbessert.

Anforderungen:

- Keine duplizierten rechnerabhängigen Implementierungen.
- Keine fest codierten Benutzernamen oder Rechnernamen innerhalb der gemeinsamen Engine.
- Klare Schnittstellen zwischen den Komponenten.
- Trennung privilegierter und unprivilegierter Operationen.
- Keine Abhängigkeit von der späteren grafischen Benutzeroberfläche.

## 5. Zentrale Konfiguration

Die Engine verwendet eine versionierte JSON-Konfiguration.

Vorgesehene Dateien:

```text
config/
├── host.json
├── includes.txt
└── excludes.txt
```

Die JSON-Konfiguration enthält mindestens:

- Schema-Version.
- Rechnername.
- Benutzername.
- Benutzerverzeichnis.
- Borg-Repository.
- SSH-Alias.
- SSH-Schlüsselpfad.
- Schlüsselbund-Service für die Borg-Passphrase.
- Liste der zu sichernden Volumes.
- Docker-Konfiguration.
- Backup-Parameter.
- Zeitsteuerungsparameter.
- Wiederholungsparameter.
- Mail-Konfiguration.
- Cloud-Nachsicherungsparameter.
- Status- und Protokollverzeichnisse.

Die Konfiguration muss vor jedem Backup validiert werden.

Unbekannte oder ungültige sicherheitsrelevante Parameter dürfen nicht stillschweigend ignoriert werden.

Es dürfen keine Passwörter oder privaten Schlüssel in der JSON-Konfiguration gespeichert werden.

Die von privilegierten Skripten verwendete Konfiguration muss später root gehören und vor Änderungen durch Standardbenutzer geschützt sein.

Ein allgemeines Konfigurationsschema und anonymisierte Beispielkonfigurationen sind in Git aufzunehmen.

## 6. Rechnerprofile

### Merlin

- Rechnername: Merlin.
- Benutzer: chris.
- Internes APFS-Datenvolume.
- Zusätzliches APFS-Volume: Merlin_Daten.
- Mountpoint: `/Volumes/Merlin_Daten`.
- Volume-UUID: `6C0E8074-C8FE-4169-B5C6-E8DD70331334`.
- Zusätzliches Volume ist ein Pflichtvolume.
- Docker-Behandlung: automatisch.
- Bestehendes Merlin-Repository weiterverwenden.

Die tatsächlichen Repository-, SSH- und Schlüsselbundparameter sind aus der Referenzimplementierung zu übernehmen.

### Blackpearl

- Rechnername: Blackpearl.
- Benutzer: hildegard.
- Internes APFS-Datenvolume.
- Derzeit kein zusätzliches Volume.
- Docker-Behandlung: automatisch.
- Sicherungsumfang: gesamtes Benutzerverzeichnis unter Berücksichtigung der Ausschlussregeln.
- OneDrive, Dropbox und iCloud bleiben im Sicherungsumfang.
- SSH-Alias: legolas-borg-blackpearl.
- Repository: `ssh://legolas-borg-blackpearl/srv/backup10/borg-macs/Blackpearl`.
- Schlüsselbund-Service: borg-blackpearl.

Beide Rechner verwenden dieselben Skripte.

## 7. Volume-Erkennung und -Prüfung

Die Engine muss beliebig viele konfigurierte APFS-Volumes unterstützen.

Jedes Volume besitzt mindestens folgende Eigenschaften:

- Eindeutige Bezeichnung.
- Mountpoint.
- Volume-UUID beziehungsweise geeignete stabile Identifikation.
- Pflichtvolume oder optionales Volume.
- Snapshot erforderlich.
- Zugeordnete Sicherungsquellen.
- Archivpfad.

Die aktuelle Gerätekennung ist bei jedem Backup dynamisch zu ermitteln.

Gerätekennungen wie `disk3s5` oder `disk3s7` dürfen nicht fest codiert werden.

### Verhalten

- Keine zusätzlichen Volumes konfiguriert: ausschließlich internes Datenvolume sichern.
- Alle Pflichtvolumes verfügbar: Backup zulassen.
- Pflichtvolume fehlt: Backup zurückstellen.
- Optionales Volume fehlt: übrige Volumes sichern und fehlendes Volume melden.
- Falsche Volume-UUID: Backup zurückstellen beziehungsweise abbrechen.
- Snapshot eines Pflichtvolumes fehlgeschlagen: Backup abbrechen.
- Nicht konfigurierte externe Datenträger: ignorieren.

Ein lediglich vorhandenes Verzeichnis unter `/Volumes` darf nicht als Nachweis eines eingehängten Volumes gelten.

## 8. Automatische Docker-Behandlung

Die Docker-Behandlung ist auf allen Rechnern vorhanden und wird dynamisch aktiviert.

Die bestehende Merlin-Implementierung ist als Referenz zu analysieren.

Vor jedem relevanten Backup ist zu prüfen:

1. Ist Docker installiert?
2. Läuft Docker?
3. Sind Container aktiv?
4. Welche Daten oder Volumes müssen konsistent gesichert werden?
5. Welche vorbereitenden Maßnahmen sind erforderlich?

### Anforderungen

- Docker nicht installiert: Behandlung überspringen.
- Docker installiert, aber nicht aktiv: Docker nicht starten.
- Docker aktiv: konsistente Sicherung entsprechend dem erprobten Merlin-Verfahren vorbereiten.
- Fehler bei der Vorbereitung: keine unbemerkt inkonsistente Sicherung durchführen.
- Ursprünglichen Docker-Betriebszustand dokumentieren.
- Nach Abschluss der für die Konsistenz erforderlichen Snapshot-Erstellung den ursprünglichen Betriebszustand möglichst zeitnah wiederherstellen.
- Wiederherstellung des Docker-Betriebszustands auch bei Fehlern und kontrollierten Abbrüchen.
- Wiederherstellung des ursprünglichen Zustands nach unerwartetem Prozessabbruch vorsehen.
- Keine Container oder Volumes löschen.

Eine APFS-Sicherung allein darf nicht pauschal als anwendungskonsistente Docker-Datensicherung bezeichnet werden.

## 9. APFS-Snapshot-Verwaltung

Die Engine muss für alle konfigurierten und verfügbaren Sicherungsvolumes geeignete APFS-Snapshots erstellen und schreibgeschützt einhängen.

Die vorhandenen Snapshot-Verfahren aus Merlin und Blackpearl sind zu übernehmen und zu vereinheitlichen.

### Anforderungen

- Eindeutige temporäre Mountpoints.
- Mountpoints außerhalb benutzerbeschreibbarer Verzeichnisse beziehungsweise in sicher erzeugten, geschützten Verzeichnissen.
- Schreibgeschützte Einhängung.
- Keine Veränderung der Originaldateien.
- Keine Sicherung aus dem Live-Dateisystem als stillschweigender Ersatz eines fehlgeschlagenen Pflicht-Snapshots.
- Stabile relative Archivpfade.
- Keine temporären Snapshot-Mountpoints in den Archivpfaden.
- Unterstützung mehrerer APFS-Volumes.
- Dokumentation der jeweiligen Snapshot-Zeitpunkte.

Mehrere APFS-Volumes sind nicht automatisch als atomar gemeinsamer Snapshot zu betrachten.

### Bereinigung

Bei Erfolg, Warnung oder Fehler:

- Snapshots zuverlässig aushängen.
- Temporäre Verzeichnisse entfernen.
- Sperren ordnungsgemäß freigeben.
- Fehler bei der Bereinigung melden.
- Keine vorhandenen Time-Machine- oder CCC-Snapshots löschen.

Automatische Snapshot-Löschung bleibt zunächst deaktiviert, sofern nicht eindeutig nachgewiesen werden kann, dass der betreffende Snapshot ausschließlich durch diesen Backup-Lauf erzeugt wurde.

## 10. Include- und Exclude-Regeln

Die vorhandenen Sicherungsregeln beider Referenzimplementierungen sind vollständig zu analysieren.

Es müssen unterschiedliche Sicherungsumfänge über Konfiguration möglich sein.

Blackpearl sichert grundsätzlich das vollständige Benutzerverzeichnis von Hildegard.

Insbesondere eingeschlossen bleiben:

- Documents.
- Desktop.
- Downloads.
- Pictures.
- Movies.
- Music.
- Persönliche Verzeichnisse.
- Mail.
- Schlüsselbund.
- Programmeinstellungen.
- Application Support.
- Containers.
- Group Containers.
- OneDrive.
- Dropbox.
- iCloud.

Die bereits getesteten Ausschlussregeln für Papierkörbe, Caches, Spotlight-Indizes, geschützte technische Apple-Dateien und FileProvider-Tombstones sind zu übernehmen.

Keine pauschalen neuen Ausschlüsse persönlicher Daten einführen.

Änderungen an bestehenden Sicherungsumfängen sind ausdrücklich zu dokumentieren.

## 11. SSH-Verbindung und Repository-Prüfung

Alle Sicherungen verwenden die vorhandenen SSH-Konfigurationen und die bestehenden Repositorys auf Legolas.

Legolas:

- IP-Adresse: 192.168.100.20.
- Backup-Datenträger: `/srv/backup10`.
- Datenträgergröße: 10 TB.
- Volume-UUID: `590e524b-8df1-4898-b254-fa0315a455db`.

Die serverseitigen Borg-Guards bleiben bestehen.

Vor jedem Backup:

- SSH-Erreichbarkeit prüfen.
- Schlüsselbundzugriff prüfen.
- SSH-Masterverbindung aufbauen.
- Repository über den vorhandenen Guard prüfen.
- Verfügbarkeit des korrekten Backup-Datenträgers sicherstellen.
- Repository-Identität prüfen.

### SSH-Anforderungen

- BatchMode.
- StrictHostKeyChecking.
- ConnectTimeout.
- ServerAliveInterval.
- ServerAliveCountMax.
- Individueller SSH-ControlSocket.
- Keine interaktiven Passwortabfragen im automatischen Betrieb.
- Bestehende SSH-Schlüssel weiterverwenden.
- SSH-Masterverbindung nach Abschluss zuverlässig schließen.

Eine veraltete Socket-Datei darf nicht dauerhaft weitere Sicherungen verhindern. Vor einer Bereinigung ist zu prüfen, ob die zugehörige Verbindung tatsächlich noch aktiv ist.

Die Engine darf niemals automatisch ein neues Repository initialisieren, wenn das vorhandene Repository nicht verfügbar ist.

## 12. Borg-Backup

Die bestehende Borg-1.4.x-Infrastruktur wird weiterverwendet.

Vorgesehene Parameter:

- Kompression: lz4.
- Checkpoint-Intervall: 600 Sekunden.
- Verwendung der bestehenden Verschlüsselung.
- Relative und stabile Archivpfade.
- Detaillierte Fehlerprotokollierung.
- Archivinformationen nach erfolgreicher Erstellung abrufen.
- Vorhandene Deduplizierung weiterverwenden.

Archivname:

```text
<Rechnername>-YYYY-MM-DD_HH-MM-SS
```

Bestehende Archive bleiben unverändert.

Die neue Engine muss mit den bestehenden Repositorys und Borg-Versionen kompatibel bleiben.

Die Auswirkungen wechselnder Snapshot-Mountpoints auf den Borg-Dateicache sind zu untersuchen. Die Deduplizierung und die stabile Wiederherstellbarkeit dürfen durch Optimierungen nicht beeinträchtigt werden.

### Exit-Codes

- 0: erfolgreich.
- 1: Warnung beziehungsweise unvollständig bestätigte Sicherung.
- 2 und weitere Fehlercodes: Fehler entsprechend der Borg-Version.

Die verwendete Borg-Version und der konfigurierte Exit-Code-Modus sind zu berücksichtigen.

Warnungen dürfen nicht automatisch in Erfolg umgewandelt werden.

Eine erfolgreiche Archivabfrage mit `borg info` bestätigt die Existenz des Archivs, nicht die vollständige Integrität sämtlicher Dateiinhalte.

## 13. Schutz vor Ruhezustand

Während eines laufenden Backups soll der normale automatische Ruhezustand verhindert werden.

Vorgesehen:

```bash
/usr/bin/caffeinate -i -s
```

Dabei ist zu berücksichtigen, dass `-s` nur im Netzbetrieb wirksam ist und der Schutz beim Zuklappen des MacBooks nicht garantiert werden kann.

Anforderungen:

- Bildschirm darf ausgeschaltet werden.
- Keine dauerhafte Veränderung der macOS-Energieeinstellungen.
- Kein globales Deaktivieren des Ruhezustands mit pmset.
- Ruhezustandsschutz nach Abschluss automatisch freigeben.
- Unterbrechungen durch Zuklappen tolerieren.
- Beim späteren Wiederanlauf vorhandene Borg-Daten wiederverwenden.

## 14. Sperren und Parallelität

Pro Rechner darf maximal ein Backup-Prozess aktiv sein.

Die Sperrverwaltung muss berücksichtigen:

- Automatische Backup-Aufrufe.
- Manuelle Backup-Aufrufe.
- Dry-Runs.
- Cloud-Nachsicherungen.
- Unerwartete Prozessabbrüche.
- Neustarts des Rechners.

Veraltete Sperren müssen sicher erkannt werden können.

Eine aktive Borg-Repository-Sperre darf nicht automatisch gewaltsam aufgehoben werden.

Es darf kein automatischer Aufruf von `borg break-lock` erfolgen.

## 15. Sicherheitsarchitektur

Privilegierte Operationen sind auf die technisch erforderlichen Aufgaben zu begrenzen.

Root-Aufgaben:

- APFS-Snapshot-Erstellung.
- Snapshot-Mounts.
- Snapshot-Unmounts.
- Verwaltung geschützter temporärer Verzeichnisse.
- Notwendige privilegierte Systemoperationen.

Benutzer-Aufgaben:

- Borg.
- SSH.
- Schlüsselbund.
- Docker-Benutzeroperationen.
- Python-Nachsicherung.
- Mailversand.
- Statusverwaltung.
- Protokollierung.

Root darf keine durch Standardbenutzer veränderbaren Skripte, Konfigurationen oder Homebrew-Programme ausführen.

Sudo-Berechtigungen sind später auf eindeutig definierte Befehle und Parameter zu beschränken.

Keine allgemeinen NOPASSWD-Administratorrechte.

Keine Passphrasen in:

- Protokollen.
- Kommandozeilenargumenten.
- Git.
- JSON-Konfigurationen.
- Statusdateien.

## 16. Kommandozeilenschnittstelle

Die gemeinsame Engine muss mindestens folgende Betriebsarten unterstützen:

```text
macborg-agent.sh --check
macborg-agent.sh --dry-run
macborg-agent.sh --once
macborg-agent.sh run
```

### --check

- Konfiguration validieren.
- Volumes prüfen.
- Docker-Zustand feststellen.
- SSH und Schlüsselbund prüfen.
- Repository-Verfügbarkeit prüfen.
- Keine Sicherung erstellen.

### --dry-run

- Vollständige technische Backup-Kette prüfen.
- APFS-Snapshot-Verfahren testen.
- Sicherungsquellen und Ausschlüsse prüfen.
- Kein Sicherungsarchiv erstellen.

### --once

- Ein vollständiges manuelles Backup ausführen.
- Status und Exit-Code korrekt dokumentieren.

### run

- Einstiegspunkt für die spätere automatische Backup-Steuerung.

Die vollständige Zeitsteuerung wird in einer späteren Spezifikation implementiert.

## 17. Vorbereitung weiterer Entwicklungsphasen

Die Engine muss bereits geeignete Schnittstellen für folgende zukünftige Funktionen besitzen:

- Automatische Live-Nachsicherung.
- SHA256-Verifizierung.
- Kombinierte Backup-Mailberichte.
- Backup der eigenen Konfiguration.
- Versionierte JSON-Statusverwaltung.
- Native SwiftUI-Menüleisten-App.
- Vorta-Integration.
- Start beim Aufklappen des MacBooks.
- Start um 08:00 Uhr bei bereits geöffnetem und wachem MacBook.
- Wiederholungsprüfungen alle 15 Minuten.
- Maximal ein erfolgreiches automatisches Backup pro Kalendertag.
- Wiederanlauf nach Ruhezustand.
- Versionierte Installation und Updates.

Vorhandene funktionierende Nachsicherungs- und Mail-Komponenten sind zu erhalten. Ihre vollständige Vereinheitlichung erfolgt in Spec 02.

## 18. Aufbewahrung und Archivlöschung

In dieser Entwicklungsphase keine automatische Archivlöschung implementieren oder aktivieren.

Insbesondere:

- Kein produktiver `borg prune`.
- Kein `borg delete`.
- Kein automatisches `borg compact`.
- Keine Veränderung bestehender Archive.

Spätere Aufbewahrungsregeln müssen Hauptarchive und zugehörige Live-Ergänzungsarchive gemeinsam berücksichtigen.

## 19. Tests

Automatisierte Tests sind für folgende Szenarien vorzusehen:

| Szenario | Erwartetes Verhalten |
|---|---|
| Gültiges Merlin-Profil | Akzeptiert |
| Gültiges Blackpearl-Profil | Akzeptiert |
| Ungültige Konfiguration | Abbruch |
| Kein zusätzliches Volume | Reguläre interne Sicherung |
| Pflichtvolume fehlt | Backup zurückgestellt |
| Optionales Volume fehlt | Dokumentierter Hinweis |
| Falsche Volume-UUID | Keine Sicherung des falschen Volumes |
| Docker nicht installiert | Übersprungen |
| Docker installiert, aber gestoppt | Nicht gestartet |
| Docker aktiv | Vorbereitung und Zustandswiederherstellung |
| Docker-Vorbereitung fehlgeschlagen | Kein stillschweigender Erfolg |
| Legolas nicht erreichbar | Backup zurückgestellt |
| Backup-Festplatte nicht verfügbar | Backup zurückgestellt |
| Falsches Repository | Abbruch |
| Borg-Sperre vorhanden | Sicherer Abbruch beziehungsweise Rückstellung |
| Borg Exit-Code 0 | Erfolg |
| Borg Exit-Code 1 | Warnung |
| Borg-Fehler | Fehler |
| Snapshot-Mount fehlgeschlagen | Sichere Bereinigung |
| Prozessabbruch | Sichere Bereinigung beziehungsweise Wiederanlauf |
| Paralleler Backup-Aufruf | Kein zweites Backup |

Für automatisierte Tests sind simulierte Systembefehle und temporäre Testverzeichnisse zu verwenden.

Automatisierte Tests dürfen niemals produktive Docker-Container stoppen, produktive Snapshot-Konfigurationen verändern oder auf produktive Borg-Repositorys schreiben.

Zusätzlich sind sämtliche Shell-Skripte syntaktisch und sämtliche Python-Dateien auf Kompilierbarkeit zu prüfen.

## 20. Dokumentation

Folgende Dokumente erstellen:

```text
docs/
├── ARCHITECTURE.md
├── REFERENCE-ANALYSIS.md
├── CONFIGURATION.md
├── SECURITY.md
├── TESTING.md
└── SPEC-01-IMPLEMENTATION.md
```

Die Referenzanalyse muss insbesondere enthalten:

- Gemeinsamkeiten der bisherigen Implementierungen.
- Unterschiede.
- Übernommene Funktionen.
- Erkannte Fehler und Schwachstellen.
- Begründung technischer Entscheidungen.
- Noch offene Punkte.

## 21. Entwicklungsablauf

1. Vorhandenes Projekt und Referenzimplementierungen analysieren.
2. Bestehende Funktionen und Unterschiede dokumentieren.
3. Sicherheitskritische Bereiche identifizieren.
4. Gemeinsames Konfigurationsschema entwickeln.
5. Gemeinsame modulare Engine implementieren.
6. Merlin- und Blackpearl-Konfigurationen vorbereiten.
7. Automatisierte Tests entwickeln und ausführen.
8. Dokumentation vervollständigen.
9. Implementierungsergebnis zusammenfassen.

Nicht nur eine Architektur beschreiben, sondern die Engine im Projektverzeichnis tatsächlich implementieren.

## 22. Schutz der bestehenden Produktivsysteme

Während dieser Entwicklungsphase ausdrücklich verboten:

- Bestehende Merlin-Sicherung verändern.
- Bestehende Blackpearl-Installation verändern.
- LaunchAgents installieren oder deaktivieren.
- Sudoers-Dateien verändern.
- Produktive Borg-Repositorys verändern.
- Produktive Archive erstellen oder löschen.
- Produktive Docker-Container stoppen.
- Legolas-Guards verändern.
- Systemweite Programme installieren.
- Zugangsdaten in Git übernehmen.

Alle Änderungen erfolgen ausschließlich innerhalb des neuen Projektverzeichnisses.

Fehlende Informationen sind aus den Referenzimplementierungen zu ermitteln. Nicht eindeutig ermittelbare Parameter sind als offene Konfiguration zu dokumentieren und dürfen nicht erfunden werden.

## 23. Abnahmekriterien

Spec 01 ist abgeschlossen, wenn:

- Eine gemeinsame Backup-Engine implementiert wurde.
- Keine rechnerabhängigen Skriptduplikate erforderlich sind.
- Beide Rechnerprofile unterstützt werden.
- Die Volume-Prüfung generisch implementiert ist.
- Die Docker-Behandlung generisch implementiert ist.
- Die vorhandenen Borg-Repositorys weiterhin unterstützt werden.
- Die Privilegientrennung gewährleistet ist.
- Die automatisierten Tests erfolgreich sind.
- Die Dokumentation vollständig ist.
- Keine produktive Installation verändert wurde.

Zum Abschluss eine Zusammenfassung liefern mit:

- Neu erstellten Dateien.
- Implementierten Funktionen.
- Ergebnissen der Tests.
- Abweichungen von der Spezifikation.
- Noch bestehenden Risiken.
- Offenen Konfigurationsparametern.
- Empfehlungen für Spec 02.

Nach Abschluss von Spec 01 keine Installation und keine Migration durchführen.
