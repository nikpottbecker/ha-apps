# Plan: Moodle für Claude fertig bauen

Arbeitsbranch `claude-code` (von `main`). Schleife: Punkt nehmen, Test, umsetzen, alle Tests, commit, push.

## Offen

1. Strenger Review des ganzen Codes (läuft): echte Fehler, sonst nichts.
2. Auf echtem Gerät testen (nur der Besitzer kann das): Home Assistant, echtes Schul-Moodle, SSO-Link.

## Erledigt

- Anmeldung: Wartung (503 und sitemaintenance), Serverfehler, falsche Adresse, Zertifikat, nicht erreichbar: klare Meldungen, keine Sperre. Falsches Passwort: Sperre bleibt auch nach Neustart, bis sich Zugangsdaten ändern.
- Dateien: feste Frist pro Lesevorgang, Lageerkennung bei Scans, EXIF-Drehung, HEIC, Passwort-PDF, beschädigte und leere Dateien, Dateien ohne Endung, Windows-Textdateien, RTF, Word-Fußnoten, Excel-Spalten.
- Echtes Moodle 4.5.4 lokal (Docker, bitnamilegacy/moodle) mit 30 Kursen, Seite, Buch, Verzeichnis, Link, Textfeld, Glossar, Aufgaben mit Bewertung und Rückmeldung, Ankündigung, Quiz: alle Werkzeuge laufen, alle Testdateien lesbar.
- Seiten heißen wie die Seite, Buchkapitel wie das Kapitel in Buchreihenfolge. Neues Werkzeug moodle_glossar.
- Fund im Echttest: moodlewssettingfilter=1 kann ex_unabletolock liefern. Dann einmal ohne Filter. Fehlende REST-Freigabe meldet jetzt "Schnittstelle nicht aktiviert" statt "Abfrage nicht freigegeben".

- Moodle 4.1, 4.2, 4.3, 4.4, 4.5 und 5.0: GitHub Actions startet je ein echtes Moodle, legt Testkurse an, prüft alle Werkzeuge im fertigen App-Image und danach, dass nur erlaubte Ereignisse entstanden sind. Alle grün.
- Quellcode-Prüfung (tests/moodle/pruefen.php) läuft in CI für jede Version mit.
- 30 Kurse: höchstens 6 Abfragen gleichzeitig, nach 18 s wird gezeigt, was da ist, mit Hinweis auf fehlende Kurse.
- Unerwartete Fehler: Meldung ohne interne Details, im Log nur der Fehlertyp.
- App: amd64 und aarch64 in CI gebaut, Healthcheck, Watchdog, de/en, Icon und Logo, Doku, Changelog, Version 1.2.0.
- Statusseite: Handy, hell und dunkel, eigene Hilfe je Fehler, SSO-Anleitung.
- Sicherheit: Token nur im POST-Body, Downloads nur vom eingestellten Host ohne Weiterleitung, Fehler und Logs ohne Token oder Passwort, alle Pakete fest versioniert.

- Fund im Review: Ein abgelaufener Token (tokenduration, Standard 12 Wochen) liefert in Moodle `accessexception`, nicht `invalidtoken` (webservice/lib.php). Die App meldet sich dann einmal neu an, höchstens einmal pro Stunde, auch beim Download. Am echten Moodle 4.5 geprüft (validuntil in der DB auf vergangen gesetzt).

## Entscheidungen

- Basis bleibt python:3.13-slim-bookworm statt trixie: antiword und die Tesseract-Sprachpakete sind dort sicher verfügbar und getestet.
- Jede neue Anmeldung über token.php kann in Moodle eine "Neue Anmeldung"-Mail auslösen. Deshalb wird der Token gemerkt und nur bei invalidtoken neu angemeldet.


- WICHTIG, gefunden am echten Moodle 4.5: `mod_assign_get_submission_status` löst `\mod_assign\event\feedback_viewed` aus, sobald eine Bewertung existiert ("Rückmeldung angesehen"). `gradereport_user_get_grade_items` und `gradereport_overview_get_course_grades` legen beim Lesen fehlende Bewertungsaspekte an (`grade_item_created/updated`, mit dem Schülerkonto als Auslöser). Alle drei sind deshalb raus aus ALLOWED. Folge: Werkzeug `bewertungen` entfällt, Aufgaben zeigen keine Note mehr. Abgabestatus kommt jetzt aus dem Kalender (Moodle zeigt "Abgabe hinzufügen" nur bis zur Abgabe, geprüft in mod_assign_core_calendar_provide_event_action). Rückmeldungen erscheinen über die Benachrichtigungen, die jetzt im Überblick stehen.
- tests/moodle/ereignisse.php prüft nach einem Testlauf, welche Ereignisse das Schülerkonto ausgelöst hat. Erlaubt: webservice_function_called, webservice_token_sent/created, user_loggedin.

- Lesende Prüfung am Quellcode (Moodle 4.5.4): alle Funktionen in ALLOWED sind in services als type=read deklariert, ihr Code löst kein Ereignis aus und schreibt nichts. Glossar-Funktionen (get_glossaries_by_courses, get_entries_by_letter, get_entries_by_search) ebenso. Bewusst NICHT erlaubt: alle *_view_*-Funktionen (die lösen "angesehen" aus).
- Downloads über webservice/pluginfile.php laufen in Moodle als AJAX_SCRIPT: require_login setzt dabei keinen "letzten Kurszugriff". Moodle protokolliert aber jeden Webservice-Aufruf (Ereignis "web service function called") und aktualisiert den Zeitpunkt der letzten Token-Nutzung. Das macht die offizielle Moodle-App genauso und lässt sich nicht vermeiden.
- Ein falsches Passwort wird als Hash von Adresse+Benutzer+Passwort in /data/login_gesperrt.json gemerkt (das Klartext-Passwort liegt ohnehin in /data/options.json). So probiert auch ein Neustart oder Watchdog nicht erneut.
- Gedrehte Scans: Tesseract-Lageerkennung (psm 0) vor der Texterkennung. Braucht genug Text auf der Seite. Seiten mit nur wenigen Wörtern bleiben eventuell unlesbar (bewusst kein Durchprobieren aller Drehungen, kostet zu viel Zeit).
- Pillow und pillow-heif kommen dazu (Fotos drehen, verkleinern, HEIC). Beide haben fertige Pakete für amd64 und aarch64.
- Antworttext pro Datei max. 20000 Zeichen (vorher 30000), damit die KI kürzere Antworten bekommt.

- Lokale Tests laufen in einer Python-venv mit den fest versionierten Paketen plus Tesseract/Poppler/antiword vom Host. Den echten Image-Build prüft GitHub Actions.

- Versionen: Python-Pakete exakt fest (requirements.txt, auch Abhängigkeiten). Basis-Image fest auf python:3.13-slim-bookworm. Debian-Pakete (poppler, tesseract, antiword) bewusst ohne Versionsnummer: Debian entfernt alte Versionen bei Sicherheitsupdates, feste Nummern würden den Build nach Wochen brechen.
- Große Excel-Dateien werden zeilenweise gelesen und nur so weit, wie der angefragte Teil reicht (400.000 Zeilen: vorher 11 s und über 1 GB RAM, jetzt unter 0,1 s). Große Word-Dateien (100 MB XML) brauchen ca. 2 s, bleiben wie sie sind.

- Image-Größe 326 MB (amd64): Python-Basis ca. 150 MB, Tesseract/Poppler ca. 110 MB, Python-Pakete ca. 70 MB. Schon ohne Empfehlungen, Doku und Testordner gebaut. Weiter schrumpfen hieße Texterkennung oder Sprachen streichen: kein Nutzen.

## Blockiert / Hinweise

- GitHub Actions sind auf @v4 statt auf Commit-SHA festgelegt: andere Repos (actions/checkout) darf ich in dieser Sitzung nicht abfragen, um die SHAs nachzuschlagen.
- Moodle 5.1 ist nicht als fertiges Test-Image verfügbar (bitnamilegacy endet bei 5.0). 5.1 ändert vor allem die Ordnerstruktur auf dem Server, nicht die Webservice-Schnittstelle.

- Docker-Build hier in der Sitzung: `deb.debian.org` ist im Netzwerk dieser Sitzung gesperrt (403 vom Proxy). Nicht umgangen. Build wird nur in GitHub Actions geprüft.
- Docker Hub antwortet hier zeitweise mit 429 (Rate-Limit).
- Parallel läuft eine zweite Claude-Session ("Nachtschicht") auf dem Branch `nacht` an derselben App (Version 1.2.0 dort). Beide Branches ändern dieselben Dateien: beim Zusammenführen Konflikte erwartbar. Ich bleibe wie beauftragt auf `claude-code`.
