# Geplantes Wecken und geschlossener Betrieb am Netzteil

Engine 0.7.6 erweitert die bereits geprüfte Automatik von Merlin. Die GUI 0.7.4 bleibt binär unverändert. Damit bleiben App-Signatur und vorhandene macOS-Datenschutzfreigaben erhalten.

## Verhalten

Das Merlin-Profil aktiviert `wake_system` und `allow_closed_lid_on_ac`, zusätzlich zur bisherigen Deckelprüfung. Der eigene tägliche Wecktermin liegt wie der Backup-Termin um 05:00 Uhr (lokale Systemzeit, Merlin: Europe/Berlin). Die Nachholprüfung alle 15 Minuten und die optionale Prüfung beim Aufwachen bleiben erhalten. Ein ausgeschalteter oder abgemeldeter Mac wird durch diesen Benutzer-LaunchAgent nicht zum Backup angemeldet.

Der LaunchAgent ruft einen geschützten Python-Dispatcher auf. Nur wenn die geprüfte Automatik registriert, freigegeben, fällig und unpausiert ist, überbrückt dieser den App-Start mit einer auf 120 Sekunden begrenzten `caffeinate -i -s`-Anforderung. Der eigentliche Backup-Start erfolgt weiterhin über die App, deren lokale Netzwerkberechtigung auf diesem Rechner funktioniert. Die laufende Engine hält dieselbe Anforderung bis zu ihrem Prozessende aufrecht, einschließlich Cleanup und abschließender Statusausgabe. Der Watch-Prozess erbt keine Ausgabepipe der Engine.

Bei geschlossenem Deckel muss `pmset -g batt` sicher Netzstrom melden. Akku, unbekannter Deckelstatus oder nicht sicher feststellbare Stromquelle stellen den Start zurück. Bei offenem Deckel gilt das bisherige Verhalten. Die Wachhalte-Anforderung ersetzt weder Stromversorgung noch Netzwerkverfügbarkeit und ist keine Zusicherung für ein nachträgliches Abziehen des Netzteils während des Laufs.

## Begrenzte privilegierte Weckverwaltung

Der bestehende native Gateway akzeptiert zusätzlich ausschließlich `wake-enable` und `wake-disable`. Aufrufer, Token, PID, Profilhash und Rechneridentität werden wie bei den übrigen Aktionen geprüft. Aktivieren benötigt die zur Engine und Konfiguration passende manuelle Backup-Freigabe. Uhrzeit und Schalter kommen ausschließlich aus dem geschützten installierten Profil; ein Benutzer kann keine eigenen pmset-Argumente übergeben.

Vor `pmset repeat` wird der vorhandene wiederkehrende Plan geprüft. Änderungen sind nur zulässig, wenn er leer ist oder exakt dem eigenen rootgeschützten Beleg entspricht. Ein fremder oder nachträglich veränderter Plan führt zum Abbruch. Einzeltermine anderer Dienste werden nicht bearbeitet. Der Beleg wird atomar geschrieben; schlägt das nach dem Setzen fehl, wird der vorherige eigene Zustand wiederhergestellt.

Pausieren sperrt zuerst Backup-Starts und entfernt anschließend nur den eigenen Weckplan. Ein Fehler dabei lässt Backups pausiert und wird ausdrücklich gemeldet. Fortsetzen setzt zuerst den Weckplan; schlägt das fehl, bleibt die Pause erhalten. Abmelden entfernt ebenfalls nur den eigenen Plan. Die neue Fähigkeit ist eng auf den vorhandenen Gateway begrenzt; es gibt keine allgemeine passwortlose pmset-Freigabe.

## Prüfung und Inbetriebnahme

Der vorbereitende physische Test vom 06.12.2026 weckte Merlin mit geschlossenem Deckel am Netzteil um 10:53 Uhr. Die zweiminütige Wachhalte-Anforderung hielt durchgehend; nach ihrem Ablauf schlief Merlin wieder. Dieser Test enthielt noch keinen Borg-Lauf. Lokaler Bericht: `releases/wake-test-2026-12-06-1053.json`.

Die isolierten Tests prüfen Deckel-/Stromzustände, begrenzte Startüberbrückung, Pausieren/Fortsetzen bei Weckplanfehlern sowie Schutz fremder und veränderter Pläne. Ein zusätzlicher vollständiger Lauf bei geschlossenem Deckel, Restore-Stichprobe, Docker-Wiederanlauf, Mailtransport und Cleanup müssen bei der Inbetriebnahme separat nachgewiesen werden. Ein erfolgreicher isolierter Test ersetzt diese Abnahme nicht.

## Vollständiger Test am 06.12.2026

Engine `0.7.6-0c3bd507a051` wurde nach Snapshot-Test `7060dfc93bb7414f806fdb5bb05239da`, Restore-Vergleichen beider Volumes und ausdrücklicher Benutzerfreigabe aktiviert. Die echte privilegierte Weckverwaltung wurde zusätzlich durch Fortsetzen/Pausieren geprüft; nur der eigene wiederkehrende Termin wurde gesetzt bzw. entfernt, fremde Einzeltermine blieben bestehen.

Merlin schlief mit geschlossenem Deckel am Netzteil. Um 11:50:00 Uhr erfolgte der RTC-DarkWake. Der Testbeobachter setzte die Automatik fort und stieß deren regulären LaunchAgent an. Der Produktionsdispatcher überbrückte die ersten zwei Minuten; anschließend hielt die Engine ihre eigene Systemschlafsperre bis 11:52:50 Uhr aufrecht. Unmittelbar danach schlief Merlin wieder. Der Beobachter selbst setzte keine Wachhalte-Anforderung.

Lauf `5b33d7ac82644b42bd027b65ce5f255a` erstellte `Merlin-2026-12-06_11-50-38`: Code 0, keine Warnungen, 28 Quellen, 652.357 Dateien, 820,57 GB Originalumfang und 30,48 MB zusätzliche deduplizierte Daten. 81 Messungen ab dem Wecktermin zeigten durchgehend geschlossenen Deckel und Netzstrom; größte Abtastlücke während des Laufs 2,38 Sekunden.

Zwei Dateien aus genau diesem neuen Archiv (.gitconfig sowie includes.txt auf Merlin_Daten) stimmten per SHA256 mit den unveränderten lokalen Referenzen überein. Alle fünf zuvor laufenden Docker-Container liefen wieder, die beiden Datenbankcontainer waren healthy. Keine verbleibenden Snapshot-Mounts, Backup-/Startlocks oder SSH-Mastersockets. Der Versanddienst bestätigte den Mailbericht; die Outbox war leer. Der Eingang im Postfach wurde nicht geprüft.

Der einmalige Testbeobachter wurde abgemeldet, sein Wecktermin ist verbraucht. Die freigegebene Automatik bleibt aktiv: täglich 05:00 Uhr mit 15-Minuten-Nachholprüfung. Der heutige Tagesmarker wurde vom erfolgreichen zusätzlichen Testlauf regulär neu geschrieben. Beim späteren Öffnen meldete die Automatik korrekt „Heute bereits versucht“ und erzeugte kein weiteres Archiv. Bericht: `releases/closed-lid-backup-0.7.6.json` (lokal, nicht in Git).

Die abschließende Testsuite mit dem eingesetzten Python bestand 301 Tests; zwei optionale Tests waren ausgelassen. GUI 0.7.4 blieb unverändert. Geschlossener Betrieb auf Akku ist weiterhin gesperrt: Die verwendete Systemschlafsperre `caffeinate -s` gilt laut lokaler macOS-Manpage nur bei Netzbetrieb.
