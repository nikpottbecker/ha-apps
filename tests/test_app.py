import asyncio
import io
import os
import sys
import time
from pathlib import Path

import pytest

os.environ["ALLOW_HTTP"] = "1"
for p in (Path(__file__).parent, Path(os.environ.get("APP_DIR", Path(__file__).parent.parent / "moodle_mcp"))):
    sys.path.insert(0, str(p))
import client  # noqa: E402
import reader  # noqa: E402
import server  # noqa: E402
from fake_moodle import FILES, NOW, Fake, sso, zipped  # noqa: E402

OPTS = {"benutzername": "u", "passwort": "pw"}


def use(fake, tmp, **opts):
    server.moodle = client.Moodle({**OPTS, "moodle_url": fake.url, **opts}, tmp)
    return server.moodle


def go(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize("sub", ["", "/moodle"])
def test_alles_auf_einmal(tmp_path, sub):
    f = Fake(sub)
    use(f, tmp_path, moodle_url=f.url + "/login/index.php")
    r = go(server.ueberblick(3))
    assert [x["name"] for x in r["neue_materialien"]["neu"]] == ["Blatt ä #1.pdf"]
    a, = r["aufgaben"]["aufgaben"]
    assert a["abgegeben"] is True and a["rueckmeldung"] == "Gut!" and a["bewertung"] == "12 / 15" and a["dateien"][0]["datei_id"]
    assert [x["was"] for x in r["fristen"]["fristen"]] == ["Quiz: Zellen", "Abgabe ist fällig"]
    assert [x["titel"] for x in r["ankuendigungen"]["ankuendigungen"]] == ["EVA"]
    assert set(f.calls) <= client.ALLOWED and f.logins == 1


def test_teil_fehlt_rest_bleibt(tmp_path):
    f = Fake()
    f.off = {"mod_forum_get_forums_by_courses", "mod_quiz_get_quizzes_by_courses"}
    use(f, tmp_path)
    r = go(server.ueberblick())
    assert "nicht freigegeben" in r["ankuendigungen"]["nicht_abrufbar"]
    assert r["fristen"]["hinweis"] and r["fristen"]["fristen"] and r["aufgaben"]["aufgaben"]


def test_kurs_suche_bewertung(tmp_path):
    use(Fake(), tmp_path)

    async def run():
        files = (await server.kurs_inhalt(1))[0]["inhalte"][0]["dateien"]
        assert {"link": "https://example.org/a?b=1&c=2"} in files
        assert any(x.get("name") == "scan.png" for x in files) and not any("fremd" in str(x) for x in files)
        assert (await server.suche("bio diffusion"))["anzahl"] == 1 and (await server.suche("gibtsnicht"))["anzahl"] == 0
        assert [x["was"] for x in await server.bewertungen(1)] == ["Test 1"]
        assert (await server.benachrichtigungen())[0]["gelesen"] is False
    go(run())


def test_datei_ueber_moodle(tmp_path):
    use(Fake(), tmp_path)

    async def run():
        fid = (await server.neue_materialien())["neu"][0]["datei_id"]
        r = await server.datei_lesen(fid)
        assert "Diffusion" in r["text"] and "Gescannte Aufgabe zwei" in r["text"] and r["hinweis"] == "Weiter mit ab_seite=5."
        for bad in ("http://fremd/a.pdf", "/pluginfile.php/../../config.php", "/webservice/rest/server.php"):
            with pytest.raises(client.MoodleError, match="Ungültige"):
                await server.datei_lesen(bad)
        with pytest.raises(client.MoodleError, match="nicht gelesen"):
            await server.datei_lesen("/pluginfile.php/1/kaputt.docx")
    go(run())


@pytest.mark.parametrize("name,part", [("text.docx", "Zwei & drei"), ("bild.docx", "Gescannte Aufgabe"), ("scan.png", "Gescannte Aufgabe"), ("tabelle.xlsx", "Wort | 42")])
def test_formate(name, part):
    assert part in reader.read_file(name, FILES[name])[0]


def test_folien_reihenfolge():
    t = reader.read_file("folien.pptx", FILES["folien.pptx"])[0]
    assert t.index("Nummer 2") < t.index("Nummer 10")


def test_unbekannter_typ():
    with pytest.raises(client.MoodleError):
        reader.read_file("film.mp4", b"x")


def test_falsches_passwort_nur_ein_versuch(tmp_path):
    f = Fake()
    use(f, tmp_path, passwort="falsch")

    async def run():
        for _ in range(3):
            with pytest.raises(client.MoodleError, match="falsch") as e:
                await server.kurse()
            assert "pw" not in str(e.value)
    go(run())
    assert f.logins == 1


def test_abgelaufener_token_wird_erneuert(tmp_path):
    f = Fake()
    use(f, tmp_path).token = "alt"
    assert go(server.kurse())[0]["name"] == "Bio & EF"
    assert oct((tmp_path / "token.json").stat().st_mode)[-3:] == "600"


def test_sso_link(tmp_path):
    f = Fake()
    use(f, tmp_path, benutzername="", passwort="", token=sso("good"))
    assert go(server.status())["verbunden"] and f.logins == 0


def test_weiterleitung_schickt_nichts_weiter(tmp_path):
    f = Fake("/moodle")
    use(f, tmp_path, moodle_url=f.url.replace("/moodle", "/weg"))
    with pytest.raises(client.MoodleError, match="anderes.example"):
        go(server.kurse())


def test_nur_https_und_nur_erlaubtes(tmp_path, monkeypatch):
    m = use(Fake(), tmp_path)
    with pytest.raises(client.MoodleError):
        go(m.call("mod_assign_submit_for_grading"))
    monkeypatch.delenv("ALLOW_HTTP")
    with pytest.raises(client.MoodleError, match="https"):
        client.Moodle({"moodle_url": "http://x.de"}, tmp_path)


def test_werkzeuge_sind_lesend():
    tools = go(server.app.list_tools())
    assert len(tools) == 12 and all(t.annotations.readOnlyHint and t.description for t in tools)
    assert "datei_id" in next(t for t in tools if t.name == "moodle_datei_lesen").inputSchema["properties"]


def test_statusseite_nur_ueber_home_assistant(tmp_path):
    use(Fake(), tmp_path)

    async def get(ip):
        out = []

        async def send(m):
            out.append(m)
        await server.web({"type": "http", "client": (ip, 1)}, None, send)
        return out
    assert go(get("10.0.0.9"))[0]["status"] == 403
    use(Fake(), tmp_path)
    ok = go(get(server.INGRESS))
    assert ok[0]["status"] == 200 and "verbunden" in ok[1]["body"].decode()


def test_wartung_sperrt_anmeldung_nicht(tmp_path):
    f = Fake()
    use(f, tmp_path)
    f.login_error = "sitemaintenance"
    with pytest.raises(client.MoodleError, match="gewartet"):
        go(server.kurse())
    f.login_error = None
    server.moodle.http = client.httpx.AsyncClient()
    assert go(server.kurse())


def test_langsamer_kurs_kostet_nicht_den_rest(tmp_path, monkeypatch):
    f = Fake()
    f.over["core_enrol_get_users_courses"] = [{"id": i, "fullname": f"Kurs {i}"} for i in range(6)]
    f.slow = lambda fn, q: 3 if q.get("courseid") == "2" else 0
    use(f, tmp_path)
    monkeypatch.setattr(server, "left", lambda total: 1.5)
    begin = time.monotonic()
    r = go(server.neue_materialien())
    assert r["anzahl"] == 5 and "1 von 6" in r["nicht_lesbar"][0] and time.monotonic() - begin < 2.8


def test_aufgaben_ohne_status_bleiben_sichtbar(tmp_path):
    f = Fake()
    f.over["mod_assign_get_assignments"] = {"courses": [{"id": 1, "fullname": "Bio", "assignments": [
        {"id": 1, "cmid": 1, "name": "A", "duedate": NOW + 10, "cutoffdate": NOW + 99},
        {"id": 2, "cmid": 2, "name": "B", "duedate": NOW + 20, "nosubmissions": 1}]}]}
    f.off = {"mod_assign_get_submission_status"}
    use(f, tmp_path)
    a, b = go(server.aufgaben())["aufgaben"]
    assert a["abgegeben"] == "unbekannt" and a["abgabe_moeglich_bis"] and b["abgegeben"] == "keine Online-Abgabe"


def test_verlaengerte_frist(tmp_path):
    f = Fake()
    f.over["mod_assign_get_submission_status"] = {"lastattempt": {"extensionduedate": NOW + 500000}}
    use(f, tmp_path)
    a, = go(server.aufgaben())["aufgaben"]
    assert a["verlaengert_bis"] and a["abgegeben"] is False


def test_quiz_id_verdeckt_kein_anderes_quiz(tmp_path):
    f = Fake()
    f.over["core_calendar_get_action_events_by_timesort"] = {"events": [
        {"name": "Anderes Quiz", "timesort": NOW + 50, "modulename": "quiz", "instance": 1}]}
    use(f, tmp_path)
    assert "Quiz: Zellen" in [x["was"] for x in go(server.fristen())["fristen"]]


def test_unerwartete_antwort_ist_verstaendlich(tmp_path):
    f = Fake()
    f.over["mod_assign_get_assignments"] = {"anders": 1}
    use(f, tmp_path)
    assert "unerwartet" in go(server.ueberblick())["aufgaben"]["nicht_abrufbar"]
    f.over["core_webservice_get_site_info"] = None
    use(f, tmp_path)
    with pytest.raises(client.MoodleError, match="leere Antwort"):
        go(server.status())


def test_grosser_kurs_wird_gekuerzt(tmp_path):
    f = Fake()
    f.over["core_course_get_contents"] = [{"name": f"Woche {w}", "modules": [
        {"name": f"Blatt {w}-{i}", "modname": "resource", "description": "Text " * 400, "uservisible": i != 0, "availabilityinfo": "Ab Montag",
         "dates": [{"label": "Fällig:", "timestamp": NOW}], "contents": [f.file(f"b{i}.pdf")]} for i in range(30)]} for w in range(1, 9)]
    use(f, tmp_path)

    async def run():
        alles = await server.kurs_inhalt(1)
        assert "abschnitt" in alles[0]["hinweis"] and len(alles) == 9 and len(str(alles)) < 60000
        teil, = await server.kurs_inhalt(1, "woche 3")
        assert teil["inhalte"][0]["gesperrt"] == "Ab Montag" and teil["inhalte"][1]["dateien"][0]["datei_id"] and teil["inhalte"][1]["termine"]
        assert "gesperrt" not in teil["inhalte"][1]
    go(run())


@pytest.mark.parametrize("status", [200, 403])
def test_datei_mit_abgelaufenem_token(tmp_path, status):
    f = Fake()
    f.file_status = status
    use(f, tmp_path).token = "alt"
    assert "Zwei & drei" in go(server.datei_lesen("/pluginfile.php/1/text.docx"))["text"] and f.logins == 1


def test_moodle_seite_behaelt_links(tmp_path, monkeypatch):
    monkeypatch.setitem(FILES, "index.html", "<p>Schau <a href='https://example.org/v'>das Video</a></p>".encode())
    use(Fake(), tmp_path)
    r = go(server.datei_lesen("/pluginfile.php/1/mod_page/content/index.html"))
    assert r["text"] == "Schau das Video" and r["links"] == [{"link": "https://example.org/v"}]
    assert server.title({"filename": "index.html", "content": "Kapitel 1"}) == "Kapitel 1" and server.title({"filename": "index.html"}) == "index.html"


def test_word_ohne_muell():
    xml = ("<w:p><wp:posOffset>123456</wp:posOffset><mc:Choice><w:t>Kasten</w:t></mc:Choice><mc:Fallback><w:t>Kasten</w:t></mc:Fallback>"
           "<w:instrText xml:space='preserve'> HYPERLINK x </w:instrText><w:delText>weg</w:delText><w:t>eins</w:t><w:br/><w:t>zwei</w:t></w:p>" + "<w:t>y</w:t>" * 300)
    t = reader.read_file("a.docx", zipped({"word/document.xml": xml}))[0]
    assert t.startswith("Kasteneins\nzwei") and not any(x in t for x in ("123456", "HYPERLINK", "weg")) and t.count("Kasten") == 1


@pytest.mark.parametrize("name,raw,part", [
    ("a.txt", "Übung für Größen".encode("cp1252"), "Übung für Größen"), ("a.txt", "Übung".encode("utf-16"), "Übung"),
    ("Arbeitsblatt", FILES["text.docx"], "Zwei & drei"), ("Blatt Nr. 3", FILES["Blatt ä #1.pdf"], "Diffusion"),
    ("blatt.docm", FILES["text.docx"], "Zwei & drei"), ("foto", FILES["scan.png"], "Gescannte")])
def test_seltsame_dateien(name, raw, part):
    assert part in reader.read_file(name, raw)[0]


def test_kaputte_und_geschuetzte_pdfs():
    from reportlab.lib.pdfencrypt import StandardEncryption
    from reportlab.pdfgen import canvas
    b = io.BytesIO()
    c = canvas.Canvas(b, encrypt=StandardEncryption("geheim"))
    c.drawString(50, 700, "x")
    c.save()
    for raw, msg in ((b.getvalue(), "Passwort"), (b"%PDF-1.4 kaputt", "beschädigt"), (b"", "leer")):
        with pytest.raises(client.MoodleError, match=msg):
            reader.read_file("a.pdf", raw)


def test_rtf():
    raw = (rb"{\rtf1\ansi{\fonttbl{\f0 Arial;}}{\*\generator Word;}\uc1 \'dcbung f\u252?r alle\par Zeile {\b zwei}"
           rb"\tab \{x\}\par \u-10179?\u-8704?{\pict 89504e47}}")
    for name in ("a.rtf", "alt.doc"):
        assert reader.read_file(name, raw)[0] == "Übung für alle\nZeile zwei\t{x}\n\U0001f600"


def test_excel_leere_zellen_und_word_fussnoten():
    assert "\n |  | 7" in reader.read_file("tabelle.xlsx", FILES["tabelle.xlsx"])[0]
    raw = zipped({"word/document.xml": "<w:p><w:t>Text</w:t></w:p>", "word/footnotes.xml": "<w:p><w:t>Fußnote</w:t></w:p>"})
    assert reader.read_file("a.docx", raw)[0] == "Text\nFußnote"


def test_datei_im_zip(tmp_path, monkeypatch):
    monkeypatch.setitem(FILES, "alles.zip", zipped({"Woche 1/": "", "Woche 1/text.docx": FILES["text.docx"], "__MACOSX/x": "", "boese.txt": "ok"}))
    use(Fake(), tmp_path)

    async def run():
        t = (await server.datei_lesen("/pluginfile.php/1/alles.zip"))["text"]
        assert t.splitlines()[1:] == ["Woche 1/text.docx", "boese.txt"]
        r = await server.datei_lesen("/pluginfile.php/1/alles.zip", im_zip="Woche 1/text.docx")
        assert r["name"] == "text.docx" and "Zwei & drei" in r["text"]
        with pytest.raises(client.MoodleError, match="nicht im ZIP"):
            await server.datei_lesen("/pluginfile.php/1/alles.zip", im_zip="../../etc/passwd")
    go(run())


def test_gleiche_abfrage_nur_einmal_und_laedt_weiter(tmp_path):
    f = Fake()
    f.slow = lambda fn, q: 0.5 if fn == "core_course_get_contents" else 0
    m = use(f, tmp_path)

    async def run():
        await m.courses()
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(m.cached("core_course_get_contents", courseid=1), 0.1)
        await asyncio.gather(*(m.cached("core_course_get_contents", courseid=1) for _ in range(3)))
        assert f.calls.count("core_course_get_contents") == 1 and not m.running
        f.off = {"mod_quiz_get_quizzes_by_courses"}
        for _ in range(2):  # Fehler werden nicht gemerkt
            with pytest.raises(client.MoodleError):
                await m.cached("mod_quiz_get_quizzes_by_courses")
        assert f.calls.count("mod_quiz_get_quizzes_by_courses") == 2
    go(run())


def test_excel_datum_und_blattnamen():
    raw = zipped({
        "xl/workbook.xml": "<w xmlns='u'><sheets><sheet name='Termine'/></sheets></w>",
        "xl/styles.xml": "<s xmlns='u'><numFmts><numFmt numFmtId='164' formatCode='dd.mm.yyyy'/><numFmt numFmtId='165' formatCode='0.0 &quot;Tage&quot;'/></numFmts>"
                         "<cellXfs><xf numFmtId='0'/><xf numFmtId='164'/><xf numFmtId='165'/><xf numFmtId='20'/></cellXfs></s>",
        "xl/worksheets/sheet1.xml": "<w xmlns='u'><row><c s='1'><v>46365</v></c><c s='2'><v>46365</v></c><c s='3'><v>0.5</v></c><c s='0'><v>3</v></c></row></w>"})
    t = reader.read_file("a.xlsx", raw)[0]
    assert "Termine" in t and t.endswith("09.12.2026 | 46365 | 12:00 | 3")


@pytest.mark.parametrize("name,part,xml,want", [
    ("a.docx", "word/document.xml", "<w:tr><w:tc><w:p><w:t>A</w:t></w:p></w:tc><w:tc><w:p><w:t>B</w:t></w:p></w:tc></w:tr><w:p><w:t>C</w:t></w:p>", "A | B | \nC"),
    ("a.ods", "content.xml", "<office:automatic-styles><n:text>-</n:text></office:automatic-styles><table:table-row><table:table-cell a='1'><text:p>A</text:p></table:table-cell>"
     "<table:table-cell table:number-columns-repeated=\"2\"/><table:table-cell><text:p>B</text:p></table:table-cell>"
     "<table:table-cell table:number-columns-repeated=\"16380\"/></table:table-row><table:table-row/>", "A |  |  | B |")])
def test_tabellen_bleiben_zeilen(name, part, xml, want):
    assert reader.read_file(name, zipped({part: xml}))[0] == want
