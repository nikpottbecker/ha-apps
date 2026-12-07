# Moodle für Claude

1. Unter **Konfiguration** Moodle-Adresse, Benutzername und Passwort eintragen und speichern.
2. App starten und **Web-UI öffnen**. Dort steht, ob Moodle verbunden ist oder was nicht passt. Details stehen im **Protokoll**.
3. **Einstellungen > Geräte & Dienste**: Unter "Entdeckt" erscheint Model Context Protocol. Hinzufügen und bestätigen.
4. **Einstellungen > System > KI > Model Context Protocol > Haupt-URL > Zahnrad**: Moodle muss freigegeben sein. "Nur lesen" kann an bleiben.

Die App liest nur. Sie gibt nichts ab, schreibt nichts und markiert nichts als gelesen.
Nach einer falschen Anmeldung versucht sie es erst nach einem Neustart wieder, damit dein Konto nicht gesperrt wird.

## Wenn etwas nicht klappt

| Meldung | Was hilft |
| --- | --- |
| Benutzername oder Passwort falsch | Im Browser testen, Konfiguration korrigieren, App neu starten. Meldet sich deine Schule über eine andere Seite an (SSO), zeigt die Statusseite den Weg mit Token. |
| Die Schule hat die Schnittstelle nicht aktiviert | Das kann nur die Moodle-Verwaltung der Schule ändern. |
| Moodle leitet weiter auf ... | Die genannte Adresse eintragen. |
| Moodle wird gewartet oder ist überlastet | Später nochmal versuchen, kein Neustart nötig. |
| Abfragen waren zu langsam und fehlen hier | Gleich nochmal fragen, die App lädt im Hintergrund weiter. |
| Das PDF ist geschützt oder beschädigt | In Moodle öffnen. |

## Zugangsdaten

Das Passwort steht in den App-Einstellungen. Administratoren und Backups von Home Assistant enthalten es.
