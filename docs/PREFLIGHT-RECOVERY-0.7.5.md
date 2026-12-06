# Vorprüfung nach Schlafunterbrechung: Engine 0.7.5

## Befund am 06.12.2026

Der automatische Aufruf 28beddfcfa0d4116a1ed6093987a68ce begann um 05:06 Uhr während eines kurzen DarkWake. SSH war verbunden, die folgende Borg-Repository-Abfrage blieb jedoch nach erneutem Schlafen offen. Es wurde kein Archiv angelegt und noch kein Abschlussbericht erzeugt. Nach ausdrücklicher Benutzerfreigabe wurde nur der verifizierte SSH-Unterprozess dieser lesenden Abfrage mit SIGTERM beendet. Der alte Ablauf beendete sich daraufhin, verschickte eine Fehlermail und entfernte SSH-Socket und Laufsperre. Kein Archivlauf und kein Docker-Prozess wurde abgebrochen.

## Korrektur

- Merlin verwendet schedule.require_open_lid=true. Bei geschlossenem oder nicht ermittelbarem Deckel wird vor Schlüsselbund, Netzwerk, Docker und Archiv-Tagesmarker zurückgestellt. Der nächste reguläre Prüfzeitpunkt oder die Aufwachprüfung kann nachholen. Desktopprofile ohne diesen Schalter bleiben unverändert.
- Benutzer-Vorprüfungen laufen in eigenen Prozessgruppen: Schlüsselbund 15 Sekunden, SSH-Aufbau 25 Sekunden, Repository-Abfragen 120 Sekunden, Mail 75 Sekunden und SSH-Cleanup 8 Sekunden. Ein überschrittenes Zeitlimit beendet auch Unterprozesse, die eine Ausgabepipe offen halten könnten.
- Für die Frist gelten sowohl vergangene Echtzeit als auch monotone Laufzeit. Nach einer längeren Schlafunterbrechung läuft eine überfällige Vorprüfung nicht unbegrenzt weiter.
- SSH-Master verwendet ServerAliveInterval=15 und ServerAliveCountMax=3.
- Eine temporäre caffeinate-Assertion wird bereits vor den Vorprüfungen gesetzt. Sie ersetzt keinen offenen Deckel und verändert keine dauerhaften Energieeinstellungen.
- Der privilegierte Snapshot-/Borg-Archivlauf wird nicht von einem allgemeinen Zeitlimit beendet. Nur dessen separate Repository-Vorprüfung und der Mailbericht werden als Benutzerprozess begrenzt.
- Zurückgestellte Läufe heißen im Abschluss ausdrücklich „Backup zurückgestellt … Kein Archiv erstellt“, statt fälschlich als fehlerfreier Backup-Abschluss zu erscheinen.

GUI 0.7.4 bleibt binär unverändert. Damit erfordert das Update keine neue App-Signatur oder erneute App-Datenschutzfreigabe. Die neue Engine benötigt weiterhin ihren passenden Snapshot-Test und die versionsgebundene persönliche Abnahme.

## Prüfung

294 Python-Tests durchgelaufen, zwei optionale Prüfungen übersprungen. Neue Tests decken geschlossenen und unbekannten Deckelstatus, ausbleibende Netzwerkaufrufe und Tagesmarker bei geschlossenem Deckel, hängende Unterprozesse, echte Prozessbaum-Bereinigung, Zeitsprünge wie nach dem Aufwachen sowie die eindeutige Zurückstellungszusammenfassung ab. Installation und reale Nachholprüfung werden separat protokolliert.

## Reale Nachholprüfung bestanden

Engine 0.7.5-4245eba2ece6 wurde installiert und nach erfolgreichem Snapshot-Test fdd0c3cd81b94fc28341ad94aebc8e34 sowie erneutem Restore-Vergleich vom Benutzer ausdrücklich freigegeben. Die bestehende Automatik wurde fortgesetzt und über ihren echten LaunchAgent-/App-Aufruf angestoßen.

Der reguläre Aufruf 8e2c9f2b7e3948289193ad59d64e211e erzeugte `Merlin-2026-12-06_10-28-11` und endete ohne Warnungen mit Code 0. Der Mailtransport bestätigte den Bericht. Zwei SHA256-Stichproben aus beiden Volumes wurden anschließend ausdrücklich aus diesem neuen Archiv geprüft. Alle fünf zuvor laufenden Docker-Container waren wieder aktiv, beide Datenbanken healthy. Keine Snapshot-Mounts, Laufsperre oder SSH-Socket blieben zurück.

Die zusätzliche Aufwachprüfung ist eingeschaltet. Ein physischer Test mit geschlossenem Deckel und geplantem RTC-Wecken wurde nicht durchgeführt; hierfür wurde auch kein neuer macOS-Wecktermin eingetragen. Der aktuelle Merlin-Zeitplan stellt bei geschlossenem Deckel bewusst zurück und holt nach dem Öffnen nach. Das Wiederaufnehmen nach dem tatsächlich ausgefallenen Nachtlauf wurde nachgewiesen; der Schlaf-Zeitsprung und die geschlossene-Deckel-Entscheidung wurden in isolierten Tests geprüft.

Lokaler Prüfbericht: `releases/recovery-0.7.5.json` (nicht in Git).
