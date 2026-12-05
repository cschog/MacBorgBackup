# Sicherheitsmodell – Merlin Phase 1

Stand 05.12.2026. Die [Architekturkorrektur](MERLIN-PHASE1.md) ersetzt das frühere Modell „Root ausschließlich für einen neu entwickelten APFS-Helfer“ durch den bewährten Merlin-Shell-Ablauf.

Die UI, Statusanbindung und der SSH-Master laufen als konfigurierter Benutzer. Der feste native Gateway startet mit minimaler Umgebung ausschließlich den geschützten installierten Root-Kern. Dieser prüft Benutzer, Rechner, Profilhash und Backupfreigabe. Der Root-Kern orchestriert die originalen Apple-Snapshot-/Mount-Befehle und das Konfigurationsbackup. Borg, Docker, Nachsicherung und Mail werden wie in den Referenzen über `sudo -H -u` als Benutzer ausgeführt. Eine allgemeine sudo-Freigabe für Projektskripte gibt es nicht.

Die bestehende Installationsprüfung schützt Dateien, Profile, Prüfsummen und versionsgebundene Abnahmen. Die native Gateway-Argumentprüfung bleibt erhalten. Pakete enthalten keine automatisch ausgeführten Installationsskripte. Ein Projektpfad kann nicht als operative Konfiguration freigegeben werden.

Passphrasen werden weder protokolliert noch als Argument oder Datei übergeben. Borg verwendet den vorhandenen Benutzer-Schlüsselbund über `BORG_PASSCOMMAND`, den bisherigen SSH-Schlüssel, StrictHostKeyChecking und den ursprünglichen Merlin-ControlSocket. Vor dem Start entfernt der UI-Adapter geerbte Borg-, Python- und Shell-Injektionsvariablen. SSH-/Schlüsselbund-Konfigurationen werden nicht geändert.

Der Adapter hält die bisherige Engine-Sperre bis zum Ende der Shell-Kette. Zusätzlich bleiben die ursprünglichen Benutzer- und Root-mkdir-Sperren erhalten. Der Root-Kern nutzt dieselbe Backup-Sperre wie die alte Merlin-Installation; die neue Anbindung prüft außerdem die bereits vorhandene Ausschlussbedingung für alte Dienste. Alte und neue Automatik dürfen nicht parallel aktiviert werden. Bei fehlgeschlagenem Unmount bleibt die Sperre jetzt erhalten. Es gibt keine automatische Archivlöschung, kein `break-lock` und kein rekursives Entfernen von Snapshot-Mountbäumen.

Die Originalgrenzen werden nicht als gelöst dargestellt: SIGKILL/Stromausfall können mkdir-Sperren, SSH-Sockets, Docker-Zustand oder Mounts zurücklassen. Die frühere Python-Recovery ist im neuen Ablauf nicht aktiv. Nach solchen Fehlern sind Zustand und Protokolle manuell zu prüfen. Ein kontrollierter UI-Abbruch wartet auf das Ende der Shell-Kette und gibt die Sperre nicht vorzeitig frei; er garantiert keinen sofortigen Backupabbruch.

APFS-Mounts bleiben schreibgeschützt. Mehrere Volumes sind nicht gemeinsam atomar. Docker-Stopp und Wiederanlauf stammen aus der Referenz; ein Stopfehler bleibt dort eine ausdrücklich protokollierte Konsistenzwarnung. SHA256-Prüfung gilt für nachgesicherte Dateien beziehungsweise ausdrücklich ausgewählte Restore-Dateien, nicht automatisch für sämtliche Archivdateien. `borg info` bestätigt keine vollständige Inhaltsintegrität.

Mail verwendet die vorhandene Benutzer-Outbox und SMTP-Konfiguration. Der Shell-Agent serialisiert eigene Flush-/Berichtsläufe; eine neue globale Outbox- oder Crash-Recovery-Architektur wird in Phase 1 nicht eingeführt. Ein vorgemerkter Bericht gilt nicht als Zustellnachweis.

Reale Tests, produktive Umschaltung und Automatik bleiben freigabepflichtig. Die Wiederaufnahme des alten regulären Benutzer-Agenten ist separat vorbereitet. Entwicklungspakete ersetzen keine laufende Installation ohne ausdrückliche Freigabe.
