# MacBorgBackup – native App 0.6

Die App ist in Swift und SwiftUI geschrieben. Sie zeigt eine Übersicht, beide Rechnerprofile, lokale Konfigurationsprüfung und Simulationsprotokolle. Ein Menüleistensymbol öffnet die Übersicht auch nach dem Schließen des Fensters.

## Starten

Im Finder `releases/MacBorgBackup Preview.app` doppelklicken. Die App bleibt für diese Entwicklungsphase im Projektordner; sie findet dort Engine und Konfigurationen. Sie wird nicht nach Programme installiert. Alternativ:

```bash
open "releases/MacBorgBackup Preview.app"
```

In der Übersicht ein Szenario wählen und **Simulation starten** anklicken. Ein Testlauf dauert etwa sechs Sekunden. **Konfiguration** prüft ausschließlich lokale Dateien. **Protokolle** zeigt das echte Protokoll des simulierten Ablaufs. Es werden keine produktiven Backups gestartet oder E-Mails versendet.

Die Oberfläche unterscheidet Testlaufdaten und vorhandene echte Engine-Ergebnisse. Ein fehlender echter Status erscheint als „Noch nicht verbunden“. Simulationen werden niemals als echte Sicherung dargestellt.

## Bauen und Xcode

```bash
./app/build-preview.sh
open app/Package.swift
```

Buildvoraussetzungen: macOS ARM64, Xcode mit Swift 6; keine Drittanbieterpakete. Das Skript erstellt und lokal ad-hoc-signiert die `.app` unter `releases/`. Es verwendet ein lokal aus einem SF Symbol erzeugtes App-Icon. Die App ist noch nicht für die Verteilung notarisiert.

Beim Start aus Xcode das Run-Argument `--project /absoluter/Pfad/zu/MacBorgBackup` setzen. Das gebaute App-Bundle findet das Projekt relativ zu `releases/`. Die Homebrew-Python-Binary `/opt/homebrew/bin/python3` wird für lokale Prüfungen und den Simulator benötigt. Bei fehlendem Python bleiben diese Aktionen deaktiviert; die App selbst lässt sich anzeigen.

## Prüfen

```bash
./app/test-preview.sh
```

Das Testskript erstellt ein temporäres Projekt ausschließlich mit anonymisierten Beispielprofilen. Es prüft das Swift-Statusmodell und startet über das echte App-Modell den Python-Simulator für Erfolg, Warnung, Fehler und Abbruch. Es liest keine produktiven Statusverzeichnisse.

Ein Bild der tatsächlichen SwiftUI-Inhalte lässt sich ohne Bildschirmaufnahme exportieren:

```bash
"releases/MacBorgBackup Preview.app/Contents/MacOS/MacBorgBackup" \
  --project "$PWD" --render-preview "$PWD/app/build/Preview.png"
```

Beim Export wird dieselbe Ansicht ohne den nativen Scrollcontainer gerendert, weil ImageRenderer diesen nicht als Bitmap zeichnet. Die laufende App verwendet einen Scrollcontainer.

## Entwicklungsgrenzen

Seit Spec 03 bietet **Einrichtung** getrennte, bedingt freigegebene Aktionen für Verbindung, Snapshot-Test und manuelles Backup. Ohne aktivierte geprüfte Installation bleiben diese deaktiviert. Installation, Rechtevergabe und Abnahme sind bewusste Administratorschritte außerhalb der App; Zeitsteuerung, Zugangsdatenbearbeitung und Migration bleiben späteren Phasen vorbehalten. Die Engine enthält die gemeinsamen echten Nachsicherungs-/Mailfunktionen, aber lokale Profile haben sie weiterhin deaktiviert und benötigen vor Betrieb die offenen Identitäts-/Guard-Werte aus Spec 01.

## Einrichtung seit Spec 03

**Einrichtung prüfen** liest ausschließlich lokale Profile und Installationsbelege; es gibt dabei keine SSH-, sudo- oder Schlüsselbundabfrage. Angezeigt werden die aktive Version, Dateiintegrität, fehlende Werte und Hardware-/Restore-/Alt-Automatik-Abnahmen. Eine tatsächliche Aktivierung wird in dieser Entwicklung nicht durchgeführt.

Nach späterer geschützter Aktivierung wird zuerst **Verbindung prüfen** verfügbar. **Snapshot-Test** erstellt kein Archiv, kann aber Docker kurz stoppen und reale APFS-Snapshots erzeugen; dafür gibt es eine konkrete Bestätigung. **Backup starten** setzt den erfolgreichen Snapshot-Test und eine rootgeschützte manuelle Abnahme voraus. Die Engine erzwingt diese Regeln unabhängig von der Oberfläche. Aufgerufen werden ausschließlich feste installierte Pfade mit begrenzten Modi. **Kontrolliert abbrechen** sendet SIGTERM; es gibt keinen gewaltsamen Repository-Lockbruch.

Paketbau, Installations-/Aktivierungsablauf und offene Voraussetzungen stehen in [installer/README.md](../installer/README.md). Die Vorschau-App wurde lokal ad-hoc-signiert; ihre Signatur ist keine Developer-ID-/Notarisierungsfreigabe für allgemeine Verteilung.

## Automatik seit Spec 04

Unter **Automatik** zeigt die App den täglichen Beginn (08:00, Europe/Berlin), 15-Minuten-Prüfabstand, Tageslimit und Wiederholungsregeln. Die Profile sind weiterhin deaktiviert. Die Planvorschau nimmt eine aktive Sitzung und geöffneten Deckel an und behauptet keine Hardwareprüfung. Tatsächliche frühere Entscheidungen und Hintergrundfehler werden separat angezeigt.

Im Auswahlfeld lassen sich die Szenarien offen, vor 08:00, zugeklappt und heute bereits gesichert ausprobieren. Diese ändern keine Uhr, keinen Agenten und kein Journal. Reale Registrierung oder Fortsetzen sind in Szenarien ausgeschlossen.

Nach späterer vollständiger Freigabe bietet **Automatik einrichten …** eine bewusste Registrierung des eigenen Benutzer-Agenten. Dieser arbeitet auch bei geschlossener App. Aufwachen löst eine Prüfung aus; Aufklappen wird normalerweise beim 15-Sekunden-Polling erkannt. Regelmäßige Prüfungen bleiben bei 15 Minuten. Der Mac wird dafür nicht aufgeweckt.

**Pausieren** verhindert neue automatische Backups, beendet aber keinen laufenden Job und keine notwendige Wiederherstellung verwaister Zustände. **Fortsetzen …** verlangt erneut Freigabe. Die Dateipräsenz des LaunchAgents bedeutet nicht, dass die App seinen aktuellen Prozesszustand live bestätigt. Die erste tatsächliche Registrierung gehört zur gesonderten Betriebs-/Hardwareabnahme.

## Assistent (Spec 05)

In der Seitenleiste **Assistent** wählen oder mit `--show-assistant` starten. Ein Profil laden, fehlende Parameter ergänzen und mit **Projektprofil speichern …** validieren. Die App speichert ausschließlich in `config/<Rechner>/host.json` des Projekts. Das Übernehmen einer lokal gefundenen Borg-ID ist noch keine unabhängige Bestätigung.

Die unabhängigen Quellenverweise gehören in die Nachweisfelder. Bei einer geänderten Repository-ID werden vorherige Bestätigungen im Formular entfernt. Bei Konflikten mit externen Änderungen neu laden und die Angaben erneut prüfen. Nach dem Speichern ein neues Paket bauen; bestehende Pakete und die aktive Installation behalten ihre bisherige Konfiguration.


## Erstes manuelles Backup (Spec 06)

**Einrichtung → Manuelle Inbetriebnahme starten …** prüft Paket und unveränderte Profile und öffnet den geführten Terminalablauf. Jeder Schritt erhält dort eine eigene Bestätigung. Neue Automatik bleibt aus. [Merlin-Anleitung](../docs/MERLIN-FIRST-BACKUP.md). Die App fordert keine Passwörter an; die Terminalwerkzeuge verwenden sudo und den bestehenden Schlüsselbund.
