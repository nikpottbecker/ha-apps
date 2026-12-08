# Moodle für Claude

Die App verbindet Claude (über Home Assistant) mit deinem Schul-Moodle. Sie **liest nur**: Sie gibt nichts ab, startet keine Tests, schreibt nichts und markiert nichts als gelesen oder angesehen.

## Einrichten

1. Unter **Konfiguration** die Moodle-Adresse eintragen, genau so wie im Browser, aber ohne `/login` oder `/my` dahinter. Dazu Benutzername und Passwort. Speichern.
2. App starten und **Web-UI öffnen**. Dort steht, ob Moodle verbunden ist. Wenn nicht, steht dort auch, was zu tun ist.
3. **Einstellungen > Geräte & Dienste**: Unter „Entdeckt“ erscheint *Model Context Protocol*. Hinzufügen und bestätigen.
4. **Einstellungen > System > KI > Model Context Protocol**: Moodle muss freigegeben sein. „Nur lesen“ kann an bleiben.

### Anmeldung über eine andere Seite (SSO)

Wenn du dich bei Moodle mit einem Knopf wie „Mit … anmelden“ einloggst, klappt Benutzername/Passwort nicht. Dann brauchst du einen Token. Die Statusseite (Web-UI) zeigt dir einen Link und die Schritte dazu. Der Token-Link ist wie ein Passwort: nur in das Feld **Token** einfügen. Ein Token läuft je nach Schule nach einigen Wochen ab (Moodle-Standard: 12 Wochen). Dann zeigt die Statusseite das an, und du holst einfach einen neuen. (Mit Benutzername und Passwort erneuert die App ihn selbst.)

## Was Claude damit kann

- Überblick: neue Materialien, Aufgaben mit Status (offen oder erledigt), Fristen, Ankündigungen
- Kursinhalte: Abschnitte, Seiten, Bücher, Verzeichnisse, Links, Textfelder, Glossare
- Dateien lesen: PDF (auch Scans), Word, PowerPoint, Excel, OpenOffice, RTF, Fotos (auch HEIC vom iPhone)
- Suche über alle Kurse, Benachrichtigungen (darin auch Rückmeldungen zu Abgaben)

Lange Dateien kommen in Teilen. Zeichnungen und Diagramme kann die App nicht beschreiben.

## Häufige Meldungen

| Meldung | Was tun |
|---|---|
| Benutzername oder Passwort falsch | Im Browser bei Moodle anmelden und prüfen. Richtige Daten in die Konfiguration, speichern. Bei SSO: Token verwenden. |
| Unter dieser Adresse antwortet kein Moodle / leitet weiter | Adresse aus dem Browser kopieren, bis vor `/my` oder `/login`. |
| Schnittstelle für die Moodle-App nicht aktiviert | Das kann nur die Schule ändern (Moodle: „Mobile App“ / Webservices). |
| Wartungsmodus / Serverfehler | Später nochmal versuchen. Kein Neustart nötig. |
| Token ungültig oder abgelaufen | Auf der Statusseite einen neuen Token holen. |

## Sicherheit

- Nach einer falschen Anmeldung versucht die App es **nicht noch einmal**, auch nicht nach einem Neustart, damit dein Konto nicht gesperrt wird. Erst wenn du Benutzername oder Passwort änderst.
- Passwort und Token stehen nie im Protokoll und nie in Fehlermeldungen. Claude sieht sie nicht.
- Die App verbindet sich nur mit der eingetragenen Moodle-Adresse. Links zu anderen Seiten werden nur angezeigt, nie abgerufen.
- Das Passwort liegt in den App-Einstellungen. Administratoren und Backups von Home Assistant enthalten es.
