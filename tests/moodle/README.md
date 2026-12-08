# Echtes Test-Moodle

Nur für Tests auf dem eigenen Rechner oder in GitHub Actions. Alle Namen und Daten sind erfunden. Nie gegen ein echtes Schul-Moodle testen.

```sh
cd tests/moodle
MOODLE_VERSION=4.5 docker compose up -d          # 4.1 bis 4.5 oder 5.0
./setup.sh                                       # wartet auf Moodle, legt Testdaten an, prüft die erlaubten Funktionen
MOODLE_TEST_URL=http://localhost:8045 python -m pytest ../test_echtes_moodle.py
docker compose down -v
```

- `setup.php` legt Schüler `schueler` (Passwort `Schueler-Test-1`), Lehrkraft und 30 Kurse mit Seite, Buch, Verzeichnis, Link, Textfeld, Glossar, Aufgaben (eine bewertet mit Rückmeldung), Ankündigung und Test an.
- `pruefen.php` sucht im Moodle-Quellcode jeder erlaubten Funktion nach Ereignissen und Schreibzugriffen und bricht ab, wenn eine nicht als lesend deklariert ist.
