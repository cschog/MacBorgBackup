# Merlin-Automatik: Version 0.7.4

## Vorbereiteter Zeitplan

Täglich ab 05:00 Uhr (Europe/Berlin), Prüfung alle 900 Sekunden. Die Registrierung erfolgt getrennt von Installation, Snapshot-Test und persönlicher Backup-Abnahme. RunAtLoad prüft nach Registrierung oder Anmeldung sofort die Fälligkeit. Vor der Startzeit und nach dem Tageslimit findet kein neues reguläres Backup statt. Ein schwerer Fehler erlaubt einen weiteren Versuch; Borg-Warnungen lösen keinen Retry aus. Manuelle Backups bleiben separat.

Die optionale GUI-Einstellung „Beim Aufwachen zusätzlich auf fälliges Backup prüfen“ wirkt nur bei laufender Menüleisten-App und eingerichteter, freigegebener, nicht pausierter Automatik. Sie nutzt dieselben Shell-Tagesmarker. „Jetzt auf fälliges Backup prüfen“ nutzt ebenfalls den regulären Ablauf. Der manuelle Backup-Start bleibt unabhängig verfügbar.

## macOS-Zuordnung

Der LaunchAgent spricht über open -gj -b de.macborgbackup.preview und die feste URL macborgbackup://scheduled-check die App im Hintergrund an. Die App akzeptiert keine beliebigen Pfade oder Befehle aus der URL und startet nur die aktive geschützte Engine im regulären Modus run, wenn die Automatik registriert, freigegeben und nicht pausiert ist. Die Tagesmarker und Sperren bleiben wirksam. Dadurch verwenden manuelle und automatische Läufe dieselbe App-Identität für Datenschutzrechte; ein direkter Python-LaunchAgent hatte im realen Test keinen LAN-Zugriff. Der LaunchAgent enthält zusätzlich AssociatedBundleIdentifiers mit der App-Kennung. Die App beschreibt den lokalen Netzwerkzugriff in NSLocalNetworkUsageDescription. Hintergrundprozesse benötigen reale Hardwaretests; eine erfolgreiche GUI-Verbindung ist kein Nachweis für launchd.

Referenz: [Apple TN3179](https://developer.apple.com/documentation/technotes/tn3179-understanding-local-network-privacy), insbesondere die macOS-Hinweise zu LaunchAgents, verantwortlichem Code, kurzen Prozesslaufzeiten und mehreren installierten App-Versionen.

Docker wird über open -gj ohne Dashboard und Fokuswechsel gestartet. Erst nach erreichbarer Docker-API werden die zuvor laufenden Container in der bisherigen Datenbankreihenfolge gestartet. Scheitert der Start, bleibt die Wiederherstellung als erforderlich markiert.

## Einrichtungsreihenfolge

1. Geprüftes Paket installieren; der macOS-Admin-Dialog ersetzt das Terminal. Installation startet keinen Test und registriert keinen Agenten.
2. Snapshot-Test der aktiven Engine erfolgreich abschließen, Protokolle und Restore prüfen, persönliche Backup-Abnahme separat bestätigen.
3. Netzwerk-, Schlüsselbund- und Snapshot-Zugriff aus dem tatsächlichen Hintergrundkontext nachweisen.
4. Erst danach „Automatik einrichten …“ wählen. Das kann sofort einen fälligen Lauf auslösen. Lauf und Protokolle prüfen; bei Fehlern nicht als abgenommen dokumentieren.

Die vorherigen Merlin-Dienste bleiben deaktiviert. Lokale Rechnerprofile und Installationspakete sind nicht versioniert. Die endgültige automatische Abnahme und ein regulärer Hintergrundlauf sind beim Vorbereiten dieser Version noch offen.

## Aktivierungsnachweis

Engine 0.7.4-352a22ede87e ist installiert und vom Benutzer ausdrücklich für Hardware/Snapshot, Restore und bisherige Automatik freigegeben. Der Snapshot-Test 5406805d32b0454fa2bc50d1e1299021 endete mit Code 0 und 28 Quellen. Drei SHA256-Stichproben aus beiden Volumes wurden mit der neuen Engine gegen das bestehende geprüfte Archiv verglichen. Alle drei alten Dienste sind deaktiviert und entladen.

Der Benutzer-LaunchAgent ist registriert, nicht pausiert und ruft die App über die feste URL auf. Der erste reguläre Aufruf e8704b6200d4471b96cd271d3d17fedc wurde von der App bis in den geschützten Shell-Agenten ausgeführt und korrekt vor 05:00 Uhr zurückgestellt (Code 0, deferred=true). Dieser Nachweis bestätigt den Aufrufweg und die Zeitprüfung, noch keinen vollständigen automatischen Archivlauf.

Dockers lokale Einstellung OpenUIOnStartupDisabled wurde auf true gesetzt; dadurch soll das Dashboard beim Neustart nicht geöffnet werden. Andere Docker-Einstellungen wurden nicht verändert. Diese Einstellung gehört nicht zum versionierten Rechnerprofil.

Die zusätzliche Aufwachprüfung ist über einen GUI-Schalter optional zuschaltbar und benötigt eine laufende Menüleisten-App. Beenden der App ersetzt nicht das Pausieren der Automatik: launchd kann sie zum nächsten Prüfzeitpunkt wieder im Hintergrund öffnen.

Der abschließende Snapshot-Test 027c2cc182e04f24baf14726e2b89ee7 endete ebenfalls mit Code 0. Bei der beobachteten Docker-Neustartphase gab es keine Dashboard-Aktivierung; das Dashboard war danach nicht im Vordergrund. Alle fünf zuvor laufenden Container liefen wieder, beide Datenbanken healthy. Entwicklungsprüfungen: 283 Python-Tests durchgelaufen (zwei optionale Prüfungen übersprungen), 100 Swift-Modell-/App-Prüfungen bestanden.
