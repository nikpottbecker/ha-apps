# Plan: Moodle für Claude fertig bauen

Arbeitsbranch `claude-code` (von `main`). Schleife: Punkt nehmen, Test, umsetzen, alle Tests, commit, push.

## Offen

1. Moodle 4.1–4.5/5.x: jede Abfrage am Moodle-Quellcode prüfen (Parameter, Rückgabefelder, "nicht als gesehen markieren")
2. Anmeldung: Wartungsmodus, falsche Adresse, abgelaufener SSO-Token, klare deutsche Meldungen
3. Dateien: verschlüsselte/kaputte/gedrehte/riesige PDFs, HEIC, Handyfotos, seltsame Dateinamen, harte Zeitgrenze < 27 s
4. Inhalte: Seiten (mod_page), Bücher (mod_book), Verzeichnisse (mod_folder), Links (mod_url), Glossare, Textfelder (mod_label), Aufgaben mit Rückmeldung
5. Tempo bei 30 Kursen, kurze Antworten, Werkzeugbeschreibungen
6. Statusseite: Handy, hell/dunkel, Hilfe je Fehler
7. App: amd64/aarch64, kleines Image, Healthcheck, de/en, Icon, Doku, Changelog, Version
8. Sicherheit: keine Geheimnisse in Logs/Fehlern/URLs, keine fremden Hosts, Pakete fest versioniert

## Erledigt

## Entscheidungen

- Lokale Tests laufen in einer Python-venv mit den fest versionierten Paketen plus Tesseract/Poppler/antiword vom Host. Den echten Image-Build prüft GitHub Actions.

## Blockiert / Hinweise

- Docker-Build hier in der Sitzung: `deb.debian.org` ist im Netzwerk dieser Sitzung gesperrt (403 vom Proxy). Nicht umgangen. Build wird nur in GitHub Actions geprüft.
- Docker Hub antwortet hier zeitweise mit 429 (Rate-Limit).
- Parallel läuft eine zweite Claude-Session ("Nachtschicht") auf dem Branch `nacht` an derselben App (Version 1.2.0 dort). Beide Branches ändern dieselben Dateien: beim Zusammenführen Konflikte erwartbar. Ich bleibe wie beauftragt auf `claude-code`.
