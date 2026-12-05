# MacBorgBackup – Spec 02

## Gemeinsame Nachsicherung, Berichte und erste native App

Stand: 02.12.2026. Vom Nutzer zur Ausarbeitung und unmittelbaren Umsetzung freigegeben. Diese Spezifikation erweitert Spec 01; deren Schutz der Produktivsysteme und Privilegientrennung gelten weiter.

## Ziel

Eine startbare native macOS-App in Swift/SwiftUI macht den Entwicklungsstand sichtbar. Parallel werden Cloud-Nachsicherung und lokaler Mailversand der bestehenden Implementierungen vereinheitlicht und in die gemeinsame Engine integriert.

Die erste App darf gefahrlos ausprobiert werden. Sie bietet deshalb Simulationen mit Beispieldaten, lokale Konfigurationsprüfung und getrennte Anzeige vorhandener echter Engine-Statusdaten. Sie bietet keinen produktiven Backupstart und keine Installation an.

## 1. Native Vorschau

- Native ARM64-App, gebaut mit dem vorhandenen Xcode/Swift, Mindestplattform macOS 14.
- SwiftUI-Fenster und Menüleistensymbol; keine Weboberfläche und kein eingebetteter Browser.
- Übersicht mit Rechnerauswahl, Testlaufstatus, Quellenübersicht und klarer Vorschaukennzeichnung.
- Ansichten für Konfiguration und Simulationsprotokolle.
- Startbare Erfolg-, Cloud-Warnungs- und Verbindungsfehler-Simulationen sowie Abbruch.
- Simulator als separater Engine-Einstieg, ohne Aufruf von Borg, SSH, Schlüsselbund, Docker, APFS oder SMTP.
- Simulationsdaten ausschließlich unter `app/PreviewData/` im Projekt. Kennzeichnung `simulation=true` und `mode=simulation`.
- Echte Statusdaten werden ausschließlich lesend aus dem gewählten Profil übernommen und getrennt dargestellt.
- Lokale Strukturprüfung über denselben Python-Validator; offene Betriebsparameter sichtbar machen.
- Gebaute `.app` unter `releases/`, reproduzierbares Buildskript, in Xcode zu öffnendes Swift-Package.

## 2. Gemeinsame Cloud-Nachsicherung

- Auswertung abgeschlossener Hauptprotokolle, bevorzugt strukturierte Borg-JSON-Logmeldungen.
- Nur passende `read`-/`open`-Fehler mit Errno 60/11 in ausdrücklich zugelassenen Cloud-/Dokumentbereichen.
- Rückübersetzung tatsächlicher Snapshotquellen in konfigurierte Live-Pfade; zusätzlich auf konfigurierte Sicherungsquellen begrenzen.
- Keine Verzeichnisse, Symlinks, Pfadtraversierung oder stillschweigende Erweiterung des Sicherungsumfangs.
- Größenlimit je Datei und insgesamt aus der Konfiguration.
- SHA256 vor der Ergänzung, aus gezieltem `borg extract --stdout` und erneut aus der Live-Datei vergleichen; Live-Identität während der Prüfung beachten.
- Streaming-Verifikation mit Ausgabegrenze, Zeitlimit und kontrollierter Prozessbereinigung.
- Ergänzungsarchiv `<Hauptarchiv>-live`; Hauptarchiv muss in der Repositoryliste existieren. Vorhandenes Ergänzungsarchiv nicht überschreiben.
- Automatische Ergänzung nur nach echtem Hauptbackup mit Warnstatus 1 und expliziter Aktivierung.
- Eigene Protokolldatei und strukturierter Ergebnisblock. Unaufgelöste Warnungen bleiben sichtbar.
- Erfolgreiche Ergänzung darf den Warnstatus des Hauptbackups niemals zu Erfolg umwandeln.

## 3. Gemeinsame Berichte und Outbox

- Deutscher gemeinsamer Bericht über Hauptarchiv, Nachsicherung, SHA256, Zeiten, Warnungen und Cleanup.
- Bestehendes lokales msmtp-Verfahren verwenden; Account/Adressen aus Konfiguration, keine SMTP-Geheimnisse im Projekt.
- Bericht erst nach der Bereinigung erzeugen. Haupt-, Sicherungs- und Versandstatus unterscheidbar halten.
- Dauerhafte Outbox mit atomarer Erzeugung und eigener flock-Sperre gegen parallelen Versand.
- Wartende Nachrichten bei einem späteren echten Lauf oder explizitem Flush erneut versuchen; Empfänger und Account bleiben an den ursprünglichen Bericht gebunden.
- Stabile Message-ID und Versandbelege verhindern reguläre doppelte Einreihung. Ein Prozessabbruch exakt zwischen SMTP-Annahme und lokalem Beleg bleibt grundsätzlich ein At-least-once-Fenster.
- Vorschau darf keinen Mailversand auslösen. Keine automatische Mail bei Check, Dry-Run oder Simulation.

## 4. Eigene Konfiguration

- Konfigurationsbackup als Benutzer vor den Snapshots automatisch ausführbar.
- Nur Enginequellen, Schema, ausgewählte `host.json`, Includes und Excludes archivieren; keine privaten Schlüssel, Passwörter oder fremden Profile.
- Ziel `~/.config/MacBorgBackup/config.tar.gz`, damit es in beiden bisherigen Sicherungsumfängen enthalten ist.
- Temporäres Archiv prüfen und atomar ersetzen.

## 5. Kompatibilität und Schutzgrenzen

Die neue Engine akzeptiert bisherige Konfigurationen der Version 1; Statusversion 1 bleibt additiv erweitert nutzbar. Ältere strikte Konfigurationsvalidatoren lehnen neue Schlüssel ausdrücklich ab. Neue Statusfelder sind additive Erweiterungen. Das optionale Konfigurationsobjekt `config_backup.enabled` steuert die automatische Sicherung. `mail.enabled` und `fallback.enabled` dürfen nun bewusst aktiviert werden; die lokalen Entwürfe bleiben für diese beiden Funktionen deaktiviert.

Unbekannte Parameter bleiben Fehler. Bestehende Repositorys, Archive, Referenzen, Guards, LaunchAgents, sudoers und Produktivinstallationen werden nicht verändert. Es gibt keine automatische Installation, Migration, Archivlöschung oder Freigabe echter Backupstarts. Die offenen Repository-/SSH-/Guard-Angaben aus Spec 01 werden nicht erfunden.

Vollständige Zeitsteuerung, produktive Swift-/Helper-Anbindung, signierte/notarisierte Verteilung, Updates und Migration bleiben Gegenstand späterer Spezifikationen.

## 6. Abnahme

Die App ist als `.app` startbar, zeigt die Ansichten korrekt an und steuert den separaten Simulator einschließlich Abbruch. Swift-Modell-/Prozessintegration und Engine-Funktionen besitzen automatisierte Tests mit isolierten Daten. Zusätzlich ist ein optionaler Borg-Test auf einem ausschließlich temporären lokalen Testrepository vorgesehen. Sämtliche Shell-/Pythondateien werden syntaktisch geprüft und die Referenzprüfsummen unverändert bestätigt.

Dokumentiert werden Startanleitung, Build, Testergebnisse, Implementierungsumfang, Abweichungen und verbleibende Grenzen. Keine produktiven Testbackups oder Testmails.
