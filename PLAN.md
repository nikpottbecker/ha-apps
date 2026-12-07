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

- Anmeldung: Wartung (503 und sitemaintenance), Serverfehler, falsche Adresse, Zertifikat, nicht erreichbar: klare Meldungen, keine Sperre. Falsches Passwort: Sperre bleibt auch nach Neustart, bis sich Zugangsdaten ändern.
- Dateien: feste Frist pro Lesevorgang, Lageerkennung bei Scans, EXIF-Drehung, HEIC, Passwort-PDF, beschädigte und leere Dateien, Dateien ohne Endung, Windows-Textdateien, RTF, Word-Fußnoten, Excel-Spalten.
- Echtes Moodle 4.5.4 lokal (Docker, bitnamilegacy/moodle) mit 30 Kursen, Seite, Buch, Verzeichnis, Link, Textfeld, Glossar, Aufgaben mit Bewertung und Rückmeldung, Ankündigung, Quiz: alle Werkzeuge laufen, alle Testdateien lesbar.
- Seiten heißen wie die Seite, Buchkapitel wie das Kapitel in Buchreihenfolge. Neues Werkzeug moodle_glossar.
- Fund im Echttest: moodlewssettingfilter=1 kann ex_unabletolock liefern. Dann einmal ohne Filter. Fehlende REST-Freigabe meldet jetzt "Schnittstelle nicht aktiviert" statt "Abfrage nicht freigegeben".

## Entscheidungen

- WICHTIG, gefunden am echten Moodle 4.5: `mod_assign_get_submission_status` löst `\mod_assign\event\feedback_viewed` aus, sobald eine Bewertung existiert ("Rückmeldung angesehen"). `gradereport_user_get_grade_items` und `gradereport_overview_get_course_grades` legen beim Lesen fehlende Bewertungsaspekte an (`grade_item_created/updated`, mit dem Schülerkonto als Auslöser). Alle drei sind deshalb raus aus ALLOWED. Folge: Werkzeug `bewertungen` entfällt, Aufgaben zeigen keine Note mehr. Abgabestatus kommt jetzt aus dem Kalender (Moodle zeigt "Abgabe hinzufügen" nur bis zur Abgabe, geprüft in mod_assign_core_calendar_provide_event_action). Rückmeldungen erscheinen über die Benachrichtigungen, die jetzt im Überblick stehen.
- tests/moodle/ereignisse.php prüft nach einem Testlauf, welche Ereignisse das Schülerkonto ausgelöst hat. Erlaubt: webservice_function_called, webservice_token_sent/created, user_loggedin.

- Lesende Prüfung am Quellcode (Moodle 4.5.4): alle Funktionen in ALLOWED sind in services als type=read deklariert, ihr Code löst kein Ereignis aus und schreibt nichts. Glossar-Funktionen (get_glossaries_by_courses, get_entries_by_letter, get_entries_by_search) ebenso. Bewusst NICHT erlaubt: alle *_view_*-Funktionen (die lösen "angesehen" aus).
- Downloads über webservice/pluginfile.php laufen in Moodle als AJAX_SCRIPT: require_login setzt dabei keinen "letzten Kurszugriff". Moodle protokolliert aber jeden Webservice-Aufruf (Ereignis "web service function called") und aktualisiert den Zeitpunkt der letzten Token-Nutzung. Das macht die offizielle Moodle-App genauso und lässt sich nicht vermeiden.
- Ein falsches Passwort wird als Hash von Adresse+Benutzer+Passwort in /data/login_gesperrt.json gemerkt (das Klartext-Passwort liegt ohnehin in /data/options.json). So probiert auch ein Neustart oder Watchdog nicht erneut.
- Gedrehte Scans: Tesseract-Lageerkennung (psm 0) vor der Texterkennung. Braucht genug Text auf der Seite. Seiten mit nur wenigen Wörtern bleiben eventuell unlesbar (bewusst kein Durchprobieren aller Drehungen, kostet zu viel Zeit).
- Pillow und pillow-heif kommen dazu (Fotos drehen, verkleinern, HEIC). Beide haben fertige Pakete für amd64 und aarch64.
- Antworttext pro Datei max. 20000 Zeichen (vorher 30000), damit die KI kürzere Antworten bekommt.

- Lokale Tests laufen in einer Python-venv mit den fest versionierten Paketen plus Tesseract/Poppler/antiword vom Host. Den echten Image-Build prüft GitHub Actions.

## Blockiert / Hinweise

- Docker-Build hier in der Sitzung: `deb.debian.org` ist im Netzwerk dieser Sitzung gesperrt (403 vom Proxy). Nicht umgangen. Build wird nur in GitHub Actions geprüft.
- Docker Hub antwortet hier zeitweise mit 429 (Rate-Limit).
- Parallel läuft eine zweite Claude-Session ("Nachtschicht") auf dem Branch `nacht` an derselben App (Version 1.2.0 dort). Beide Branches ändern dieselben Dateien: beim Zusammenführen Konflikte erwartbar. Ich bleibe wie beauftragt auf `claude-code`.
