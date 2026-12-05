# MacBorgBackup – Spec 03

## Geschützte Installation und manuelle App-/Engine-Anbindung

Stand: 02.12.2026. Zielversion der App: 0.3.0; gemeinsame Engine weiterhin Ziel 1.0. Der Nutzer hat Ausarbeitung und Umsetzung dieser Entwicklungsphase beauftragt.

## Ziel und Abgrenzung

Die bisherige Vorschau erhält eine konkrete, abgesicherte Verbindung zur gemeinsamen Engine. Versionierte Installationspakete, eine gesonderte Aktivierung und konfigurationsgebundene Freigabestufen bereiten den produktiven Einsatz vor. Keine bestehende Merlin-/Blackpearl-Installation wird während der Entwicklung verändert. Paketbau ist keine Installation; Aktivierung ist keine Backupfreigabe.

Die Entwicklungsarbeit liefert sämtliche Programme, Pakete, Prüfungen und Bedienoberflächen. Tatsächliche Installation, Hardwareprüfung, Guard-/Restore-Nachweise und Migration bleiben separate, ausdrücklich zu bestätigende Betriebsschritte. Fehlende externe Werte werden nicht erfunden.

## 1. Versionierte Pakete

- Reproduzierbarer lokaler Bau von `.pkg`-Artefakten aus Engine, gewähltem Profil und Installerquellen.
- Eindeutige Release-ID aus Version und Inhaltshash; unterschiedliche Inhalte erhalten unterschiedliche Verzeichnisse und Paketkennungen.
- Payload ausschließlich unter `/Library/Application Support/MacBorgBackup/versions/<Release-ID>/`.
- Keine preinstall-/postinstall-Skripte, kein LaunchAgent, keine automatische Aktivierung, kein systemweiter Python-/Borg-Installer.
- SHA256-Prüfliste sämtlicher Release-Dateien und gesonderter Paketprüfbericht mit Hash, Profil, offenen Angaben und Signierstatus.
- Unvollständige Profile dürfen als klar markierte inaktive Entwürfe gepackt werden. `--strict` lehnt diese ab. Aktivierung lehnt sie ebenfalls ab.
- Paketbau kopiert keine privaten Schlüssel, Passwörter, fremden Profile oder Referenzen.
- Ohne vorhandene Developer-ID-Identität werden Pakete ausdrücklich als lokal/unsigniert markiert; keine vorgetäuschte Notarisierung oder Herausgeberauthentizität.

## 2. Aktivierung und Wartung

Ein ausschließlich aus dem installierten, rootgeschützten Versionsverzeichnis ausführbares Werkzeug aktiviert die Engine nach bewusster Administratorentscheidung.

- Root-Eigentümer, Schreibschutz, Symlinkfreiheit und Release-Prüfsummen kontrollieren.
- Konfiguration muss vollständig und zum tatsächlichen Rechner/Backupbenutzer passend sein.
- Feste aktive Pfade `engine/`, `bin/`, `config/`, `installation.json`, `acceptance.json`; keine veränderbare Symlinkkette zum privilegierten Helfer.
- Der feste Benutzereinstieg dispatcht in unveränderlichen Versionscode; nach Erwerb der Engine-Sperre Release-ID und Konfigurationshash erneut prüfen.
- Wartungsmarker und native flock-Verwaltung schützen gegen gleichzeitige Engine-/Aktivierungsprozesse. Bei Updates wird die Sperre des bisher aktiven Zustandsverzeichnisses verwendet.
- Vorhandene Snapshot-Sitzungen/Helperoperationen verhindern Aktivierung; keine gewaltsame Bereinigung.
- Änderungen im Schutz eines Transaktionsverzeichnisses; bisheriger Code und Konfiguration bleiben als Rückfallbestand erhalten. Kontrollierte Fehler stellen die bisherigen Dateien und die eigene sudo-Regel wieder her.
- Unbekannte aktive Installationen oder fremde sudo-Dateien nicht unbesehen überschreiben.
- Freigaben werden nach jeder Aktivierung zurückgesetzt. Expliziter Rückwechsel auf eine vorhandene Version ist möglich, erfordert aber erneute Abnahme.
- Keine bestehende Automatik deaktivieren und keine Archive ändern.

## 3. Native Privilegiengrenze

- Ein kleines natives Gateway akzeptiert ausschließlich `probe`, `recover`, `begin`, `end`, Run-Token, positive Agent-PID und Konfigurations-SHA256.
- Das Gateway startet ausschließlich das feste rootgeschützte APFS-Shellskript mit vollständig neuem, minimalem Environment.
- Keine freie Root-Shell, kein frei wählbares Skript und kein benutzerveränderbares Python/Homebrew-Programm unter root.
- Die eigene sudoers-Regel erlaubt nur dieses Gateway für den konfigurierten Benutzer, mit NOSETENV. Die Argumentprüfung liegt im Gateway; keine unsicheren Shell-Wildcards und keine Abhängigkeit von neueren sudo-RegEx-Funktionen.
- Der APFS-Helfer kontrolliert erneut Konfigurationshash, Rechner, Benutzer, Rootschutz und Volumes. Während Wartung kein neuer Snapshotlauf.
- Konfigurationsänderungen zwischen Vorprüfung und Helperaufruf führen zum Abbruch.

## 4. Freigabestufen

1. **Offlineprüfung:** Projektprofil, aktive Installation, Dateimodi, Symlinks, Hashes und vorhandene Freigaben prüfen. Kein SSH, sudo oder Schlüsselbundaufruf.
2. **Verbindungsprüfung:** Bei vollständiger geschützter Installation als Benutzer `--check` ausführen; kein Archiv und kein Docker-Stopp.
3. **Snapshot-Test:** Bei verfügbarer begrenzter Gatewayberechtigung `--dry-run`; keine Archiverstellung. Temporäre Snapshots und Docker-Behandlung sind reale Auswirkungen und müssen in der UI deutlich genannt werden.
4. **Manuelles Backup:** Nur nach bewusst bestätigter Hardware-, Restore- und Alt-Automatik-Prüfung. Ein erfolgreich abgeschlossener Snapshot-Test derselben Release-ID und Konfiguration muss vorliegen.

Die Abnahme wird rootgeschützt und an Konfigurationshash sowie Release-ID gebunden. Ihre manuellen Flags sind eine Administratorbestätigung und kein kryptografischer Beweis für Hardware-/Restoretests. Benutzerstatusdateien sind durch den Benutzer veränderbar und müssen bei dieser Entscheidung persönlich geprüft werden.

Die echten Engine-CLI-Modi erzwingen dieselben Stufen, unabhängig von der grafischen App. Entwicklungspfade sind für operative Aufrufe gesperrt. Validierung und Simulation bleiben im Projekt möglich.

## 5. Native App

- Neue Ansicht **Einrichtung** mit Voraussetzungen, aktiver Version, offenen Gründen und Abnahmestufen.
- Verbindung, Snapshot-Test und echtes Backup als getrennte Aktionen mit frisch gelesener Freigabe.
- Reale Aktionen ausschließlich über den festen geschützten Engine-Einstieg und die feste geschützte Konfiguration; keine frei wählbaren Root-/Shell-Kommandos.
- Snapshot-Test und echtes Backup mit konkreter Bestätigung ihrer Auswirkungen.
- Status und Protokolle der aktiven Installation lesen; Simulation bleibt getrennt.
- Keine parallelen Appjobs; kontrollierter Abbruch über SIGTERM, keine automatische Prozessgewalt.
- Keine automatische Paketinstallation, Rechtefreigabe, Migration oder Zeitsteuerung.

## 6. Offene Betriebsinformationen

Beide Repository-IDs und der unabhängige Guard-Nachweis sind aus den gelieferten Dateien weiterhin nicht belegbar. Blackpearls tatsächlicher Schlüsselpfad bleibt offen. Der bekannte Schlüsselpfad für Merlin wird unverändert referenziert, nicht kopiert.

Diese Angaben werden als konkrete Blocker angezeigt. Für eine Inbetriebnahme müssen zusätzlich tatsächliches APFS-/TCC-Verhalten, Docker-Wiederherstellung, Restore und parallele bisherige Backupsteuerung geprüft werden. Keine automatische SSH-/Repositoryabfrage wird allein zum Füllen unbekannter Werte ausgeführt.

## 7. Tests und Abnahme der Entwicklung

- Bestehende Engine-/Swift-Tests weiterführen.
- Manipulierte/fehlende Dateien, falsche Besitzer/Modes, Symlinks, Wartung, fehlende Programme, unsichere Schlüsselrechte und veraltete Abnahmen ablehnen.
- Native Argumentprüfung, sauberes Exec-Environment und flock-Vererbung in isolierten Standardbenutzertests prüfen.
- Root-Aktivierungskontrollfluss ausschließlich anhand einer temporären Kopie mit simulierten Systemwerkzeugen testen: Erfolg, Konfigurations-/Hashfehler, aktive Snapshots, unbekannte Installation, Rollback und passende/unpassende Abnahme.
- Tatsächlich erzeugte Testpakete auf reinen Versionspayload, Root-Dateibesitzer, fehlende Installationsskripte und korrekten Prüfreport kontrollieren.
- Nur synthetische temporäre Borg-Repositorys für optionale Datenprüfungen; keine produktiven Backups, Snapshots, Dockerstopps, Testmails oder Installationen.
- Shellsyntax, Python-Kompilierbarkeit, Swift-Build, Appsignatur und unveränderte Referenzprüfsummen prüfen.

Die Entwicklungsabnahme ist von der ausdrücklich noch ausstehenden produktiven Hardware-/Betriebsabnahme zu unterscheiden.
