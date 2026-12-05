# MacBorgBackup – Architekturkorrektur und Begrenzung des Entwicklungsumfangs

## Zielsetzung

Die vorhandene neue Benutzeroberfläche von MacBorgBackup bleibt erhalten.

Es soll einen gemeinsamen Backup-Kern für Merlin und Blackpearl geben. Dieser ist jedoch nicht neu zu entwickeln, sondern unmittelbar aus den vorhandenen und bereits erfolgreich eingesetzten Originalskripten abzuleiten.

Die bisherige Neuentwicklung der Backup-Engine wird nicht weiterverfolgt, soweit sie bereits funktionierende Originalfunktionen ersetzt.

## Verbindliche technische Grundlage

Das am 01.12.2026 erfolgreich getestete Merlin-Snapshot-Backup und der erfolgreiche reguläre Lauf vom 02.12.2026 bilden die technische Referenz.

Die vorhandenen Blackpearl-Skripte dienen als ergänzende Referenz.

Die Originalskripte im Verzeichnis `reference` sind unverändert zu erhalten.

## Vorgehensweise

1. Den gemeinsamen Backup-Kern direkt aus den funktionierenden Merlin-Skripten ableiten.
2. Rechnerabhängige Konstanten durch Konfigurationsparameter ersetzen.
3. Notwendige Besonderheiten von Blackpearl ergänzen.
4. Docker-Behandlung und weitere optionale Funktionen über Rechnerprofile aktivierbar machen.
5. Die vorhandene Benutzeroberfläche über eine schlanke Schnittstelle mit diesem Kern verbinden.
6. Den vorhandenen Installer entsprechend anpassen.

## Verbindliche Einschränkungen

- Keine erneute Entwicklung der APFS-Snapshot-Technik.
- Keine unnötige Portierung funktionierender Shell-Skripte nach Python.
- Keine neuen Systemprüfungen ohne konkret nachgewiesene Notwendigkeit.
- Keine Änderung funktionierender Borg-Parameter ohne Begründung.
- Keine Änderung der bestehenden Repository-Struktur.
- Keine Änderung bestehender SSH-Zugänge und Schlüsselbund-Konfigurationen ohne Notwendigkeit.
- Keine Reduzierung des bisherigen Funktionsumfangs.
- Keine unaufgeforderten Architekturänderungen.
- Keine Erweiterung des Projektumfangs.

Bereits vorhandene sinnvolle Verbesserungen dürfen übernommen werden, sofern sie die bewährte Backup-Technik nicht unnötig verändern.

## Funktionsumfang

Der gemeinsame Kern muss sämtliche bisherigen produktiven Funktionen unterstützen:

- Repository-Erreichbarkeit und Verfügbarkeitsprüfung
- Konfigurationsbackup
- Optionale Docker-Behandlung
- APFS-Snapshots
- Schreibgeschützte Snapshot-Mounts
- Borg-Ausführung im Benutzerkontext
- Live-Nachsicherung
- SHA256-Verifizierung
- Archivprüfung
- Cleanup und Fehlerbehandlung
- Vollständige Backup-Statistik
- Lokale Protokollierung
- E-Mail-Berichte und Outbox
- Automatische Backup-Ausführung
- Wiederholungslogik
- Rechnerabhängige Sicherungsquellen und Ausschlüsse

## Inbetriebnahme und Abnahme

Die Entwicklung erfolgt getrennt von der produktiven Installation.

Vorhandene funktionierende Backup-Dienste sollen nicht durch experimentelle Entwicklungsstände ersetzt werden.

Die aktuelle Deaktivierung der bisherigen Merlin-Backup-Dienste ist zu prüfen. Die sichere Wiederaufnahme der bisherigen Backup-Automatik hat Priorität, solange die neue Version noch nicht abgenommen ist.

Tests sind auf die tatsächlichen Änderungen und die notwendigen Integrationsprüfungen zu konzentrieren.

Die Abnahme erfolgt durch einen vollständigen Backup- und Wiederherstellungstest je Rechner.

Produktive Umschaltungen erfolgen ausschließlich nach ausdrücklicher Freigabe.

## Entwicklungsziel

Es geht nicht um die Entwicklung eines neuen Backup-Systems, sondern um die Vereinheitlichung und komfortable Verwaltung zweier vorhandener Backup-Installationen.

Der Umfang der Änderungen am funktionierenden Backup-Code ist so klein wie möglich zu halten.

Abweichungen von den Originalskripten sind einzeln zu dokumentieren und zu begründen.

Bitte zunächst einen kurzen konkreten Umsetzungsplan vorlegen und anschließend die Architekturkorrektur entsprechend umsetzen. Keine weiteren experimentellen Zwischenversionen produktiv installieren.

Wir legen folgende verbindliche Entwicklungs- und Abnahmereihenfolge fest:

**Phase 1 – Merlin**

Zunächst konzentrieren wir uns ausschließlich auf Merlin.

Ausgehend von den nachweislich funktionierenden Originalskripten erstellen wir eine funktionierende Version von MacBorgBackup unter Beibehaltung der neuen Benutzeroberfläche.

Der gemeinsame Backup-Kern soll bereits grundsätzlich konfigurierbar sein. Es sollen aber noch keine spekulativen Anpassungen für Blackpearl entwickelt werden.

Alle bisher auf Merlin funktionierenden Backup-Funktionen müssen erhalten bleiben.

Die Phase ist abgeschlossen, wenn folgende Funktionen unter realen Bedingungen nachgewiesen sind:

- Manueller Backup-Start aus der neuen UI
- Konfigurationsbackup
- Docker-Behandlung
- Snapshot-Erstellung und Mounting beider Volumes
- Vollständiges Borg-Backup
- Live-Nachsicherung und Verifizierung
- Ordnungsgemäßes Cleanup
- Vollständiger E-Mail-Bericht
- Status- und Protokollanzeige in der UI
- Wiederherstellung ausgewählter Dateien aus dem neu erstellten Archiv
- Automatische Backup-Ausführung

Diesen funktionierenden Stand anschließend durch einen Git-Commit und einen eindeutigen Release-Tag sichern.

**Phase 2 – Blackpearl**

Erst nach erfolgreicher Abnahme auf Merlin wird exakt dieser Entwicklungsstand auf Blackpearl installiert und getestet.

Rechnerspezifische Unterschiede sollen möglichst ausschließlich über das Rechnerprofil abgebildet werden.

Notwendige Änderungen am gemeinsamen Kern sind auf das tatsächlich erforderliche Maß zu begrenzen. Keine erneute Architekturänderung und keine separate Engine für Blackpearl.

Nach erfolgreicher Abnahme auf Blackpearl den Entwicklungsstand erneut sichern.

**Phase 3 – Merlin-Regressionstest**

Die auf Blackpearl erfolgreich getestete Version wird anschließend erneut auf Merlin installiert und vollständig geprüft.

Damit stellen wir sicher, dass die für Blackpearl vorgenommenen Anpassungen keine Regressionen auf Merlin verursachen.

Erst nach erfolgreicher Abnahme auf beiden Rechnern wird die gemeinsame stabile Version V1.0 freigegeben.

**Übergeordnete Vorgaben**

- Keine parallele Entwicklung auf beiden Rechnern.
- Keine unnötige Neuentwicklung funktionierender Backup-Technik.
- Keine Erweiterung des Funktionsumfangs während dieser Arbeiten.
- Keine experimentellen Änderungen an produktiven Backup-Diensten.
- Bestehende Repositories, Sicherungsquellen und Archivhistorien erhalten.
- Produktive Umschaltungen nur nach ausdrücklicher Freigabe.
- Funktionierende Zwischenstände müssen jederzeit wiederherstellbar sein.

Die bisherige Architekturkorrektur bleibt gültig. Beginne jetzt ausschließlich mit Phase 1 auf Merlin.