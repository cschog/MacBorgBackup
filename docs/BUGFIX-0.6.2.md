# V0.6.2 – Merlin Volume-Erkennung und sichere Wiederaufnahme

Stand: 05.12.2026. App/Paket 0.6.2, Engine 1.0.1-spec06.

## Fehlerursache und Vergleich

Die aktive geschützte Version ist 0.6.1-dc529b7d99a7. Ihr volumes.py entspricht dem Projektstand V0.6.1. host.json, includes.txt und excludes.txt stimmen bytegenau zwischen Projekt und geschützter Konfiguration überein. Kein Profilfehler.

Die reale Ausgabe von `diskutil info -plist /System/Volumes/Data` enthält MountPoint=/System/Volumes/Data, Internal=true, FilesystemType=apfs und Locked=false, aber keinen Schlüssel Mounted. Dasselbe gilt für Merlin_Daten. Python interpretierte den fehlenden Schlüssel als false; der Root-Helper verlangte ebenfalls Mounted=true. So wurde das vorhandene Volume vor der UUID-/Identitätsprüfung abgelehnt. Das produktive Protokoll bestätigt den Abbruch mit Exit 2/deferred.

`diskutil apfs list -plist` bestätigt disk3s1 mit Roles=[Data] und UUID DD10EE47-99DC-44B3-8F2E-1CEE9773EF48; disk3s7 mit Roles=[] und UUID 6C0E8074-C8FE-4169-B5C6-E8DD70331334. Die Rolle ist zur Diagnose nützlich, für die bestehende Identitätsstrategie ist keine zusätzliche list-Abfrage erforderlich. Device-Nummern und Anzeigenamen sind keine Identitäten.

## Änderung

Engine und unabhängig prüfender geschützter Snapshot-Helper akzeptieren bei fehlendem Mounted ausschließlich den exakten konfigurierten MountPoint. Ein ausdrücklich falscher Mounted-Wert wird weiterhin abgelehnt. Locked=true wird abgelehnt. APFS, gültige Gerätekennung, doppelte Geräte und Internal beim System-Datenvolume werden weiterhin geprüft. Zusätzliche Volumes benötigen weiterhin die exakt passende UUID (Groß-/Kleinschreibung normalisiert).

`identity: system-data`, `uuid: null` ist beabsichtigt: kanonischer System-Mountpoint /System/Volumes/Data plus Internal und APFS. Die UUID wird dabei nicht festgeschrieben. Ein Zusatzvolume mit identity=uuid benötigt eine konfigurierte UUID; kein Rückfall auf Name, Mountpoint allein oder Containerzugehörigkeit.

Fehler nennen jetzt MountPoint-Soll/Ist und Mounted, Locked, UUID-Soll/Ist oder den diskutil-Exitcode samt begrenztem stderr. Der Agent protokolliert diese konkrete Ausnahme im bestehenden Abschlussstatus. Pflichtvolume-Fehler bleiben kontrollierte Abbrüche mit Exit 2/deferred.

Die ursprüngliche Legacy-Datei wurde nicht verändert. Ihr SHA256 beim Review: `8b594d722d1fef91cb6389c4e8d161bf655cb61ac9b0cfb70878b7f18039a601`. Der bereits vorhandene Schutz in pause_legacy erhält die erste Zustandsaufnahme; ein neuer Regressionstest prüft zwei Aufrufe und bytegenaue Erhaltung.

## Sichere Wiederaufnahme auf Merlin

1. Paket und `.sha256` im releases-Verzeichnis vergleichen (`shasum -a 256 <Paket>`). Der zugehörige `.review.json` benennt Release-ID, Hash und Engine-Version. Das lokale Paket ist unsigniert.
2. Die bestehende Datei `/Users/chris/Library/MacBorgBackup/legacy-before-commissioning.json` erhalten. Nicht löschen oder durch eine neue Inventur ersetzen. Alte Dienste bleiben zunächst pausiert.
3. `releases/Start-Merlin-Manual.command` erneut öffnen. Die Paket-/Profilprüfungen laufen erneut. PAUSIEREN ist wiederholbar und erhält den ursprünglichen Zustand. INSTALLIEREN installiert und aktiviert bewusst V0.6.2; eine alte Backupfreigabe wird zurückgesetzt.
4. Zunächst nur die automatische Verbindungsprüfung durchlaufen lassen. Bei einer Abweichung stoppen und das konkrete Protokoll prüfen. Sie erstellt kein Archiv.
5. SNAPSHOT erst nach bewusster Zustimmung: erstellt reale Snapshots, kann Docker kurz stoppen, erstellt kein Borg-Archiv. Danach Restorevergleich und Protokolle persönlich prüfen.
6. FREIGEBEN und insbesondere BACKUP nur mit ausdrücklicher Freigabe. Für einen reinen Verbindungstest bei der SNAPSHOT-Abfrage abbrechen. Die neue tägliche Automatik bleibt deaktiviert; nichts registrieren oder fortsetzen.

Ein erneuter Fehler lässt die bisherigen Dienste pausiert und überschreibt die ursprüngliche Zustandsdatei nicht. Keine Sperren, Archive oder Wiederherstellungszustände zur Umgehung einer Prüfung löschen.

## Rückfall

Nach Ende aller neuen Läufe und vollständigem Snapshot-Cleanup die ursprüngliche Legacy-Zustandsdatei lesen. Nur die dort zuvor aktivierten/geladenen Dienste bewusst wiederherstellen. Die konkreten Benutzer-Agent-Befehle stehen in [MERLIN-FIRST-BACKUP.md](MERLIN-FIRST-BACKUP.md), Abschnitt „Alte Automatik bei bewusstem Rückwechsel“. Eine Wiederfreigabe kann sofort die alte Automatik starten. Systemdienst und Testagent nicht pauschal aktivieren. Neue und alte Automatik dürfen nicht parallel laufen.

## Validierung

Zusätzliche Regressionen decken fehlendes und explizites Mounted, beide Merlin-Volumes, falschen Mountpoint, Locked, Nicht-APFS, externes System-Datenvolume, fehlendes Pflichtvolume, falsche UUID, deutsche Anzeigenamen und das Blackpearl-Systemprofil ab. Der tatsächliche Helper wird mit simulierten Apple-Werkzeugen ebenfalls ohne Mounted sowie mit explizitem Mounted=false geprüft. Bestehende UUID-/Snapshot-/Cleanup- und Freigabeprüfungen bleiben aktiv.

Ein vorhandener Offline-CLI-Test nahm einen Rechner ohne installierte Engine an. Auf Merlin ist inzwischen eine Installation vorhanden; der Test vergleicht den gemeldeten Installationsstatus nun mit der tatsächlichen Belegpräsenz, statt pauschal false zu verlangen.

Die reale Prüfung beschränkte sich auf lesende Volume-/APFS-/Konfigurationsabfragen. Installation, geschützter Snapshot-Test, vollständiger --check mit SSH/Keychain, Backupfreigabe und produktiver Backupstart wurden nicht ausgeführt. Diese verbleiben Teil der bewussten Inbetriebnahme.

Abschluss: 252 Python-Tests einschließlich isoliertem lokalem Borg-Integrationstest bestanden (keine übersprungenen Tests); 88 Swift-Prüfungen bestanden. Vorschau-App gebaut/ad-hoc-signiert. Strict-Paket MacBorgBackup-Merlin-0.6.2-9c3dbd87c31f.pkg ist operational_ready=true; Payload im inaktiven Versionsbaum einschließlich Elternverzeichnissen/Apple-Metadaten geprüft. SHA256: `5b4a0a5804bea92cfd0f41227ff16b51ac3843859b5b4f8d5125e0a2312e39c4`. Separate Datei: MacBorgBackup-Merlin-0.6.2-9c3dbd87c31f.pkg.sha256.


## Nachtrag: Snapshot-Abbruch vom 05.12.2026, 17:07 Uhr (Berlin)

Das aktuelle Hauptprotokoll `7571a8a1b72e4dbfba61d15b60d50836.log` weist mode=--dry-run, release_id=0.6.2-9c3dbd87c31f, exit_code=2 und error="Snapshot recovery failed" aus. Direkt davor steht `Root ownership/protection required: /private/var/run`. Der vorherige Verbindungstest `f210d6932ad444a2a7d0ab9d6aa9f5f7.log` ist getrennt davon zu betrachten.

Die CLI-Argumente werden korrekt als Liste übergeben: Der manuelle Starter ruft den Agenten mit --config <Pfad> --dry-run auf. argparse erkennt --dry-run als Option. Snapshots.call übergibt an sudo/Gateway ausschließlich Aktion, Token, PID und Konfigurationshash; der native Gateway reicht diese vier Argumente unverändert an Bash weiter. "Schritt fehlgeschlagen: --dry-run" stammt aus run_command und zeigt das letzte Argument des fehlgeschlagenen Agentenbefehls, keinen falsch geparsten Einzelschritt.

Auf Merlin ist /private/var/run root:daemon, Modus 775. Das eigene Laufzeitverzeichnis darunter ist 755, die strikte Prüfung aller Eltern scheitert dennoch korrekt am gruppenschreibbaren Elternverzeichnis. Der Fehler tritt bei recover vor Volume-/SSH-/Docker-/Snapshot-Erstellung auf.

Minimaler Fix: gemeinsames Laufzeitverzeichnis in Helper, Python-Antwortprüfung, Scheduler-Recovery-Erkennung und Aktivierer nach /private/var/MacBorgBackup verschoben. /private und /private/var sind root:wheel 755. Die strikte Eigentümer-/Schreibschutzprüfung bleibt unverändert. Vor mkdir wird der neue Elternpfad geprüft. Alte session-/operation-Journale (einschließlich Symlinks) blockieren Helper und Aktivierung; sie werden weder migriert noch gelöscht. Auf diesem Rechner war das alte Laufzeitverzeichnis leer. Keine Systemrechte wurden geändert.

Validierung: 15 Helper-Tests mit simulierten Apple-Werkzeugen, 49 Deployment-/Gateway-Tests mit synthetischen Installationen sowie zwei gezielte Engine-Tests (--dry-run und nicht mutierendes --check). Neue Regressionen prüfen den unveränderten Vertrauenscheck des neuen Elternpfads, die übereinstimmenden Laufzeitpfade, das Blockieren alter Journale und die exakte Python-/Swift-Argumentweitergabe. Shell-Syntaxprüfung bestanden. Kein produktiver Snapshot-Dry-Run, kein echter Borg-Lauf, kein Docker-/Dienststart, keine Installation oder Aktivierung ausgeführt.

Bereitgestelltes inertes Merlin-Paket: MacBorgBackup-Merlin-0.6.2-532e49a67313.pkg. SHA256: `1c7d52af323ae629e3558fdfaef176c06bbccf5364e70eb738d0072f0d93d981`. Review operational_ready=true; Paket-, Review-, Descriptor- und Launcher-Prüfsummen stimmen überein. Das vorhandene manuelle Startskript verweist über den Descriptor auf dieses Paket. Die aktive Installation bleibt unverändert; ein echter Snapshot-Test ist damit noch nicht bestätigt. Beim späteren manuellen Verfahren bleiben SNAPSHOT, FREIGEBEN und BACKUP separate bewusste Schritte; für reine Prüfung vor FREIGEBEN abbrechen.


### Nach ausdrücklicher Freigabe installiert

Das korrigierte Paket 0.6.2-532e49a67313 wurde nach erneuter SHA256-Prüfung mit dem macOS-Installer installiert und über den geschützten versionsgebundenen Aktivierer aktiviert. Der erste Installer-Versuch konnte den Paketpfad im Dokumente-Verzeichnis nicht öffnen; die erfolgreiche Installation verwendete eine bytegleiche, erneut hashgeprüfte temporäre Kopie. Offline-Prüfung danach: release_id=0.6.2-532e49a67313, integrity=true, can_check=true, can_dry_run=true, can_backup=false. Der aktive Helper verwendet /private/var/MacBorgBackup; schedule.enabled bleibt false. Keine Dienste, Backupfreigabe, Verbindungstests oder produktiven Snapshot-Tests gestartet.


### Erneuter Abbruch: zweite Projektkopie aktiviert altes Paket

Das Protokoll be5af28ca5154e3e9af477d1537e7d90.log vom 05.12.2026 17:23 (Berlin) nennt erneut 0.6.2-9c3dbd87c31f und dieselbe /private/var/run-Ablehnung. /var/log/install.log belegt um 17:21 die erneute Installation des alten Pakets aus /Volumes/Merlin_Daten/Chris_Daten/Projects/MacBorgBackup/releases. Dieser zweite Projektordner hatte weiterhin den alten manuellen Paketdescriptor; zuvor war nur die Arbeitskopie unter /Users/chris/Documents/ChatGPT/MacBook-Backup aktualisiert worden.

Die vier geänderten Engine-/Aktiviererdateien wurden nach Diff-Prüfung auch im tatsächlich verwendeten Projekt aktualisiert; hinzu kamen die zwei betroffenen Tests, dieser Bericht, das korrigierte Paket mit SHA256 und Review sowie zuletzt dessen Descriptor. Die drei Merlin-Profildateien waren bytegleich. Vorherige Dateien gesichert unter /private/tmp/merlin-project-before-l7wplspi. Der Starter selbst blieb bytegleich.

15 simulierte Helper-Tests aus dem tatsächlich verwendeten Projekt bestanden. Alle SHA256SUMS der bereits installierten korrigierten Version bestanden. Danach geschützte Version 0.6.2-532e49a67313 erneut aktiviert. Abschließend package_for und inspect_installation aus dem tatsächlich verwendeten Projekt geprüft: aktive Release-ID und Starterauswahl stimmen auf 0.6.2-532e49a67313 überein; integrity=true, can_dry_run=true, can_backup=false. schedule.enabled=false; alle drei Legacy-Dienste weiterhin disabled. Kein produktiver Snapshot-Test und kein Dienststart ausgeführt.


### SnapshotName statt Name: Abbruch um 17:28 Uhr

Der Dry-Run 2c0d686aef2f49e1be58e015e7248a56 verwendet korrekt 0.6.2-532e49a67313. tmutil erstellte den Snapshot 2026-12-05-172844. Danach scheiterte plutil an Snapshots.0.Name. Eine ausschließlich lesende reale diskutil-Snapshotabfrage zeigt SnapshotName, SnapshotUUID und SnapshotXID. Der vorherige simulierte Test verwendete irrtümlich Name und konnte diesen Fehler nicht entdecken.

Der Helper liest jetzt SnapshotName. Ein fehlender Schlüssel führt über fail zu Exit 2 statt einem irreführenden Exit 1. Exakte Namensprüfung bleibt bestehen; weder ein anderer Snapshot noch ein Eintrag mit lediglich Name wird akzeptiert. Die Fake-Ausgabe verwendet nun die tatsächlichen Schlüssel. 17 Helper-Tests einschließlich fehlendem SnapshotName und falschem Snapshotnamen sowie zwei gezielte simulierte Engine-Tests bestanden. Shell-Syntaxprüfung bestanden.

Das Fehlerprotokoll zeigt Docker-Wiederanlauf und gestartete Container; keine Cleanup-Warnung. Das Laufzeitverzeichnis war anschließend leer, docker-recovery.json nicht vorhanden. Borg create wurde nicht erreicht; kein Backup-Archiv erstellt. Der vom Benutzer erzeugte APFS-Snapshot wurde nicht gelöscht.

Korrigiertes Paket: MacBorgBackup-Merlin-0.6.2-9dc9b054970c.pkg, SHA256 70c00f73ef6ca39db04ef4072c6a0f4219f17ae8373be8c1f6e5f399f346f9e3. Installation/Aktivierung erfolgt im Rahmen der bestehenden Freigabe; kein zusätzlicher produktiver Snapshot-Test und kein Dienststart durch den Agenten.
