# Home-Assistant-Apps

## Moodle für Claude

Liest Kurse, Aufgaben, Arbeitsblätter, Seiten, Bücher und Glossare aus Moodle (4.1 bis 5.x, z. B. LOGINEO NRW LMS) und stellt sie Home Assistant als MCP-Server bereit. Nur lesend.

Installation: In Home Assistant im App-Store unter ⋮ > Repositories die Adresse dieses Repos hinzufügen, "Moodle für Claude" installieren und die Anleitung in der App befolgen.

Zugangsdaten gehören nur in die App-Einstellungen, nie in dieses Repo.

### Entwickeln

- `tests/test_app.py` läuft gegen ein nachgebautes Moodle (`tests/fake_moodle.py`).
- `tests/moodle/` startet ein echtes Test-Moodle in Docker mit erfundenen Testkursen (siehe dortige README).
