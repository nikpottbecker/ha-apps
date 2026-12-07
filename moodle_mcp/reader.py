"""Macht aus Arbeitsblättern Text. Scans und Fotos laufen durch die Texterkennung.

Jede Funktion bekommt eine Frist (time.monotonic()). Was bis dahin nicht fertig ist, wird beim nächsten
Aufruf mit ab_seite fortgesetzt, damit kein Werkzeugaufruf das Zeitlimit von Home Assistant reißt.
"""
import io
import re
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image, ImageOps, UnidentifiedImageError

from client import MoodleError, plain

try:  # HEIC-Fotos vom iPhone
    import pillow_heif
    pillow_heif.register_heif_opener()
except ImportError:  # pragma: no cover
    pass

MAX_TEXT, PDF_PAGES, OCR_PAGES = 20000, 15, 3
IMAGES = ("png", "jpg", "jpeg", "webp", "tif", "tiff", "bmp", "gif", "heic", "heif")
OFFICE = ("docx", "pptx", "xlsx", "odt", "odp", "ods", "docm", "pptm", "xlsm")
Image.MAX_IMAGE_PIXELS = 80_000_000  # Schutz vor "Bildbomben"
BROKEN = "Die Datei ist beschädigt und lässt sich nicht lesen. Bitte in Moodle öffnen."


class OutOfTime(Exception):
    pass


def run(*cmd, deadline, cap=20):
    timeout = min(cap, deadline - time.monotonic())
    if timeout < 0.5:
        raise OutOfTime
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout, check=True).stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        raise OutOfTime from None


def ocr(path, deadline):
    """Erkennt zuerst die Lage (Scan quer oder kopfüber) und liest dann den Text."""
    try:
        osd = run("tesseract", str(path), "-", "--psm", "0", deadline=deadline, cap=6)
        turn = int(re.search(r"Rotate:\s*(\d+)", osd)[1])
        if turn:
            with Image.open(path) as im:
                im.rotate(-turn, expand=True).save(path)
    except (subprocess.CalledProcessError, TypeError):  # zu wenig Text für die Lageerkennung
        pass
    return run("tesseract", str(path), "-", "-l", "deu+eng+spa", "--psm", "1", deadline=deadline).strip()


def scanned(text):
    if not text.strip():
        return "(Kein Text erkannt. Vermutlich ein Bild, eine Zeichnung oder ein Diagramm: bitte in Moodle ansehen.)"
    return "(per Texterkennung)\n" + text


def image(raw, deadline):
    """Dreht Handyfotos richtig herum, verkleinert sie und liest den Text."""
    try:
        with Image.open(io.BytesIO(raw)) as im:
            im.seek(0)
            im = ImageOps.exif_transpose(im).convert("L")
    except Image.DecompressionBombError:
        raise MoodleError("Das Bild ist zu groß für die Texterkennung.") from None
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise MoodleError("Das Bild ist beschädigt oder hat ein unbekanntes Format.") from None
    if max(im.size) > 2600:
        im.thumbnail((2600, 2600))
    elif max(im.size) < 1000:  # kleine Bilder liest Tesseract schlecht
        im = im.resize((im.width * 2, im.height * 2))
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        im.save(f, "PNG")
        f.flush()
        return ocr(f.name, deadline)


def pdf(raw, start, deadline):
    with tempfile.TemporaryDirectory() as t:
        p = t + "/a.pdf"
        Path(p).write_bytes(raw)
        try:
            info = run("pdfinfo", p, deadline=deadline, cap=8)
        except subprocess.CalledProcessError as e:
            if b"password" in e.stderr.lower():
                raise MoodleError("Die PDF ist mit einem Passwort geschützt. Bitte in Moodle öffnen.") from None
            raise MoodleError(BROKEN) from None
        m = re.search(r"Pages:\s+(\d+)", info)
        pages = int(m[1]) if m else 1
        if start > pages:
            return "", f"Die Datei hat nur {pages} Seiten."
        out, done, scans = [], start - 1, 0
        for n in range(start, min(pages, start + PDF_PAGES - 1) + 1):
            if out and deadline - time.monotonic() < 3:
                break
            try:
                text = run("pdftotext", "-layout", "-f", str(n), "-l", str(n), p, "-", deadline=deadline, cap=8).strip()
            except subprocess.CalledProcessError:
                text = ""
            except OutOfTime:
                break
            if len(text) < 30:
                if scans >= OCR_PAGES:
                    break
                scans += 1
                try:
                    run("pdftoppm", "-scale-to", "2000", "-gray", "-png", "-singlefile", "-f", str(n), "-l", str(n), p, t + "/s",
                        deadline=deadline, cap=8)
                    text = scanned(ocr(t + "/s.png", deadline) or text)
                except OutOfTime:
                    if out:
                        break
                    text = "(Texterkennung für diese Seite dauert zu lange, bitte in Moodle ansehen)"
                except subprocess.SubprocessError:
                    text = text or "(Seite nicht lesbar, bitte in Moodle ansehen)"
            if out and sum(map(len, out)) + len(text) > MAX_TEXT:
                break
            out.append(f"--- Seite {n} von {pages} ---\n{text[:MAX_TEXT]}")
            done = n
        return "\n".join(out), f"Weiter mit ab_seite={done + 1}." if done < pages else None


def col(ref):
    n = 0
    for ch in re.match(r"[A-Z]*", ref or "")[0]:
        n = n * 26 + ord(ch) - 64
    return n - 1


def sheet(z, limit, deadline):
    """Tabellen zeilenweise lesen (große Excel-Dateien brauchen sonst viel Speicher und Zeit). Hört auf, sobald
    `limit` Zeichen da sind oder die Zeit knapp wird."""
    def local(e):
        return e.tag.rsplit("}", 1)[-1]

    def texts(e):
        return "".join(x.text or "" for x in e.iter() if local(x) == "t")

    def each(name, tag):
        with z.open(name) as f:
            for _, e in ElementTree.iterparse(f):
                if local(e) == tag:
                    yield e
                    e.clear()
    shared = [texts(e) for e in each("xl/sharedStrings.xml", "si")] if "xl/sharedStrings.xml" in z.namelist() else []
    titles = []
    if "xl/workbook.xml" in z.namelist():
        titles = [e.get("name") for e in ElementTree.fromstring(z.read("xl/workbook.xml")).iter() if local(e) == "sheet"]
    names = sorted((n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)),
                   key=lambda n: int(re.findall(r"\d+", n)[-1]))
    out, size = [], 0
    for i, name in enumerate(names):
        out.append(f"--- Tabelle {titles[i] if len(titles) == len(names) else i + 1} ---")
        for n, row in enumerate(each(name, "row")):
            cells = []
            for c in (e for e in row if local(e) == "c"):
                v = next((x.text or "" for x in c if local(x) == "v"), "")
                v = shared[int(v)] if c.get("t") == "s" and v else texts(c) if c.get("t") == "inlineStr" else v
                at = col(c.get("r"))
                cells += [""] * max(0, at - len(cells))  # leere Zellen: Spalten bleiben an ihrem Platz
                cells.append(v)
            if any(cells):
                out.append(" | ".join(cells).rstrip(" |"))
                size += len(out[-1]) + 1
            if size > limit:
                return "\n".join(out)
            if n % 500 == 0 and time.monotonic() > deadline:
                if size <= limit - MAX_TEXT:
                    raise OutOfTime
                return "\n".join(out) + "\n(Die Tabelle ist sehr groß. Den Rest bitte in Moodle ansehen.)"
    return "\n".join(out)


def word_xml(xml):
    xml = re.sub(r"(?s)<mc:Fallback>.*?</mc:Fallback>", "", xml)  # Textfelder stehen sonst doppelt drin
    xml = re.sub(r"(?s)<w:(delText|instrText)\b[^>]*>.*?</w:\1>", "", xml)  # gelöschter Text, Feldbefehle
    xml = re.sub(r"<(w:tab|text:tab)\b[^>]*/>", "\t", xml)
    xml = re.sub(r"<w:br\b[^>]*/>|<text:line-break/>", "<br>", xml)
    return re.sub(r"</w:tc>", " | ", xml)


def office(raw, ext, deadline, limit=10**9):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sum(i.file_size for i in z.infolist()) > 150 * 1024 * 1024:
            raise MoodleError("Der Inhalt der Datei ist zu groß.")
        if ext.startswith("xls"):
            return sheet(z, limit, deadline)
        if ext.startswith("ppt"):
            names = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                           key=lambda n: int(re.findall(r"\d+", n)[-1]))
        elif ext.startswith("doc"):
            names = ["word/document.xml"] + [n for n in ("word/footnotes.xml", "word/endnotes.xml") if n in z.namelist()]
        else:
            names = ["content.xml"]
        parts = []
        for i, n in enumerate(names, 1):
            xml = word_xml(z.read(n).decode("utf-8", "replace"))
            text = plain(re.sub(r"</(w:p|a:p|text:p|text:h|w:tr|table:table-row)>", "<br>", xml))
            if ext.startswith("ppt"):
                text = f"--- Folie {i} ---\n{text}"
            elif "notes" in n and text:
                text = "--- Fußnoten ---\n" + text
            parts.append(text)
        text = "\n".join(p for p in parts if p)
        if len(text) < 300:  # Arbeitsblatt besteht wohl nur aus eingefügten Bildern
            pics = sorted((i for i in z.infolist() if "media/" in i.filename or i.filename.startswith("Pictures/")),
                          key=lambda i: -i.file_size)
            for i in [i for i in pics if i.filename.rsplit(".", 1)[-1].lower() in IMAGES][:OCR_PAGES]:
                if deadline - time.monotonic() < 3:
                    break
                try:
                    text += "\n(Bild, per Texterkennung)\n" + image(z.read(i), deadline)
                except (subprocess.SubprocessError, OutOfTime, MoodleError):
                    pass
        return text


def rtf(raw):
    t = raw.decode("latin-1")
    t = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: bytes([int(m[1], 16)]).decode("cp1252", "replace"), t)
    t = re.sub(r"\\u(-?\d+)\??", lambda m: chr(int(m[1]) % 65536), t)
    t = re.sub(r"\{\\\*[^{}]*\}|\{\\(fonttbl|colortbl|stylesheet|info)[^{}]*(\{[^{}]*\}[^{}]*)*\}", "", t)
    t = re.sub(r"\\(par|line)\b ?", "\n", t)
    t = re.sub(r"\\tab\b ?", "\t", t)
    t = re.sub(r"\\[a-zA-Z]+-?\d* ?|[{}]", "", t)
    return re.sub(r"\n\s*\n+", "\n", t).strip()


def decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")  # Textdateien aus Windows


def sniff(name, raw):
    """Dateiart aus Namen, notfalls aus dem Inhalt (Dateien ohne oder mit falscher Endung)."""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if b"%PDF-" in raw[:1024]:
        return "pdf"
    if raw[:4] == b"PK\x03\x04" and ext not in OFFICE:
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                n = z.namelist()
                mime = z.read("mimetype").decode(errors="replace") if "mimetype" in n else ""
        except (zipfile.BadZipFile, KeyError, OSError):
            return ext
        for marker, kind in (("word/document.xml", "docx"), ("xl/workbook.xml", "xlsx"), ("ppt/presentation.xml", "pptx")):
            if marker in n:
                return kind
        for marker, kind in (("text", "odt"), ("spreadsheet", "ods"), ("presentation", "odp")):
            if mime.endswith(marker):
                return kind
        return "zip"
    if raw[:4] == b"\xd0\xcf\x11\xe0" and ext not in ("doc", "xls", "ppt"):
        return "doc"
    if raw[:5] == b"{\\rtf":
        return "rtf"
    if ext not in IMAGES and (raw[:8] == b"\x89PNG\r\n\x1a\n" or raw[:3] == b"\xff\xd8\xff" or raw[4:12] in (b"ftypheic", b"ftypmif1")):
        return "png"
    return ext


def read_file(name, raw, start=1, deadline=None):
    """Gibt (Text, Hinweis) zurück."""
    deadline = deadline or time.monotonic() + 20
    if not raw:
        raise MoodleError("Die Datei ist leer.")
    ext = sniff(name, raw)
    if ext == "pdf":
        return pdf(raw, start, deadline)
    if ext in OFFICE:
        try:
            text = office(raw, ext, deadline, start * MAX_TEXT + 1)
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, EOFError):
            raise MoodleError(BROKEN) from None
    elif ext == "doc":
        with tempfile.NamedTemporaryFile(suffix=".doc") as f:
            f.write(raw)
            f.flush()
            try:
                text = run("antiword", "-m", "UTF-8.txt", f.name, deadline=deadline, cap=10)
            except subprocess.CalledProcessError:
                raise MoodleError("Diese alte Office-Datei kann ich nicht lesen. Bitte in Moodle öffnen.") from None
    elif ext in ("xls", "ppt", "pps"):
        raise MoodleError(f"Das alte Format .{ext} kann ich nicht lesen. Bitte in Moodle öffnen.")
    elif ext in IMAGES:
        text = scanned(image(raw, deadline))
    elif ext in ("html", "htm"):
        text = plain(decode(raw))
    elif ext in ("txt", "csv", "md", "text"):
        text = decode(raw)
    elif ext == "rtf":
        text = rtf(raw)
    elif ext == "zip":
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                text = "Das ZIP enthält (einzeln in Moodle öffnen):\n" + "\n".join(
                    i.filename for i in z.infolist()[:200] if not i.is_dir())
        except zipfile.BadZipFile:
            raise MoodleError(BROKEN) from None
    else:
        kind = f"vom Typ .{ext}" if ext else "dieser Art"
        raise MoodleError(f"Dateien {kind} kann ich nicht lesen. Bitte in Moodle öffnen.")
    part = text[(start - 1) * MAX_TEXT:start * MAX_TEXT]
    return part, f"Weiter mit ab_seite={start + 1}." if len(text) > start * MAX_TEXT else None
