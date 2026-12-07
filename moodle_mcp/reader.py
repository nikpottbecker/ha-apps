"""Macht aus Arbeitsblättern Text. Scans und Fotos laufen durch die Texterkennung."""
import io
import re
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from client import MoodleError, plain

MAX_TEXT, PDF_PAGES, OCR_PAGES, BUDGET = 30000, 15, 3, 9
OFFICE = ("docx", "pptx", "xlsx", "odt", "odp", "ods")
IMAGES = ("png", "jpg", "jpeg", "webp", "tif", "tiff", "bmp", "gif")


def run(*cmd, timeout=10):
    return subprocess.run(cmd, capture_output=True, timeout=timeout, check=True).stdout.decode("utf-8", "replace")


def decode(raw):
    """Textdateien aus Windows sind oft nicht UTF-8. Ohne das gehen Umlaute kaputt."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


def kind(name, raw):
    """Dateityp aus Endung und Inhalt. Der Inhalt gewinnt, wenn die Endung fehlt oder nicht stimmt."""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    ext = {"docm": "docx", "dotx": "docx", "pptm": "pptx", "ppsx": "pptx", "xlsm": "xlsx"}.get(ext, ext)
    if b"%PDF-" in raw[:1024] and ext not in OFFICE + ("txt", "md", "csv", "html", "htm", "zip"):
        return "pdf"
    if raw[:4] == b"PK\x03\x04" and ext not in OFFICE:
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                names = set(z.namelist())
        except zipfile.BadZipFile:
            return ext
        for part, real in (("word/document.xml", "docx"), ("ppt/presentation.xml", "pptx"), ("xl/workbook.xml", "xlsx")):
            if part in names:
                return real
    if not ext or ext in IMAGES:
        for magic, real in ((b"\x89PNG", "png"), (b"\xff\xd8\xff", "jpg"), (b"GIF8", "gif")):
            if raw.startswith(magic):
                return real
    return ext


def ocr(path, timeout=9):
    return run("tesseract", str(path), "-", "-l", "deu+eng+spa", "--psm", "1", timeout=timeout).strip()


def pdfinfo(path):
    try:
        return run("pdfinfo", path)
    except subprocess.CalledProcessError as e:
        if b"password" in (e.stderr or b"").lower():
            raise MoodleError("Das PDF ist mit einem Passwort geschützt. Bitte in Moodle öffnen.") from None
        raise MoodleError("Das PDF ist beschädigt. Bitte in Moodle öffnen.") from None


def pdf(raw, start):
    with tempfile.TemporaryDirectory() as t:
        p = t + "/a.pdf"
        Path(p).write_bytes(raw)
        m = re.search(r"Pages:\s+(\d+)", pdfinfo(p))
        pages = int(m[1]) if m else 1
        if start > pages:
            return "", f"Die Datei hat nur {pages} Seiten."
        out, done, scans, begin = [], start - 1, 0, time.monotonic()
        for n in range(start, min(pages, start + PDF_PAGES - 1) + 1):
            if out and time.monotonic() - begin > BUDGET:
                break
            try:
                text = run("pdftotext", "-layout", "-f", str(n), "-l", str(n), p, "-").strip()
            except subprocess.SubprocessError:  # eine kaputte Seite soll nicht die ganze Datei kosten
                text = ""
            if len(text) < 30:
                if scans >= OCR_PAGES:
                    break
                scans += 1
                try:
                    run("pdftoppm", "-scale-to", "2000", "-gray", "-png", "-singlefile", "-f", str(n), "-l", str(n), p, t + "/s", timeout=7)
                    text = "(per Texterkennung)\n" + (ocr(t + "/s.png") or text)
                except (subprocess.SubprocessError, OSError):
                    text = text or "(Seite nicht lesbar, bitte in Moodle ansehen)"
            if out and sum(map(len, out)) + len(text) > MAX_TEXT:
                break
            out.append(f"--- Seite {n} von {pages} ---\n{text[:MAX_TEXT]}")
            done = n
        return "\n".join(out), f"Weiter mit ab_seite={done + 1}." if done < pages else None


def sheet(z):
    def local(e):
        return e.tag.rsplit("}", 1)[-1]

    def texts(e):
        return "".join(x.text or "" for x in e.iter() if local(x) == "t")
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        shared = [texts(e) for e in ElementTree.fromstring(z.read("xl/sharedStrings.xml"))]
    out = []
    for name in sorted((n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), key=lambda n: int(re.findall(r"\d+", n)[-1])):
        out.append("--- Tabelle ---")
        for row in (e for e in ElementTree.fromstring(z.read(name)).iter() if local(e) == "row"):
            cells = []
            for c in (e for e in row if local(e) == "c"):
                v = next((x.text or "" for x in c if local(x) == "v"), "")
                cells.append(shared[int(v)] if c.get("t") == "s" and v else texts(c) if c.get("t") == "inlineStr" else v)
            if any(cells):
                out.append(" | ".join(cells))
    return "\n".join(out)


def office(raw, ext):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sum(i.file_size for i in z.infolist()) > 150 * 1024 * 1024:
            raise MoodleError("Der Inhalt der Datei ist zu groß.")
        if ext == "xlsx":
            return sheet(z)
        if ext == "pptx":
            names = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                           key=lambda n: int(re.findall(r"\d+", n)[-1]))
        else:
            names = ["word/document.xml"] if ext == "docx" else ["content.xml"]
        parts = []
        for i, n in enumerate(names, 1):
            xml = z.read(n).decode("utf-8", "replace")
            # Doppelte Textfelder, gelöschter Text, Feldbefehle und Positionsangaben sind kein Inhalt.
            xml = re.sub(r"(?s)<(mc:Fallback|w:delText|w:instrText|wp:posOffset|wp:align|wp14:pct\w+|text:tracked-changes|office:annotation)\b(?:[^>]*/>|[^>]*>.*?</\1>)", "", xml)
            xml = re.sub(r"<(w:tab|text:tab)\s*/>", "\t", xml)
            xml = re.sub(r"<text:s\b[^>]*/>", " ", xml)
            xml = re.sub(r"<(w:br|w:cr|a:br|text:line-break)\b[^>]*>", "<br>", xml)
            xml = re.sub(r"</w:tc>", " | ", xml)
            text = plain(re.sub(r"</(w:p|a:p|text:p|text:h|w:tr)>", "<br>", xml))
            parts.append(f"--- Folie {i} ---\n{text}" if ext == "pptx" else text)
        text = "\n".join(parts)
        if len(text) < 300:  # Arbeitsblatt besteht wohl nur aus eingefügten Bildern
            pics = sorted((i for i in z.infolist() if "media/" in i.filename or i.filename.startswith("Pictures/")),
                          key=lambda i: -i.file_size)
            begin = time.monotonic()
            for i in pics[:OCR_PAGES]:
                if i.filename.rsplit(".", 1)[-1].lower() in IMAGES and time.monotonic() - begin < BUDGET:
                    try:
                        text += "\n(Bild, per Texterkennung)\n" + image(z.read(i), i.filename.rsplit(".", 1)[-1])
                    except subprocess.SubprocessError:
                        pass
        return text


def image(raw, ext):
    with tempfile.NamedTemporaryFile(suffix="." + ext.lower()) as f:
        f.write(raw)
        f.flush()
        return ocr(f.name)


def read_file(name, raw, start=1):
    """Gibt (Text, Hinweis) zurück."""
    if not raw:
        raise MoodleError("Die Datei ist leer.")
    ext = kind(name, raw)
    if ext == "pdf":
        return pdf(raw, start)
    if ext in OFFICE:
        text = office(raw, ext)
    elif ext == "doc":
        with tempfile.NamedTemporaryFile(suffix=".doc") as f:
            f.write(raw)
            f.flush()
            text = run("antiword", "-m", "UTF-8.txt", f.name)
    elif ext in IMAGES:
        text = "(per Texterkennung)\n" + image(raw, ext)
    elif ext in ("html", "htm"):
        text = plain(decode(raw))
    elif ext in ("txt", "csv", "md"):
        text = decode(raw)
    elif ext == "zip":
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            text = "Das ZIP enthält:\n" + "\n".join(z.namelist()[:200])
    else:
        raise MoodleError(f"Dateien {'vom Typ .' + ext if ext else 'ohne Endung'} kann ich nicht lesen. Bitte in Moodle öffnen.")
    part = text[(start - 1) * MAX_TEXT:start * MAX_TEXT]
    return part, f"Weiter mit ab_seite={start + 1}." if len(text) > start * MAX_TEXT else None
