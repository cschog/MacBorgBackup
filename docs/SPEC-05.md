# MacBorgBackup – Spec 05

## Lokaler Konfigurationsassistent und nachvollziehbare Nachweise

Zielversion: App 0.5.0, Engine 1.0.0-spec05. Stand: 02.12.2026.

Die vorherigen Phasen besitzen eine gemeinsame Engine, eine native SwiftUI-App, geschützte Installation und eine tägliche Automatik. Die noch offenen Repository- und Guard-Nachweise müssen direkt bearbeitbar werden. Diese Phase implementiert dafür einen lokalen Assistenten.

### Umfang

- Native Seite „Assistent“ für das ausgewählte Rechnerprofil.
- Bearbeiten der bestehenden Repository-ID und des SSH-Schlüsselpfades. Repository-URL, Rechnername, Benutzer und Sicherungsquellen bleiben in der bestehenden Konfigurationsdatei administrierbar.
- Bestehenden Schlüssel über den macOS-Dateidialog auswählen. Ausschließlich der Pfad wird gespeichert.
- Explizite unabhängige Bestätigung der Repository-ID und des serverseitigen Datenträger-/Repository-Guards mit Quellenverweisen und Server-Datenträger-UUID.
- Auf ausdrücklichen Aufruf lokale Borg-Sicherheitshistorie des passenden angemeldeten Benutzers nach exakt passender Repository-URL durchsuchen. Hinweise sind unbestätigt und ändern weder Profilinhalte noch Freigaben.
- Geführte nächste Schritte für Paketbau, Installation, Hardwareprüfung, Wiederherstellungsprüfung und Ablösung bisheriger Automatik.

### Sicherheits- und Konsistenzanforderungen

Der Assistent arbeitet ausschließlich als Standardbenutzer mit direkt unter `config/<Rechner>/host.json` liegenden Projektprofilen. Er darf keine aktive Installation ändern und keine Netzverbindung, Schlüsselbundabfrage oder Backupoperation auslösen. Keine privaten Schlüsselinhalte lesen; keine Suche in fremden Benutzerprofilen.

Symlinks, fremde Eigentümer, durch andere Benutzer beschreibbare Profilverzeichnisse, unbekannte Eingabefelder und ungültige Bestätigungen werden abgelehnt. Vollständige Konfiguration einschließlich Include-/Exclude-Regeln vor jedem Speichern prüfen. Fehler lassen das Original unverändert. Revision über alle drei Profildateien, exklusive Profilsperre und atomarer Austausch von `host.json` verhindern veraltete Änderungen durch kooperierende Werkzeuge. Ein paralleler Paketbau muss eine konsistente Momentaufnahme verwenden oder abbrechen.

`verification` ist ein optionaler, strikt validierter Konfigurationsblock. Bestehende manuell geprüfte Profile bleiben kompatibel. Ein im Assistenten gespeichertes Profil erhält den Block; `guard_verified` muss zu seinen Bestätigungen passen. Bestätigung erfordert ID und Quellenverweis; Guard-Bestätigung zusätzlich einen eigenen Quellenverweis und eine gültige Server-UUID. Referenzen enthalten keine Geheimnisse. Sie dokumentieren die Erklärung des Benutzers und sind kein automatischer Beweis der Serverkonfiguration.

Die App benötigt vor dem Speichern eine konkrete Bestätigung. Sie bewahrt fehlerhafte Eingaben zur Korrektur. Das Übernehmen eines lokalen Hinweises oder Bearbeiten der ID entfernt vorherige Bestätigungen im Formular. Produktive Backups und Automatik bleiben an die vorhandene geschützte Abnahme gebunden.

### Abnahme

Automatisierte Tests prüfen erfolgreiche Teilprofile, vollständige Nachweise, ungültige Eingaben, Konflikte, Pfad-/Eigentümerschutz, unveränderte Dateien bei Fehlern und rein lesende lokale Hinweise. Native Modelltests führen Laden und Speichern durch die echte Python-Schnittstelle mit Wegwerfprofilen aus. App und beide inaktiven Pakete werden neu gebaut; Referenzdateien bleiben bytegleich.

Hardware- und echte Restore-Abnahme erfolgen später am Zielrechner. Diese Phase erstellt keinen Restore-Nachweis und setzt keine produktiven Abnahmeflags.
