"""Läuft gegen ein echtes Test-Moodle aus tests/moodle (nie gegen ein Schul-Moodle). Ohne MOODLE_TEST_URL übersprungen."""
import asyncio
import os
import sys
from pathlib import Path

import pytest

URL = os.environ.get("MOODLE_TEST_URL")
pytestmark = pytest.mark.skipif(not URL, reason="kein Test-Moodle (MOODLE_TEST_URL)")
os.environ["ALLOW_HTTP"] = "1"
sys.path.insert(0, os.environ.get("APP_DIR", str(Path(__file__).parent.parent / "moodle_mcp")))
import client  # noqa: E402
import server  # noqa: E402


def use(tmp, **opts):
    server.moodle = client.Moodle({"moodle_url": URL, "benutzername": "schueler", "passwort": "Schueler-Test-1", **opts}, tmp)
    return server.moodle


def go(coro):
    return asyncio.run(coro)


def test_alles_lesbar(tmp_path):
    use(tmp_path)

    async def run():
        assert (await server.status())["verbunden"]
        kurse = await server.kurse()
        assert len(kurse) == 30
        bio = next(k["kurs_id"] for k in kurse if k["name"] == "Biologie EF")
        r = await server.ueberblick(3)
        auf = {a["name"]: a for a in r["aufgaben"]["aufgaben"]}
        assert auf["Steckbrief Zelle"]["status"].startswith("erledigt") and auf["Protokoll Versuch"]["status"] == "offen"
        assert [a["titel"] for a in r["ankuendigungen"]["ankuendigungen"]] == ["Hausaufgabe"]
        assert any("Test Zellen" in f["was"] for f in r["fristen"]["fristen"])
        acts = {a.get("name"): a for s in (await server.kurs_inhalt(bio))["abschnitte"] for a in s["inhalte"]}
        assert {"Seite", "Buch", "Verzeichnis", "Link", "Textfeld", "Glossar", "Aufgabe", "Test", "Datei"} <= {a["typ"] for a in acts.values()}
        assert sorted(f["name"] for f in acts["Buch Zellbiologie"]["dateien"]) == ["Die Zelle", "Zellkern"]
        texts = {}
        for a in acts.values():
            for f in a.get("dateien") or []:
                if f.get("datei_id"):
                    texts[f["name"]] = (await server.datei_lesen(f["datei_id"]))["text"]
        assert "Diffusion" in texts["Blatt ä #1.pdf"] and "Gescannte Aufgabe" in texts["Tafel.heic"]
        assert "Membran" in texts["Lernseite Osmose"] and "Zellkern" in texts["Zellkern"]
        assert "Wort | 42" in texts["tabelle.xlsx"] and "Zwei & drei" in texts["text.docx"]
        g = await server.glossar(bio, "membran")
        assert [e["begriff"] for e in g[0]["eintraege"]] == ["Osmose"]
        assert (await server.suche("osmose"))["anzahl"] >= 1
        assert len((await server.neue_materialien(3, 100))["neu"]) >= 60
        await server.benachrichtigungen()
    go(run())


def test_falsches_passwort(tmp_path):
    use(tmp_path, passwort="falsch-falsch")
    for _ in range(2):
        with pytest.raises(client.MoodleError, match="Passwort falsch"):
            go(server.kurse())
