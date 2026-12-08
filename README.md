<p align="center"><img src="moodle_mcp/logo.png" alt="Moodle für Claude" width="360"></p>

<h1 align="center">Home-Assistant-Apps</h1>

<p align="center">
  <a href="https://github.com/nikpottbecker/ha-apps/actions/workflows/test.yml"><img src="https://github.com/nikpottbecker/ha-apps/actions/workflows/test.yml/badge.svg" alt="Tests"></a>
  <img src="https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fnikpottbecker%2Fha-apps%2Fmain%2Fmoodle_mcp%2Fconfig.yaml&query=%24.version&label=Version&color=orange" alt="Version">
  <img src="https://img.shields.io/badge/Architektur-amd64%20%7C%20aarch64-blue" alt="amd64 und aarch64">
  <img src="https://img.shields.io/badge/Moodle-4.1%20bis%205.0-f98012?logo=moodle&logoColor=white" alt="Moodle 4.1 bis 5.0">
  <img src="https://img.shields.io/badge/Home%20Assistant-App-41bdf5?logo=homeassistant&logoColor=white" alt="Home-Assistant-App">
  <img src="https://img.shields.io/badge/Zugriff-nur%20lesend-success" alt="nur lesend">
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fnikpottbecker%2Fha-apps"><img src="https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg" alt="Repository zu Home Assistant hinzufügen"></a>
</p>

## Moodle für Claude

Liest Kurse, Aufgaben, Arbeitsblätter, Seiten, Bücher und Glossare aus Moodle (z. B. LOGINEO NRW LMS) und stellt sie Home Assistant als MCP-Server bereit. So kann Claude Fragen beantworten wie „Was gibt es Neues in Moodle?“ oder „Was muss ich bis Freitag abgeben?“.

| | |
|---|---|
| 📚 **Inhalte** | Abschnitte, Seiten, Bücher, Verzeichnisse, Links, Textfelder, Glossare, Ankündigungen, Benachrichtigungen |
| 📝 **Aufgaben** | Text, Dateien, Frist und Status (offen oder erledigt) |
| 📄 **Dateien** | PDF (auch Scans und gedrehte Seiten), Word, PowerPoint, Excel, OpenOffice, RTF, Fotos inkl. HEIC |
| 🔒 **Sicherheit** | Streng lesend: gibt nichts ab, markiert nichts als gelesen. Passwort und Token nie in Logs oder Antworten |
| 📱 **Statusseite** | Fürs Handy, hell und dunkel, mit Hilfe zu jeder Fehlermeldung |

### Installation

1. Auf den Knopf **Repository zu Home Assistant hinzufügen** oben klicken. Oder in Home Assistant unter **Einstellungen > Apps > App-Store > ⋮ > Repositories** diese Adresse eintragen: `https://github.com/nikpottbecker/ha-apps`
2. **Moodle für Claude** installieren.
3. In der Konfiguration Moodle-Adresse, Benutzername und Passwort eintragen (bei Anmeldung über SSO: Token), dann starten.
4. Die Statusseite der App zeigt, ob alles klappt, und erklärt die nächsten Schritte.

Die ausführliche Anleitung steht in [moodle_mcp/DOCS.md](moodle_mcp/DOCS.md), die Änderungen in [moodle_mcp/CHANGELOG.md](moodle_mcp/CHANGELOG.md).

> Zugangsdaten gehören nur in die App-Einstellungen, nie in dieses Repo.

### Warum nicht im HACS-Store?

HACS verteilt Integrationen, Karten und Themes, aber keine Apps. Apps wie diese installiert Home Assistant direkt über ein App-Repository, also über den Knopf oben.

### Getestet

Jeder Commit wird in GitHub Actions für amd64 und aarch64 gebaut und gegen echte Moodle-Installationen 4.1, 4.2, 4.3, 4.4, 4.5 und 5.0 mit erfundenen Testkursen geprüft. Danach wird kontrolliert, dass Moodle nur erlaubte, lesende Ereignisse protokolliert hat.

## Entwickeln

- `tests/test_app.py` läuft gegen ein nachgebautes Moodle (`tests/fake_moodle.py`).
- `tests/moodle/` startet ein echtes Test-Moodle in Docker mit erfundenen Testkursen (siehe dortige README).
