# MacBorgBackup – Spec 04

## Automatische Backupsteuerung und native Automatikansicht

Stand: 02.12.2026. App 0.4.0, Engine 1.0.0-spec04. Vom Nutzer zur Ausarbeitung und Umsetzung beauftragt. Die Privilegientrennung und Betriebsfreigaben aus Spec 03 gelten unverändert.

## Ziel

Eine gemeinsame automatische Steuerung prüft den Backupbedarf täglich ab 08:00 Uhr, alle 15 Minuten und nach relevanten macOS-Ereignissen. Sie arbeitet auch bei geschlossener App über einen eigenen Benutzer-Agenten. Die App macht Zeitplan, Tagesentscheidungen und Pause sichtbar und bietet gefahrlose Szenario-Vorschauen.

Keine produktive Einführung während dieser Entwicklung: keine Registrierung des neuen LaunchAgents, keine Aktivierung einer vorhandenen Automatik, kein Abschalten bisheriger Agenten und kein produktiver Backup-/APFS-/Docker-/Mailtest. Die neuen Rechnerprofile bleiben mit `schedule.enabled=false` deaktiviert.

## 1. Freigabe und Zeitkonfiguration

- Automatische Backups benötigen dieselbe vollständig konfigurierte und abgenommene geschützte Installation wie manuelle Backups.
- Zusätzlich muss `schedule.enabled=true` im geschützten Profil stehen. Eine Benutzereinstellung oder Appvorschau kann diesen Rootschalter nicht ersetzen.
- Explizite IANA-Zeitzone, standardmäßig Europe/Berlin; Startzeit 08:00; Prüfintervall 900 Sekunden.
- Bisherige deaktivierte Profile bleiben gültig. Aktivierte Profile ohne explizite Zeitzone werden abgelehnt.
- Bei Notebooks vor einem neuen Lauf aktiver Konsolenbenutzer und geöffneter Deckel. Unbekannter Notebook-Deckelstatus führt zur Rückstellung. Bekannte Notebookprofile verwenden zusätzlich `require_open_lid=true`.
- Desktops benötigen keinen Deckelsensor. Geräte-/Deckeldaten werden strukturiert gelesen; fehlgeschlagene Abfragen werden nicht als geöffneter Deckel behandelt.
- Voraussetzungen nach der Netzwerkvorprüfung unmittelbar vor den Vorbereitungsmaßnahmen erneut prüfen.

## 2. Tagesjournal und Wiederholungen

- Versioniertes atomisches Benutzerjournal `scheduler.json` unter derselben Engine-flock-Sperre wie manuelle Läufe, Dry-Runs und Nachsicherungen.
- Maximal ein bestätigter erfolgreicher automatischer Lauf pro Kalenderdatum der konfigurierten Zeitzone. Ein erfolgreicher manueller Lauf erfüllt ebenfalls die Tagesanforderung; zusätzliche manuelle Läufe bleiben erlaubt.
- Erfolg anhand des Sicherungsergebnisses nach Nachsicherung/Cleanup; ein lediglich vorgemerkter Mailbericht löst kein zweites Datenbackup aus.
- Tagesversuch erst nach erfolgreicher Volume-/Dockerzustands-/Schlüsselbund-/SSH-/Repositoryvorprüfung zählen, unmittelbar vor der Backupvorbereitung.
- Fehlende Volumes, nicht erreichbares Repository oder fehlende Schlüsselbundfreigabe verbrauchen keinen tatsächlichen Tagesversuch.
- Maximal zwei automatische Versuche pro Tag gemäß bestehender Retry-Konfiguration; Wiederholung schwerer Fehler frühestens nach 15 Minuten beziehungsweise dem konfigurierten Retry-Abstand ab Ende des fehlgeschlagenen Laufs.
- Eine Warnung bleibt Warnung und löst am selben Tag keinen automatischen Wiederholungslauf aus. Sie gilt nicht als bestätigter Erfolg.
- Wiederholte Ereignisse umgehen weder Vorprüfungs-Cooldown noch Tagesgrenze oder aktive Sperre.
- Abgewiesene Planprüfungen überschreiben keinen echten Backupstatus mit einem scheinbaren Erfolg.

## 3. Zeitwechsel und Wiederanlauf

UTC-Zeitpunkte werden mit Zeitzonenbezug ausgewertet. Sommerzeit, wiederholte Uhrstunden und Tagesgrenzen dürfen kein zweites Tagesbackup erlauben. Eine zurückgestellte Systemzeit sperrt neue Versuche bis zum zuletzt beobachteten Zeitpunkt. Ein unmöglicher lokaler Startzeitpunkt beim Sommerzeitwechsel wird auf die erste gültige Minute nach der Lücke verschoben.

Ein über Mitternacht beendeter Erfolg zählt zum Abschlussdatum. Verwaiste tatsächliche Versuche werden konservativ als unbestätigt/fehlgeschlagen dokumentiert; sie werden nicht nachträglich als Erfolg angenommen. Wiederholung erst nach sicherer Bereinigung und Cooldown. Ein noch schreibender Borg-Prozess hält die geerbte Engine-Sperre weiter.

Hinterlassene Docker-/Snapshotzustände werden beim berechtigten Wiederanlauf unter der Engine-Sperre zuerst aufgearbeitet, auch wenn gerade kein neuer Lauf fällig oder die Automatik pausiert ist. Pause verhindert neue Backups, nicht die notwendige Wiederherstellung des zuvor durch die Engine veränderten Zustands. Unbekannte oder beschädigte Journale werden nicht automatisch gelöscht oder zurückgesetzt.

## 4. Ereignisbrücke und Benutzer-Agent

Ein unprivilegiertes natives Programm `macborg-events` empfängt NSWorkspace-Aufwachmeldungen und prüft Deckel-/Kalenderänderungen alle 15 Sekunden. Es fordert nach Login, Aufwachen, Aufklappen, Beginn des Tageszeitfensters, Fortsetzen und regulärem Intervall ausschließlich einen `run --trigger <erlaubtes Ereignis>` am festen geschützten Engine-Einstieg an.

Das Programm startet höchstens einen eigenen Enginekindprozess gleichzeitig. Die endgültige Entscheidung bleibt in der Engine unter flock. Ein Aufklappen wird normalerweise spätestens mit der nächsten 15-Sekunden-Prüfung erkannt; eine sekundengenaue Garantie oder ein Aufwecken des schlafenden Macs wird nicht versprochen.

Der eigene Aqua-Benutzer-Agent `de.macborgbackup.scheduler` startet die Ereignisbrücke beim Login und nach einem Fehler erneut mit begrenzter Neustartrate. Keine Kombination eines ständig laufenden Watchers mit einer zweiten unabhängig ausführenden Kalenderautomatik. Die Zeitzonen-/08:00-/900-Sekunden-Regeln liegen zentral in der Engine beziehungsweise der Ereignisbrücke.

Paketpayload enthält nur eine inaktive Definition innerhalb des Versionsverzeichnisses. Registrierung ist ein gesonderter Benutzerbefehl nach vollständiger Freigabe. Keine Rootregistrierung, kein systemweiter LaunchDaemon, keine Veränderung anderer Labels/Dateien und kein erzwungenes kickstart -k.

## 5. Pause und Verwaltung

- Atomischer separater Pausezustand `automation-control.json`, über eigene Controlsperre auch während eines laufenden Backups schreibbar.
- Pause bricht kein laufendes Backup ab und ändert den geschützten Zeitplan nicht.
- Fortsetzen und Registrierung verlangen erneut Freigabe und aktivierten geschützten Zeitplan.
- Abmeldung verweigern, solange die Engine-Sperre belegt ist. Ausschließlich eigenes Label und geprüfte eigene Definition entfernen.
- Unbekannte Definitionen und Symlinks nicht überschreiben. Fehler bei Bootstrap/Kickstart deutlich melden; keine falsche Erfolgsmeldung.
- Bei Versionswechsel beendet sich der Watcher kontrolliert für den Neustart mit neuem Code. Die Backupfreigabe wird weiterhin durch die vorhandene Aktivierung zurückgesetzt.

## 6. Mail und Beobachtbarkeit

Ausstehende Berichte können unabhängig von einem bereits erfüllten Tagesbackup erneut übergeben werden. Dafür gelten Benutzer-/Deckel-/Pauseprüfung und ein eigener 15-Minuten-Abstand. Kein Mailversand in dieser Entwicklung. Ein Mailfehler verändert keine Tages-Erfolgsbestätigung der bereits gesicherten Daten.

Planentscheidung, Versuchszahl, letzter Erfolg, Wiederanlauf und Fehler müssen nachvollziehbar sein. Ein nach Journalabschluss unterbrochener Statusdateischreibvorgang wird anhand des gespeicherten Ergebnisses repariert. Unbestätigte Läufe werden als Fehler/Unterbrechung kenntlich gemacht. Hintergrundfehler vor Beginn der normalen Protokollierung erhalten `scheduler-error.json`.

## 7. App und Vorschau

Neue Ansicht **Automatik** mit Uhrzeit, Zeitzone, Prüfintervall, Tageslimit, Wiederholungen, letzter Entscheidung und konkreten Freigabegründen.

Reine Offline-Szenarien: offen nach 08:00, vor 08:00, zugeklappt, heute bereits erfolgreich. Vorschauen verwenden angenommene Bedingungen und verändern weder Uhrzeit noch Journale oder Agenten. Sie sind deutlich von echten Entscheidungen getrennt.

Eigene Automatik einrichten und Fortsetzen benötigen eine ausdrückliche Bestätigung ihrer tatsächlichen Auswirkungen. Ohne aktivierte geprüfte Installation bleiben diese Aktionen deaktiviert. Pausieren ist bei geeigneter Installation auch während eines laufenden Backups möglich.

## 8. Abnahme der Entwicklung

Bestehende Tests weiterführen; neue Kalender-/DST-/Clock-Rollback-, Quoten-, Retry-, Konsolen-/Deckel-, Prozessabbruch-, Parallelitäts-, Pause- und launchd-Verwaltungsfälle mit fiktiven Uhren und simulierten Befehlen testen. Native Ereignisregeln ohne tatsächliche Registrierung prüfen. Pakettests bestätigen weiterhin reine Versionspayload, Rootbesitzer und fehlende Installationsskripte. Rootgateways dürfen keine AppKitabhängigkeit erhalten.

Native App bauen, darstellen und prüfen; Shell-/Python-Syntax und Referenzprüfsummen kontrollieren. Die eigentliche Hardware-/Wake-/Launchd-Abnahme sowie die Inbetriebnahme bleiben offen, solange die bekannten Repository-/SSH-/Guard-Nachweise fehlen.

Technische Grundlagen: [Apple NSWorkspace-Aufwachmeldung](https://developer.apple.com/documentation/appkit/nsworkspace/didwakenotification), [Apple LaunchAgents](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html), [Apple launchd-Eigenschaften](https://github.com/apple-oss-distributions/launchd/blob/main/man/launchd.plist.5).
