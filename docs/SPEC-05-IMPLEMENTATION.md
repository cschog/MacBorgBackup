# Umsetzung Spec 05

Stand: 02.12.2026. Native App 0.5.0, Engine 1.0.0-spec05.

Die neue SwiftUI-Seite **Assistent** lädt das gewählte lokale Profil, bietet die Repository-ID und den SSH-Schlüsselpfad zur Bearbeitung an und dokumentiert unabhängige Prüfungen. Der macOS-Dateidialog wählt einen bestehenden Schlüsselpfad; Schlüsseldateien werden nicht geöffnet.

`engine/python/macborg-onboarding.py` stellt die JSON-Schnittstelle `read`, `discover` und `save` bereit. Schreibanforderungen kommen begrenzt über stdin, ohne Shellauswertung. `macborg/onboarding.py` prüft Projektgrenzen, Eigentümer, Verzeichnisrechte und Symlinks. Die leere private Datei `.profile.lock` wird auch beim Lesen im Projekt angelegt. Eine eigene Profilsperre serialisiert kooperierende Aufrufe; die Revision umfasst Hostdatei und beide Regeldateien. Erst nach vollständiger Validierung einer temporären Kopie wird die Hostdatei atomar ersetzt und synchronisiert. Die gespeicherte Hostdatei erhält Modus 0600. Veraltete Formulare werden abgelehnt.

Der optionale Schema-Block `verification` enthält `repository_confirmed`, `repository_reference`, `guard_confirmed`, `guard_reference` und `server_volume_uuid`. Die Engine validiert diesen Block bei jedem Laden. Ein allein aus der Historie übernommener Repository-Kandidat bleibt unbestätigt. Die UUID beschreibt das Servermedium; sie ersetzt keine APFS-Quellvolume-UUID.

Die lokale Suche liest ausschließlich begrenzte reguläre `location`-Dateien unter dem eigenen Borg-Sicherheitsverzeichnis und vergleicht die vollständige Repository-URL exakt. Sie führt keine SSH-Konfiguration aus, verwendet keinen Schlüsselbund und stellt keine Netzwerkverbindung her. Für ein Profil eines anderen Benutzers gibt es keine Suche. Vorhandene private Schlüssel bleiben unberührt.

Der Paketbauer prüft die Ausgangsdateien gegen die kopierte Momentaufnahme und validiert diese erneut. Änderungen während der Profilerfassung führen zum Abbruch. Ein später im Assistenten gespeichertes Profil erfordert ein neu gebautes Paket und ausdrückliche Aktivierung. Vorhandene installierte Versionen werden nicht nachträglich verändert.

Die statische PNG-Vorschau stellt Textfelder als Text dar, weil ImageRenderer native editierbare AppKit-Textfelder nicht abbildet. In der laufenden App sind diese Felder native Eingabefelder.

Die Seite erklärt den anschließenden Paketbau und die weiterhin erforderlichen Prüfungen von Verbindung, APFS, Docker, Berechtigungen, Wiederherstellung und bisheriger Automatik. Sie setzt keine Hardware-/Restore-/Legacy-Abnahmeflags. Die Profile Merlin und Blackpearl bleiben bei der Umsetzung unverändert und ihre Automatik bleibt deaktiviert.

## Bewusste Grenzen

Die Quellverweise dokumentieren eine manuelle Prüfung; die Anwendung kann deren Wahrheitsgehalt nicht feststellen. Die lokale Historie beweist keine aktuelle Serveridentität. Eine echte Wiederherstellung und die Abnahme am Zielrechner sind noch offen. Ein universeller Editor für sämtliche JSON-Felder und eine automatische Installation gehören nicht zu dieser Phase.

## Validierung

Die automatischen Tests verwenden ausschließlich Wegwerfprofile und simulierte Systemoperationen; die optionale Borg-Integration verwendet ein eigenes temporäres lokales Repository.

**Abschlussprüfung:** 216 Python-Tests einschließlich echtem lokalem Borg-Wegwerf-Repository und 78 native Swift-/App-Prüfungen erfolgreich. Alle 42 Pythondateien einschließlich Referenzquellen kompilierbar; alle 14 Shellskripte syntaktisch gültig. SHA256-Abgleich bestätigt alle 17 unveränderten Referenzdateien. App 0.5.0 gebaut, lokal ad-hoc-signiert und Assistentenansicht visuell geprüft.

Die abschließend geprüften, weiterhin inaktiven Pakete sind:

- `MacBorgBackup-Merlin-0.5.0-36ccc6abde1e.pkg`
- `MacBorgBackup-Blackpearl-0.5.0-faf1804a5378.pkg`

Beide Pakete wurden expandiert: interne SHA256-Werte und externe Review-Prüfsummen stimmen, die neue Enginequelle ist enthalten, Installationsskripte fehlen. Beide melden weiterhin `operational_ready: false`. Die vorgefundenen produktiven Profile wurden nicht verändert; ihre Zeitsteuerung bleibt deaktiviert. Hardware-, echte Restore- und Migrationsabnahme wurden nicht durchgeführt.
