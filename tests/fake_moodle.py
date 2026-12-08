"""Nachgebautes Moodle für die Tests. Alle Daten sind erfunden."""
import base64
import io
import json
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

NOW = int(time.time())


def picture(fmt="PNG", turn=0, scale=1, exif_turn=False):
    im = Image.new("RGB", (1200, 400), "white")
    ImageDraw.Draw(im).text((40, 100), "Gescannte Aufgabe zwei", fill=0, font=ImageFont.load_default(size=70))
    if turn:  # echter Scan: eine ganze Seite Text, quer eingelegt
        im = Image.new("RGB", (1240, 1754), "white")
        lines = ["Gescannte Aufgabe zwei", "Lies den Text und beantworte die Fragen.", "Wie entsteht Diffusion im Wasser?",
                 "Beschreibe den Versuch mit eigenen Worten.", "Zeichne eine Skizze in dein Heft."] * 3
        for i, line in enumerate(lines):
            ImageDraw.Draw(im).text((60, 80 + i * 105), line, fill=0, font=ImageFont.load_default(size=44))
        im = im.rotate(turn, expand=True, fillcolor="white")
    if scale != 1:
        im = im.resize((im.width * scale, im.height * scale))
    b, kw = io.BytesIO(), {}
    if exif_turn:  # Handyfoto: Pixel liegen quer, EXIF sagt "um 90 Grad drehen"
        im = im.rotate(90, expand=True)
        ex = Image.Exif()
        ex[0x0112] = 6
        kw["exif"] = ex
    if fmt == "HEIF":
        import pillow_heif
        pillow_heif.register_heif_opener()
    im.save(b, fmt, **kw)
    return b.getvalue()


def zipped(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    return b.getvalue()


def pdf(encrypt=None, turn=0):
    b = io.BytesIO()
    c = canvas.Canvas(b, encrypt=encrypt)
    if turn:
        c.drawImage(ImageReader(io.BytesIO(picture(turn=turn))), 20, 20, 555, 800)
        c.showPage()
        c.save()
        return b.getvalue()
    c.drawString(50, 700, "Arbeitsblatt Diffusion: Beschreibe den Vorgang im Wasserglas.")
    c.showPage()
    for _ in range(5):
        c.drawImage(ImageReader(io.BytesIO(picture())), 50, 400, 500, 170)
        c.showPage()
    c.save()
    return b.getvalue()


FILES = {
    "Blatt ä #1.pdf": pdf(), "scan.png": picture(), "kaputt.docx": b"nix", "film.mp4": b"x", "index.html": b"<p>Osmose ist Diffusion. <a href='https://example.org/o'>Mehr</a></p>",
    "text.docx": zipped({"word/document.xml": "<w:p><w:t>" + "Lange Aufgabe. " * 30 + "</w:t></w:p><w:p><w:t>Zwei &amp; drei</w:t></w:p>"}),
    "bild.docx": zipped({"word/document.xml": "<w:p></w:p>", "word/media/a.png": picture()}),
    "folien.pptx": zipped({f"ppt/slides/slide{i}.xml": f"<a:p><a:t>Folie Nummer {i} {'x' * 300}</a:t></a:p>" for i in (1, 2, 10)}),
    "geschützt.pdf": pdf(encrypt="geheim"), "gedreht.pdf": pdf(turn=90), "halb.pdf": pdf()[:900],
    "foto.heic": picture("HEIF"), "handy.jpg": picture("JPEG", scale=3, exif_turn=True), "ohne_endung": pdf(),
    "windows.txt": "Übung für Größen".encode("cp1252"), "leer.pdf": b"",
    "tabelle.xlsx": zipped({"xl/sharedStrings.xml": "<s xmlns='u'><si><t>Wort</t></si></s>",
                            "xl/worksheets/sheet1.xml": "<w xmlns='u'><row><c t='s'><v>0</v></c><c><v>42</v></c></row></w>"}),
}


class Fake:
    def __init__(self, sub=""):
        self.calls, self.sub, self.logins, self.off, self.mode = [], sub, 0, set(), ""
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("content-length", 0))).decode()
                status, kind, body = fake.answer(unquote(self.path), {k: v[0] for k, v in parse_qs(raw).items()})
                self.send_response(status)
                self.send_header("content-type", kind)
                self.send_header("location", "https://anderes.example/login")
                self.end_headers()
                self.wfile.write(body)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}{sub}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def answer(self, path, q):
        def js(o):
            return 200, "application/json", json.dumps(o).encode()
        if not path.startswith(self.sub + "/") or path.startswith("/weg"):
            return 303, "text/html", b""
        path = path[len(self.sub):]
        if self.mode == "wartung":  # Wartung per Kommandozeile: Moodle liefert nur eine HTML-Seite mit 503
            return 503, "text/html", b"<h1>Wartungsmodus</h1>"
        if self.mode == "kaputt":
            return 500, "text/html", b"Fehler"
        if self.mode == "kein_moodle":
            return 404, "text/html", b"<h1>Not found</h1>"
        if self.mode == "html":
            return 200, "text/html", b"<html>Willkommen auf unserer Schulseite</html>"
        if self.mode == "wartung_ws":  # Wartung über die Moodle-Oberfläche
            return js({"exception": "moodle_exception", "errorcode": "sitemaintenance", "message": "Wartung"}
                      if "token.php" not in path else {"error": "Wartung", "errorcode": "sitemaintenance"})
        if path == "/login/token.php":
            self.logins += 1
            return js({"token": "good"} if q["password"] == "pw" else {"error": "x", "errorcode": "invalidlogin"})
        if "nologin" in path:
            return js([{"error": False, "data": {"enablemobilewebservice": 1, "typeoflogin": 1}}])
        if (q.get("wstoken") or q.get("token")) == "abgelaufen":  # so meldet Moodle einen abgelaufenen Token
            return js({"exception": "webservice_access_exception", "errorcode": "accessexception", "message": "Access control exception"})
        if (q.get("wstoken") or q.get("token")) != "good":
            return js({"exception": "e", "errorcode": "invalidtoken", "message": "bad"})
        if path.startswith("/webservice/pluginfile.php/"):
            return 200, "application/octet-stream", FILES[path.rsplit("/", 1)[-1]]
        fn = q["wsfunction"]
        self.calls.append(fn)
        if self.mode == "filter_haengt" and q.get("moodlewssettingfilter") == "1":
            return js({"exception": "moodle_exception", "errorcode": "ex_unabletolock", "message": "Unable to acquire a lock"})
        if self.mode == "kein_rest":
            return js({"exception": "webservice_access_exception", "errorcode": "accessexception", "message": "Access control exception"})
        return js({"exception": "e", "errorcode": "accessexception"} if fn in self.off else self.data(fn))

    def file(self, name, age=0):
        from urllib.parse import quote
        return {"type": "file", "filename": name, "timemodified": NOW - age * 86400,
                "fileurl": f"{self.url}/webservice/pluginfile.php/9/mod_resource/content/1/{quote(name)}?forcedownload=1"}

    def data(self, fn):
        return {
            "core_webservice_get_site_info": {"userid": 5, "fullname": "Test Kind", "sitename": "Testschule", "release": "4.5", "siteurl": self.url},
            "core_enrol_get_users_courses": [{"id": 1, "fullname": "Bio &amp; EF"}],
            "core_course_get_contents": [{"name": "Woche 1", "summary": "<p>Hallo</p>", "modules": [
                {"name": "Diffusion", "modname": "resource", "url": self.url + "/mod/resource/view.php?id=3",
                 "description": f"<p>Lies <a href='{self.url}/webservice/pluginfile.php/7/intro/scan.png'>das</a> und <a href=\"https://example.org/a?b=1&amp;c=2\">dies</a></p>",
                 "contents": [self.file("Blatt ä #1.pdf"), self.file("text.docx", 30),
                              {"type": "file", "filename": "fremd.pdf", "fileurl": "http://fremd.example/webservice/pluginfile.php/1/a.pdf", "timemodified": NOW}]},
                {"name": "Lernseite Osmose", "modname": "page", "contents": [
                    {"type": "file", "filename": "index.html", "filepath": "/", "timemodified": NOW, "fileurl": f"{self.url}/webservice/pluginfile.php/45/mod_page/content/index.html?forcedownload=1"}]},
                {"name": "Buch Zelle", "modname": "book", "contents": [
                    {"type": "content", "filename": "structure", "fileurl": None,
                     "content": json.dumps([{"title": "Die Zelle", "href": "1/index.html"}, {"title": "Zellkern", "href": "2/index.html"}])},
                    {"type": "file", "filename": "index.html", "filepath": "/2/", "content": "Zellkern", "timemodified": NOW,
                     "fileurl": f"{self.url}/webservice/pluginfile.php/46/mod_book/chapter/2/index.html"},
                    {"type": "file", "filename": "index.html", "filepath": "/1/", "content": "Die Zelle", "timemodified": NOW,
                     "fileurl": f"{self.url}/webservice/pluginfile.php/46/mod_book/chapter/1/index.html"}]},
                {"name": "Fachbegriffe", "modname": "glossary", "instance": 1},
                {"name": "Heft mitbringen!", "modname": "label", "description": "<p>Heft mitbringen!</p>"},
                {"name": "Klausur", "modname": "quiz", "uservisible": False, "availabilityinfo": "<p>Ab 10.12. verfügbar</p>"}]},
                {"name": "Woche 2", "section": 2, "modules": [{"name": f"Blatt {i}", "modname": "resource"} for i in range(45)]}],
            "mod_glossary_get_glossaries_by_courses": {"glossaries": [{"id": 1, "course": 1, "coursemodule": 8, "name": "Fachbegriffe"}]},
            "mod_glossary_get_entries_by_letter": {"count": 2, "entries": [
                {"concept": "Diffusion", "definition": "<p>Ausbreitung von Teilchen.</p>"}, {"concept": "Osmose", "definition": "<p>Durch eine Membran.</p>"}]},
            "mod_glossary_get_entries_by_search": {"count": 1, "entries": [{"concept": "Osmose", "definition": "<p>Durch eine Membran.</p>"}]},
            "mod_assign_get_assignments": {"courses": [{"id": 1, "fullname": "Bio", "assignments": [
                {"id": 3, "cmid": 4, "name": "Abgabe", "duedate": NOW + 90000, "timemodified": NOW, "intro": "<p>Mach das</p>", "introattachments": [self.file("text.docx")]},
                {"id": 8, "cmid": 9, "name": "Uralt", "duedate": NOW - 9000000, "timemodified": 0, "intro": ""},
                {"id": 5, "cmid": 6, "name": "Steckbrief", "duedate": NOW - 90000, "intro": "<p>Fertig</p>"}]}]},
            "core_calendar_get_action_events_by_timesort": {"events": [
                {"name": "Abgabe ist fällig", "timesort": NOW + 90000, "course": {"fullname": "Bio"}, "modulename": "assign", "instance": 3,
                 "url": f"{self.url}/mod/assign/view.php?id=4", "action": {"name": "Abgabe hinzufügen", "actionable": True}}]},
            "mod_quiz_get_quizzes_by_courses": {"quizzes": [{"id": 1, "coursemodule": 77, "course": 1, "name": "Zellen", "timeclose": NOW + 3600}]},
            "mod_forum_get_forums_by_courses": [{"id": 1, "course": 1, "type": "news"}, {"id": 2, "course": 1, "type": "general"}],
            "mod_forum_get_forum_discussions": {"discussions": [
                {"name": "EVA", "userfullname": "Frau Test", "created": NOW - 60, "modified": NOW - 60, "message": "<p>Macht S. 80</p>"},
                {"name": "Alt", "created": 1, "modified": 1, "message": ""}]},
            "message_popup_get_popup_notifications": {"notifications": [{"subject": "Neu", "smallmessage": "Da", "timecreated": NOW, "read": False}]},
            "gradereport_user_get_grade_items": {"usergrades": [{"gradeitems": [
                {"itemname": "Test 1", "gradeformatted": "9,00", "grademax": 10}, {"itemname": "leer", "gradeformatted": "-"},
                {"itemname": "Steckbrief", "itemmodule": "assign", "iteminstance": 5, "gradeformatted": "12,00", "grademax": 15, "feedback": "<p>Gut!</p>"}]}]},
        }[fn]


def sso(token):
    return "moodlemobile://token=" + base64.b64encode(f"abc:::{token}:::geheim".encode()).decode()
