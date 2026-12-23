# GTK-Vorschau für Linux Mint

Start aus dem Repository-Wurzelverzeichnis als normaler Benutzer:

```bash
python3 app/linux/main.py
```

Die lokal verfügbare GTK-3-/PyGObject-Umgebung wird verwendet. Die Vorschau zeigt nur die derzeit benutzbaren Ansichten Übersicht, Einrichtung und Protokolle. Es gibt keine produktive Backup-Freigabe, keinen SSH-Kontakt und keine Automatik.

Borg wird separat benötigt; solange es fehlt, ist der Teststart deaktiviert. Mit einem vorhandenen unterstützten Borg 1.2.x/1.4.x (Kompatibilität mit einem späteren echten Server ist noch nicht geprüft) führt der lokale Test einen echten Dry-Run, Archive-Erstellung, `borg info` und lesenden SHA256-Restore mit **synthetischen Daten** in einem frischen, temporären Repository ohne Verschlüsselung aus. Danach werden nur die temporären Testdaten entfernt. Die private Teststatusdatei und das Hauptprotokoll bleiben unter `$XDG_STATE_HOME/macborgbackup-linux` bzw. `~/.local/state/macborgbackup-linux`. Kein Snapshot wird behauptet und keine bestehenden Repositories werden verwendet.

Alternativ ohne GUI:

```bash
python3 engine/python/macborg-linux-test.py --check
python3 engine/python/macborg-linux-test.py
```

Mock-Regressionen (kein Borg nötig):

```bash
python3 -m unittest discover -s tests -p test_linux_live.py -v
python3 -m unittest discover -s tests -p test_result.py -v
```

Noch offen: realer Borg-Test auf Frodo, Linux-Profil, verschlüsseltes produktives Legolas-Repository mit eigener ID und SSH-Absicherung, Sicherung der Home- und Systemkonfiguration, Mail, Zeitplan, GUI-Ausbau sowie DEB-Installation. macOS-Dateien bleiben unverändert.

Auf der Übersicht kann ein privates **Systeminventar** erstellt werden. Erfasst werden APT-/dpkg-Paketlisten, Flatpak-Apps, systemd-Dienst-/Timerzustände, Datenträger und grundlegende Hostinformationen. Das Inventar ist lokal unter `~/.local/state/macborgbackup-linux/recovery-inventory.json` (bzw. XDG_STATE_HOME) gespeichert; Modus 0600. Nicht erreichbare Datenquellen werden als unvollständig markiert. Es enthält keine gesicherten Konfigurationsdateien und ist kein Wiederherstellungsskript. Die Inventardaten werden erst in einem später eingerichteten verschlüsselten Backup mitgesichert.

## Legolas-Verbindung und Home-Dry-Run

Die Ansicht **Legolas** verwendet das private, Git-ignorierte Profil `config/Frodo/host.json` mit einer separaten `known_hosts`-Datei. Das Profil enthält Home-Pfad, eindeutige Repository-ID, Verschlüsselungsmodus, dedizierten SSH-Schlüsselpfad und den unabhängig bestätigten Hostkey-Fingerabdruck. SSH verwendet nur diesen gepinnten Hostkey, BatchMode und strikte Prüfung; die Borg-Passphrase wird bei jedem Aufruf manuell eingegeben und ausschließlich über einen kurzlebigen Dateideskriptor an Borg übergeben. Weder Passphrase noch Schlüsselbytes werden versioniert.

1. Verbindung prüfen. Nur die erwartete Repository-ID, Lage und Verschlüsselung werden akzeptiert.
2. Home-Dry-Run starten. Live, kein Snapshot, kein Archiv, keine Löschvorgänge. Der aktuelle Entwurf umfasst ausschließlich das Benutzerverzeichnis, nicht die tatsächlichen Systemkonfigurationsdateien. Cache, Papierkorb, lokaler App-Zustand, Recovery-Schlüsselkopie und dedizierter Borg-SSH-Schlüssel sind explizite Ausschlüsse. Diagnostik und Exit-Code werden privat protokolliert.
3. Produktive Backups, Zeitplan, Mail und rootgeschützte Systemkonfiguration bleiben gesperrt.

Terminal-Alternative (Passphrase verdeckt eingeben):

```bash
python3 engine/python/macborg-linux-remote.py --check
python3 engine/python/macborg-linux-remote.py --dry-run
```

Die Remote-Prüfungen sind automatisiert mit simuliertem Borg, falscher Repository-ID, falscher Verschlüsselung, verändertem Hostkey, unveränderten Warnungen und FD-Übergabe getestet. Echte Verbindung aus dem normalen Desktop prüfen; die Skriptausführung im Netzwerk-Sandboxprozess kann Legolas nicht erreichen.

### Optionale lokale Borg-Passphrase

Auf der Ansicht **Legolas** kann der Benutzer „Passphrase hinterlegen“ wählen. Erst nach erfolgreicher Repository-Prüfung wird auf ausdrückliche Auswahl die Passphrase in `~/.config/macborgbackup-linux/secrets/borg-passphrase` gespeichert. Verzeichnis 0700, Datei 0600, keine Symlinks/Hardlinks. Die Datei enthält Klartext; sie schützt nur gegen andere normale Benutzer, nicht gegen Prozesse des eigenen Kontos, root oder einen offline zugänglichen Datenträger. Ein gespeichertes Passwort wird automatisch verwendet; „Entfernen“ löscht nur die lokale Datei. Die CLI unterstützt `--ask-passphrase` für eine einmalige manuelle Eingabe. Übertragung an Borg weiterhin über FD statt Klartext-Umgebungsvariable/Argument. Der gesamte Secret-Ordner ist ein obligatorischer Backup-Ausschluss, auch für ältere Profile. Die App speichert die Passphrase weder im Git-Projekt noch im Status/Protokoll. Passwortmanager/Offline-Recovery-Kopie bleiben weiterhin erforderlich.

## Erster manueller Home-Backup-Lauf

In **Legolas** zunächst aktuellen Dry-Run ausführen (der neue Nachweis bindet Profil-Hash und Repository-ID und gilt maximal 24 Stunden). Dann **Manuelles Backup starten** und den Dialog ausdrücklich bestätigen. Das erzeugt ein echtes verschlüsseltes `Frodo-...`-Archiv, kein Testarchiv. Vor jedem Start wird das Repository erneut geprüft. Das Systeminventar und eine eindeutige UTF-8-Restore-Markierung werden unter `~/.config/macborgbackup-linux/inventory/` mit in das Home-Archiv aufgenommen. `borg info` bestätigt Archiv/ID; die Markierung wird lesend aus genau diesem Archiv extrahiert und mit dem vorhandenen SHA256-Verifikationscode geprüft. Ein Borg-Warnstatus wird durch den Restore nicht auf OK hochgestuft. Das zuletzt abgeschlossene Backup bleibt separat als `last-backup.json` im privaten Statusordner erhalten. Es gibt keine automatische Archivbereinigung, keinen Snapshot, noch keine Sicherung von /etc oder anderen Systemdaten außerhalb Home und keine automatische Ausführung. Die langfristige Freigabe des Systems bleibt separat.

### OneDrive

Beim manuellen Backup wird eine konsistente Kopie der lokalen OneDrive-Synchronisationsdatenbank erstellt, sofern sie vorhanden und nicht ausdrücklich ausgeschlossen ist. Nach SQLite-Integritätsprüfung werden die veränderlichen Datenbank-/Journaldateien durch diese Kopie im verschlüsselten Archiv ersetzt. Die Kopie wird zusätzlich mit SHA256 aus dem Archiv verifiziert. Die synchronisierten Benutzerdateien bleiben im bisherigen Home-Sicherungsumfang. Kein automatischer Resync. Auf Frodo wird der laufende Benutzerdienst `onedrive.service` für die Kopie kurz kontrolliert gestoppt und im finally-Block wieder gestartet; vor dem Stoppen wird ein einmaliger 5-Minuten-Notfalltimer eingerichtet. Ein zuvor inaktiver Dienst wird nicht gestartet. Ein neuer Dry-Run ist wegen der geänderten Sicherungspolicy notwendig. Nach einer Wiederherstellung sind die Datenbankkopie im Inventar und der tatsächliche Synchronisationszustand vor dem Start des OneDrive-Clients separat zu beurteilen.

## Installierbare Linux-Version 0.8.0 (aktueller Stand)

Die obigen Abschnitte dokumentieren die Entwicklungsschritte. Inzwischen sind echtes verschlüsseltes Home-Backup, OneDrive-Kopie, Restore-Stichprobe, Automatik und E-Mail-Relay auf Frodo implementiert. Die Testmail wurde empfangen. Das Linux-Paket verwendet eine eigene Version; macOS bleibt unverändert.

Aus dem Projektverzeichnis (als chris):

```bash
python3 installer/linux/build-deb.py
sudo apt install ./releases/macborgbackup-linux_0.8.0_all.deb
macborgbackup-migrate --from-project "$PWD"
macborgbackup-automatic --status
```

Vor der Migration Vorschau schließen und laufende Backups beenden lassen. Migration ausschließlich als normaler Benutzer. Das installierte Programm liegt unter /usr/lib/macborgbackup, das Profil mitsamt bekanntem Hostkey unter ~/.config/macborgbackup-linux, Status, Freigaben und Secrets bleiben am bisherigen Ort. Die Migration akzeptiert nur unveränderte bzw. bereits migrierte Systemd-Units, stoppt bei Bedarf den Timer kurz und erhält dessen bisherigen Aktivierungszustand. Sie aktiviert keine zuvor inaktive Automatik. Das DEB enthält keine persönlichen Profile oder Geheimnisse, startet keine Backups und enthält keine Maintainer-Skripte. Start im Mint-Menü über MacBorgBackup oder im Terminal über macborgbackup. Der 06:00-Termin wird bei ausgeschaltetem Rechner nach Benutzeranmeldung nachgeholt, sofern Netzbetrieb bestätigt ist.

Das Borg-Backup bleibt eine Home-Live-Sicherung, kein vollständiges Systemabbild. Zur Wiederherstellung des Betriebssystems dient das separat erstellte Rescuezilla-Abbild. Keine automatische Retention.
