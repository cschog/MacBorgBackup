# Phase 1 – Merlin: Architekturkorrektur

Stand: 05.12.2026. **Entwicklungsstand, nicht produktiv installiert und nicht abgenommen.**
Diese Vorgabe ersetzt für den aktiven Backup-Ablauf die bisherigen Spec-01-bis-06-Architekturentscheidungen.
Blackpearl bleibt unverändert. Der Paketbau für Blackpearl ist bis zur Merlin-Abnahme gesperrt.

## Konkreter Umsetzungsplan und Stand

1. Merlin-Originale unverändert als technische Referenz erhalten: erledigt, alle 17 vorhandenen Referenzdateien gegen `reference-sha256.json` geprüft.
2. Funktionierenden Ablauf nach `engine/merlin/` ableiten, Konstanten beim Paketbau aus dem Rechnerprofil einsetzen: implementiert.
3. Bestehende SwiftUI über denselben CLI-/JSON-Vertrag anbinden und Installer anpassen: implementiert und offline getestet.
4. Alte Automatik getrennt prüfen und Wiederaufnahme vorbereiten: erledigt, Einschalten benötigt ausdrückliche Freigabe.
5. Reale Merlin-Prüfung einschließlich neuem Archiv, Wiederherstellung und Automatik: **offen**, erst nach ausdrücklicher Freigabe für einen kontrollierten Teststand.
6. Erst nach vollständiger Abnahme Commit und eindeutigen Merlin-Release-Tag setzen. Anschließend Phase 2, danach Merlin-Regression; V1.0 erst am Ende.

## Nachgewiesene Ausgangsbasis

Die lokalen Produktionsprotokolle unter `/Library/Application Support/MerlinBorg/logs/` enthalten:

| Lauf | Archiv | Dateien | Ergebnis |
|---|---|---:|---|
| 01.12.2026, Snapshot-Test | `Merlin-snapshot-test-2026-12-01_11-23-06` | 642.635 | Borg OK, Gesamtergebnis 0 |
| 02.12.2026, regulär | `Merlin-2026-12-02_05-00-31` | 642.536 | Borg OK, Gesamtergebnis 0; 820,26 GB Originaldaten |

Dies sind Nachweise der **alten** Installation, keine Abnahme des neuen Adapters.
Die Referenzprüfsummen wurden nicht neu festgelegt; die bestehenden Werte bleiben maßgeblich.

## Aktiver Ablauf

SwiftUI → fester installierter `macborg-agent.py` → bestehende Installations-/Freigabeprüfung →
`shell_adapter.py` → `engine/merlin/agent.sh` → natives, fest adressiertes Gateway →
`engine/merlin/core.sh` → `snapshot.sh`, `docker.sh`, `config-backup.sh`.
Nach dem Snapshot-Kern folgen die abgeleiteten vorhandenen Python-Werkzeuge `fallback.py` und `mail-client.py`.

Python übernimmt am Einstieg nur Sperre, Freigaben, Start, Status und Protokollübertragung. Der neue Python-Backupablauf in `agent.execute` und seine bisherigen Fachmodule werden vom CLI nicht mehr aufgerufen. Sie bleiben als historischer Entwicklungsstand erhalten; ihre alten Tests sind keine Abnahme des aktiven Shell-Kerns.

Der Shell-Agent behält die ursprüngliche Benutzer-/Volume-/Schlüsselbund-/SSH-/Repositoryprüfung, Mail-Outbox und Tagesmarker mit einmaligem Retry nach schwerem Fehler. `run` verwendet die Originalsteuerung. `--once`, `--check` und der ergänzte `--dry-run` bleiben die UI-Schnittstelle. Automatische Aufrufe erfolgen über den bisherigen launchd-Takt (05:00 und alle 900 Sekunden), ohne neu entwickelten Ereignis-Watcher. Die UI-Vorschau liest dazu die tatsächlichen Original-Tagesmarker. Pause bleibt über den vorhandenen Benutzerkontrollschalter möglich.

Das Paket enthält nur das ausgewählte Profil. `installer/merlin_profile.py` erzeugt daraus gequotete, später rootgeschützte Konstanten (`core-profile.sh`) sowie Include-/Exclude-Dateien. Das ist keine neue Laufzeit-Konfigurationssprache für Anwender: `host.json` bleibt die Quelle.

## Einzelne Abweichungen und Begründungen

| Original / Stelle | Änderung | Grund |
|---|---|---|
| Alle Merlin-Skripte: feste Pfade/Benutzer/Host/Repo/Programme | Konstanten aus geprüftem Rechnerprofil; Dateinamen unter `engine/merlin/` | Gemeinsamer konfigurierbarer Kern; SSH-Schlüssel, Ziel, Schlüsselbunddienst und Repository bleiben dieselben. |
| `merlin-agent.sh`: Rootaufruf und ungenutzte Passphrase-Pipeline | Festes natives Gateway mit `backup`, `dry-run`, `probe`; keine Passphrase über stdin | Bestehende geschützte UI-/Installationsschnittstelle beibehalten; Root-Kern bezieht Benutzerzugriff wie im getesteten Snapshot-Skript. |
| Agent: `run`/`--once`/`--check` | `--dry-run` ergänzt; Automatik-/Pausenschalter vor tatsächlicher Ausführung | Vorhandene UI-Aktionen an Originaltechnik anbinden. |
| Agent: konstante Startstunde 5 | Profil-Stunde/Minute und explizite Zeitzone | Konfigurierbarkeit; Merlin bleibt bei 05:00. Ein Retry erfolgt weiterhin beim nächsten launchd-Intervall. |
| Agent: Repositoryabfrage nicht möglich | Vorhandene tägliche Nichterreichbarkeits-Mail auch hier verwenden | Die vorhandene Fehlermeldung nicht nur bei SSH-Ausfall nutzen. |
| Aktiver Rootzweig aus `merlin-backup.sh` | Als `core.sh` übernommen; unerreichbarer älterer Live-Hauptbackup-Zweig nicht aktiviert | Der erfolgreiche Snapshot-Pfad bleibt maßgeblich. Live-Nachsicherung bleibt erhalten. |
| Rootzweig: Protokoll unter altem Installationstree | Temporäres Berichtseingangsprotokoll; dauerhaftes Gesamtprotokoll im bisherigen UI-Logverzeichnis; gesondertes Fallbackprotokoll | Bestehende UI kann Status und vollständige Ausgaben lesen. Bericht verweist auf dauerhaftes UI-Protokoll. |
| Snapshot: feste 28, feste Volumepfade | Quellenanzahl und zwei Volumepfade aus Profil | Merlin behält alle 28 Quellen. Keine zusätzlichen Volumemodelle oder Blackpearl-Technik entwickelt. |
| Snapshot: Konfigurationsbackup vor Sperre | Hinter Erwerb derselben ursprünglichen Backup-Sperre | Parallele Konfigurationssicherungen vermeiden. |
| Snapshot-Cleanup: Sperre auch nach fehlgeschlagenem Unmount entfernt | Sperre bei Unmountfehler erhalten | Verhindert einen Folgelauf auf belegten Original-Mountpfaden. Manuelle Bereinigung erforderlich. |
| Docker: festes Programm, Benutzer und `sonarqube-db-1` | Aus Profil; Modus `disabled` ergänzend möglich | Vom Auftrag verlangte optionale Rechnerfunktion. Reihenfolge, Health-Prüfung, Zeitlimits und Wiederanlauf bleiben unverändert. |
| Konfigurationsbackup: nur alte Installation | Dieselbe tar-/Listenprüfungs-/Umbenennungs-Technik; neue Engine/Profil/Binärdateien zusätzlich zu den unverändert verlangten Originaldateien und historischen Kopien | Alte und neue Konfiguration vollständig im bereits gesicherten `.config/merlin-borg/config.tar.gz` erhalten. |
| Fallback: feste Konstanten und Archivpräfix | Kontrollierte Profilwerte per Environment, gequoteter SSH-Socket und Hostpräfix | Algorithmus, Documents-Grenze, Größenlimits, Sperre und SHA256-Streamingvergleich unverändert. |
| Fallback: Borg create ohne Statistik | `--stats` ergänzt, übrige Parameter unverändert | Vollständigen Bericht auch für Nachsicherung ermöglichen. |
| Rootzweig: Fallbackfehler blieb Hauptwarnung | Schweren Fallbackfehler im Gesamtergebnis erhalten | Ein fehlgeschlagener Ergänzungslauf darf nicht als bloße erfolgreiche Nachsicherung erscheinen; Hauptwarnung bleibt mindestens 1. |
| Mail: Statistik des letzten Archivs überschreibt Hauptstatistik | Hauptstatistik erhalten; Fallback-Statistik und Verifizierungszeilen separat aufnehmen | Vollständiger nachvollziehbarer Bericht. Outbox-Ort, atomare Ablage, Versandbatch und SMTP-Konfiguration bleiben erhalten. |
| Mail: feste Absender/Empfänger/msmtp | Werte des Merlin-Profils | Konfigurierbarkeit ohne Änderung bestehender Zugangsdaten. Kein Testversand während dieser Entwicklung. |
| Neues Python-System: anderer Dateicache, APFS-Helfer, SSH-Sitzungen, Docker-/Schedulerlogik | Im operativen Einstieg außer Betrieb | Rückkehr zur Referenz: `tmutil localsnapshot`, `diskutil apfs listSnapshots`, `mount_apfs -o rdonly,nobrowse`, Original-Socket und Borg-Standardcache. Keine APFS-Neuentwicklung. |
| Installer: generisches Paket und Ereignis-Watcher | Merlin-Referenzkern und CoreGateway; Original-launchd-Takt; Blackpearl-Bau gesperrt | Verbindliche Phasenreihenfolge. Paket besitzt weiterhin keine automatisch ausgeführten Installationsskripte. |
| Inbetriebnahme: alte Dienste vor Installationsbeginn pausieren | Erst unmittelbar vor ausdrücklich bestätigtem Snapshot-Test pausieren | Fehlgeschlagene Paketinstallation soll die alte Automatik nicht unnötig abschalten. |

Unverändert bleiben im Hauptbackup `--one-file-system --compression lz4 --checkpoint-interval 600`, `--stats --progress`, Borg im Benutzerkontext, Archivnamen, Archivpfade, alle Quellen/Ausschlüsse, vorhandene Repository-Historie und keine Archivlöschung. Es wird kein `--files-cache disabled` mehr ergänzt; das Merlin-Profil weist deshalb ausdrücklich `files_cache: default` aus.

Die aus dem Original stammenden Grenzen bleiben sichtbar: feste zwei Volumearten in Phase 1, feste Snapshotwurzel, mkdir-Sperren, Docker-Wiederherstellung im Shell-Trap und keine automatische Reparatur nach SIGKILL. Die Paketvalidierung verweigert Optionen, die der übernommene Merlin-Ablauf nicht unterstützt, statt sie stillschweigend zu ignorieren. Profilseitig sind für Merlin Mail und Fallback aktiviert, der Zeitplan bleibt bis zur gesonderten Freigabe deaktiviert.

## Prüfung der bisherigen Backup-Automatik

Am 05.12.2026 gelesen:

- Regulärer Benutzer-Agent `gui/502/de.chris.merlin-borg`: deaktiviert und nicht geladen.
- Test-Agent: deaktiviert. Er wird nicht automatisch wieder aktiviert.
- Alter Systemdienst `system/de.chris.merlin-borg`: deaktiviert und nicht geladen; separater älterer Einstieg, bleibt unangetastet.
- Neue Automatik `de.macborgbackup.scheduler`: nicht geladen.
- Bereits installierte neue Version: `0.6.2-9dc9b054970c`, alle Abnahme-/Backupfreigaben false.
- Früherer Zustand laut `~/Library/MacBorgBackup/legacy-before-commissioning.json`: regulärer Benutzer-Agent war geladen/aktiviert; Systemdienst bereits deaktiviert.
- Alter Agent hatte heute versucht; Protokoll noch bis 16:46 Uhr mit Tageslimit-Meldungen. Die aktuellen Sperrpfade fehlen; keine Snapshot-Mounts unter der Originalwurzel in der Mountliste.

`installer/resume-original-merlin.sh --check` wurde rein lesend erfolgreich ausgeführt. Es prüft die alte Agentdefinition, Originaldateien, Sperren und konkurrierende neue Automatik. `--resume` prüft zusätzlich die vorhandene sudo-Berechtigung, aktiviert und lädt **nur den alten regulären Benutzer-Agenten**. Das löst wegen `RunAtLoad` dessen Tagesprüfung aus. Es installiert keinen Entwicklungsstand und ändert weder Originalskripte noch SSH oder Schlüsselbund.

**Noch nicht ausgeführt:** `--resume`. Das ist eine produktive Änderung und benötigt nach dem Auftrag eine ausdrückliche Freigabe. Der direkte sudo-Listencheck und die globale Prozessliste sind im Entwicklungssandbox nicht verfügbar; deshalb ist eine vollständig unabhängige Prozess-/sudo-Prüfung noch nicht bestätigt. Die im Wiederaufnahmebefehl enthaltene sudo-Prüfung muss vor Einschalten erfolgreich sein.

## Entwicklungsprüfungen

- 11 gezielte Tests: Referenzhashes, Profilübersetzung, Ausschlüsse, optionale Docker-Deaktivierung, Original-Retrymarker/launchd, UI-Status und Warnungen, getrennte Mailstatistik, SHA256-Erfolg/-Fehler sowie isolierte Shell-Läufe für zwei Read-only-Mounts, unveränderte Borg-Parameter und Unmountfehler.
- Gesamte Python-Testsuite: 269 Tests erfolgreich, ein optionaler lokaler Borg-Test ausgelassen. Anschließend zwei zusätzliche Paket-/Gatewaytests ergänzt; alle 51 Tests dieser Gruppe erfolgreich. Viele davon betreffen historische Module, nicht den aktiven Shell-Kern.
- Swift-Modell-/App-Integration: 88 Prüfungen erfolgreich.
- Nativer CoreGateway und inaktives Merlin-Paket lokal gebaut; keine Installation/Aktivierung vorgenommen. Die endgültig erzeugten Merlin-Ausschlüsse sind bytegleich mit der Referenz; alle 28 Includes stimmen einschließlich Reihenfolge überein.

Die Shell-Integrationstests ersetzen in einer temporären Kopie sämtliche System-/Borg-/sudo-Aufrufe durch Fakes. Sie führen keine Snapshots, Docker-Stopps, Netzwerkzugriffe, Schlüsselbundzugriffe oder Mailversände aus.

## Reale Merlin-Abnahme – offen

Nach ausdrücklicher Freigabe zur kontrollierten Installation die bestehende Einrichtungsoberfläche verwenden. Der Verbindungstest, Snapshot-Test und manuelle Backup-Aufruf bleiben an die geschützte Installation gebunden. Die vorläufige `backup_authorized`-Berechtigung ist eine Erlaubnis für den echten Testlauf, **keine endgültige Phase-1-Abnahme**.

| Nachweis | Stand |
|---|---|
| Manueller Start aus neuer UI | offen |
| Konfigurationsarchiv einschließlich Originaldateien | offen |
| Docker-Stopp und Wiederanlauf aller zuvor laufenden Container | offen |
| Snapshots und Read-only-Mounts beider Merlin-Volumes | offen |
| Vollständiges neues Borg-Archiv mit allen 28 Quellen | offen |
| Live-Nachsicherung bei passender Warnung und SHA256-Verifizierung | offen |
| Cleanup, keine verbliebenen Mounts/Sperren | offen |
| Vollständiger tatsächlich zugestellter Mailbericht, Outbox bei Versandfehler | offen |
| Status und beide Protokolle in UI | offen |
| Ausgewählte Dateien aus genau dem **neu erstellten Archiv** wiederhergestellt und verglichen | offen |
| Automatik ausdrücklich freigeschaltet und regulärer Lauf nachgewiesen | offen |

Für die Wiederherstellung das neue Archiv explizit auswählen; der vorhandene `macborg-restore.py --archive <NEUES-ARCHIV> --member <ARCHIVPFAD> --reference <DATEI>` prüft die Extraktion per SHA256-Datenstrom. Zusätzlich ausgewählte Dateien mit Borg als Benutzer in ein leeres Testverzeichnis extrahieren und mit den unveränderten Originalen vergleichen. Das ist kein Erfolg allein aufgrund von `borg info` oder eines alten Archivs.

Erst wenn alle realen Nachweise vorliegen: Quellenstand einschließlich UI, Engine, Installer und Dokumentation committen, eindeutigen Tag etwa `merlin-phase1-accepted-YYYYMMDD` setzen und Paket-/Profilhashes mit den Abnahmeprotokollen festhalten. Kein V1.0-Tag vor Blackpearl und anschließender Merlin-Regression. Das Repository hat derzeit noch keinen ersten Commit; deshalb wird hier kein bereits abgesicherter Git-Stand behauptet.

## Wiederherstellbarer Entwicklungsstand

Inaktives Paket: `releases/MacBorgBackup-Merlin-0.7.0-13bf3d55281c.pkg`. Release-ID: `0.7.0-13bf3d55281c`. Dies ist keine Abnahme und kein Git-Release-Tag.

Paket-SHA256: `be17c84450271c518613f76dd20646368df571339603756bc8856f122fec984b`. Der vollständige lokale Quellenstand einschließlich unveränderter Referenzen liegt zusätzlich unter `releases/MacBorgBackup-Merlin-phase1-development-source.tar.gz`; Prüfsummen und Status stehen in der zugehörigen `.json`-Datei. Das Quellarchiv ist ein Entwicklungs-Sicherungsstand, kein Nachweis eines realen Backups.
