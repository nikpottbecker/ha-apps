"""Zugriff auf Moodle über die offizielle App-Schnittstelle. Nur lesend."""
import asyncio
import base64
import hashlib
import html
import json
import os
import re
import time
from datetime import datetime
from urllib.parse import parse_qs, quote, unquote, urljoin, urlsplit
from zoneinfo import ZoneInfo

import httpx

TZ = ZoneInfo("Europe/Berlin")
MAX_FILE = 40 * 1024 * 1024
# Nur diese Funktionen darf die App aufrufen. Keine davon ändert etwas in Moodle oder löst "angesehen" aus
# (geprüft am Quellcode und am echten Moodle, siehe tests/moodle/). NICHT aufnehmen: mod_assign_get_submission_status
# (löst feedback_viewed aus), gradereport_* (legen beim Lesen Bewertungsaspekte an) und alle *_view_*-Funktionen.
ALLOWED = {
    "core_webservice_get_site_info", "core_enrol_get_users_courses", "core_course_get_contents",
    "mod_assign_get_assignments", "mod_forum_get_forums_by_courses",
    "mod_forum_get_forum_discussions", "mod_quiz_get_quizzes_by_courses",
    "core_calendar_get_action_events_by_timesort", "message_popup_get_popup_notifications",
    "mod_glossary_get_glossaries_by_courses", "mod_glossary_get_entries_by_letter", "mod_glossary_get_entries_by_search",
}


class MoodleError(Exception):
    """Fehler mit verständlicher Meldung (enthält nie Zugangsdaten)."""


WARTUNG = "Moodle ist gerade im Wartungsmodus. Bitte später nochmal versuchen, die App muss dafür nicht neu starten."
OFF_OR_EXPIRED = ("Moodle lehnt den Token ab: Entweder ist er abgelaufen (bitte neuen Token-Link holen und eintragen) "
                  "oder die Schule hat die Schnittstelle für die Moodle-App nicht aktiviert.")
OFF = "Die Schule hat die Schnittstelle für die Moodle-App nicht aktiviert. Nur die Schule kann das ändern."
# Antworten von login/token.php, die sich nicht von allein ändern. Danach kein neuer Versuch mit denselben Daten.
LOGIN = {
    "invalidlogin": "Benutzername oder Passwort falsch, oder die Anmeldung geht nur über eine andere Seite (SSO).",
    "enablewsdescription": OFF, "servicenotavailable": OFF, "servicerequireslogin": OFF,
    "sitepolicynotagreed": "Bitte zuerst im Browser bei Moodle anmelden und den Richtlinien zustimmen.",
    "forcepasswordchangenotice": "Bitte zuerst im Browser bei Moodle anmelden und das Passwort ändern.",
    "passwordisexpired": "Das Moodle-Passwort ist abgelaufen. Bitte im Browser ein neues setzen.",
    "restoredaccountresetpassword": "Bitte zuerst im Browser bei Moodle das Passwort zurücksetzen.",
    "usernotfullysetup": "Bitte zuerst im Browser bei Moodle anmelden und das Profil vervollständigen.",
    "cannotcreatetoken": "Die Schule erlaubt diesem Konto keinen Zugang über die Moodle-App.",
}
# Antworten auf Abfragen, die sich nur im Browser oder durch die Schule beheben lassen.
CALL = {
    "accessexception": "Diese Abfrage ist in eurem Moodle nicht freigegeben.",
    "invalidrecord": "Das gibt es in Moodle nicht (mehr), oder du hast keinen Zugriff darauf.",
    "requireloginerror": "Kein Zugriff auf diesen Kurs.", "coursehidden": "Dieser Kurs ist gerade verborgen.",
    "sitemaintenance": WARTUNG, "servicenotavailable": OFF, "enablewsdescription": OFF,
    "sitepolicynotagreed": LOGIN["sitepolicynotagreed"], "usernotfullysetup": LOGIN["usernotfullysetup"],
    "forcepasswordchangenotice": LOGIN["forcepasswordchangenotice"],
}


def private_write(path, text):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)


def when(ts):
    return datetime.fromtimestamp(ts, TZ).strftime("%d.%m.%Y %H:%M") if ts else None


def plain(text):
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", text or "")
    text = re.sub(r"(?i)<br\s*/?>|</(p|div|li|tr|h\d)>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text)).replace("\xa0", " ")
    return re.sub(r"\n\s*\n+", "\n", text).strip()


def parse_token(value):
    """Nimmt einen Token oder den ganzen Link moodlemobile://token=... an."""
    value = (value or "").strip()
    if "token=" in value:  # auch mitkopierter Text drumherum, z. B. aus der Fehlermeldung des Browsers
        value = unquote(re.search(r"token=([A-Za-z0-9+/=%_-]*)", value)[1])
        try:
            parts = base64.b64decode(value + "=" * (-len(value) % 4)).decode().split(":::")
            value = parts[1]
        except (ValueError, IndexError):
            raise MoodleError("Der eingefügte Token-Link ist unvollständig.") from None
    return value


NOT_MOODLE = "Unter dieser Adresse antwortet kein Moodle. Bitte die Adresse prüfen, mit der du Moodle im Browser öffnest."


def unreachable(url, e):
    host = urlsplit(url).netloc
    if "CERTIFICATE" in str(e).upper():
        return f"Das Sicherheitszertifikat von {host} ist ungültig. Die App verbindet sich deshalb nicht."
    return f"{host} ist nicht erreichbar. Tippfehler in der Adresse, oder ist das Internet weg?"


def check_status(r, url):
    if r.is_redirect:
        host = urlsplit(urljoin(url, r.headers.get("location", ""))).netloc
        raise MoodleError(f"Moodle leitet weiter auf {host}. Bitte die genaue Adresse eintragen, mit der du Moodle im Browser öffnest.")
    if r.status_code == 503:
        raise MoodleError(WARTUNG)
    if r.status_code in (404, 410):
        raise MoodleError(NOT_MOODLE)
    if r.status_code in (401, 403):
        raise MoodleError(f"Moodle verweigert den Zugriff (Status {r.status_code}). Eventuell sperrt die Schule Zugriffe von außen.")
    if r.status_code == 429:
        raise MoodleError("Moodle bremst gerade zu viele Anfragen. Bitte in einer Minute nochmal versuchen.")
    if r.status_code >= 500:
        raise MoodleError(f"Moodle hat gerade einen Serverfehler (Status {r.status_code}). Bitte später nochmal versuchen.")
    if r.status_code != 200:
        raise MoodleError(f"Moodle antwortet mit Status {r.status_code}. Stimmt die Adresse?")


class Moodle:
    def __init__(self, opts, data):
        url = (opts.get("moodle_url") or "").strip().rstrip("/")
        if url and "://" not in url:
            url = "https://" + url
        url = re.sub(r"/(login|my|course)(/.*)?$", "", url.split("?")[0].split("#")[0])
        url = re.sub(r"/index\.php$", "", url).rstrip("/")
        if url and not url.startswith("https://") and not os.environ.get("ALLOW_HTTP"):
            raise MoodleError("Die Moodle-Adresse muss mit https:// beginnen.")
        self.url, self.bases = url, {url} - {""}
        self.user = (opts.get("benutzername") or "").strip()
        self.password = opts.get("passwort") or ""
        self.fixed = self.token = parse_token(opts.get("token"))
        self.blocked = self.info = None
        self.lock, self.memo, self.renewed = asyncio.Lock(), {}, -1e9
        self.http = httpx.AsyncClient(timeout=15, follow_redirects=False, limits=httpx.Limits(max_connections=6))
        self.cache = data / "token.json"
        if not self.token and self.cache.exists():
            try:
                c = json.loads(self.cache.read_text())
                if c.get("url") == url and c.get("user") == self.user:
                    self.token = c["token"]
            except (ValueError, KeyError):
                pass
        self.entered = url
        self.lockfile = data / "login_gesperrt.json"
        self.fingerprint = hashlib.sha256(f"{url}\0{self.user}\0{self.password}".encode()).hexdigest()
        if not self.fixed and self.lockfile.exists():
            try:
                lock = json.loads(self.lockfile.read_text())
                if lock.get("fp") == self.fingerprint:
                    self.blocked = lock["grund"]
            except (ValueError, KeyError):
                pass

    async def post(self, path, **kw):
        if not self.url:
            raise MoodleError("In der App-Konfiguration fehlt die Moodle-Adresse.")
        try:
            r = await self.http.post(self.url + path, **kw)
        except httpx.TimeoutException:
            raise MoodleError("Moodle antwortet nicht rechtzeitig. Bitte gleich nochmal versuchen.") from None
        except (httpx.HTTPError, httpx.InvalidURL) as e:
            raise MoodleError(unreachable(self.url, e)) from None
        check_status(r, self.url)
        try:
            return r.json()
        except ValueError:
            raise MoodleError(NOT_MOODLE) from None

    async def login(self, old):
        async with self.lock:
            if self.token and self.token != old:
                return
            if self.blocked:
                raise MoodleError(self.blocked)
            if self.fixed:
                self.blocked = "Der Token ist ungültig oder abgelaufen. Bitte neuen eintragen und App neu starten."
                raise MoodleError(self.blocked)
            if not self.url or not self.user or not self.password:
                raise MoodleError("In der App-Konfiguration fehlen Moodle-Adresse, Benutzername oder Passwort.")
            d = await self.post("/login/token.php", data={
                "username": self.user, "password": self.password, "service": "moodle_mobile_app"})
            if not isinstance(d, dict):
                raise MoodleError(NOT_MOODLE)
            if not d.get("token"):
                code = str(d.get("errorcode") or "")
                if code == "sitemaintenance":
                    raise MoodleError(WARTUNG)
                if code not in LOGIN and not code:
                    raise MoodleError(NOT_MOODLE)
                # Kein zweiter Versuch mit denselben Daten, auch nicht nach einem Neustart: schützt vor Kontosperre.
                self.blocked = LOGIN.get(code, f"Moodle lehnt die Anmeldung ab ({code[:40]}).") + \
                    " Ich versuche es erst wieder, wenn du Benutzername oder Passwort in der App-Konfiguration änderst."
                private_write(self.lockfile, json.dumps({"fp": self.fingerprint, "grund": self.blocked}))
                raise MoodleError(self.blocked)
            self.lockfile.unlink(missing_ok=True)
            self.token, self.renewed = d["token"], time.monotonic()
            private_write(self.cache, json.dumps({"url": self.entered, "user": self.user, "token": self.token}))

    async def renew(self, used, code):
        """Neuer Token nach invalidtoken oder accessexception. Ein abgelaufener Token (Moodle-Standard: 12 Wochen)
        meldet sich als accessexception, genau wie eine fehlende Freigabe. Deshalb neu anmelden, aber höchstens
        einmal pro Stunde (sonst bei fehlender Freigabe bei jedem Aufruf eine neue Anmeldung)."""
        if code == "invalidtoken":
            await self.login(used)
            return True
        if code != "accessexception" or self.fixed or time.monotonic() - self.renewed < 3600:
            return False
        await self.login(used)
        return self.token != used

    async def call(self, fn, **args):
        if fn not in ALLOWED:
            raise MoodleError("Diese Funktion ist nicht erlaubt.")
        if not self.token:
            await self.login("")
        relogin, filters = True, "1"
        while True:
            used = self.token
            d = await self.post("/webservice/rest/server.php", data={
                "wstoken": used, "wsfunction": fn, "moodlewsrestformat": "json", "moodlewssettingfileurl": "1",
                "moodlewssettingfilter": filters, **args})
            if isinstance(d, dict) and d.get("exception"):
                code = d.get("errorcode")
                if relogin and await self.renew(used, code):
                    relogin = False
                    continue
                if code == "ex_unabletolock" and filters == "1":  # Moodle-Filter hängen: einmal ohne Filter versuchen
                    filters = "0"
                    continue
                if code == "accessexception" and fn == "core_webservice_get_site_info":
                    raise MoodleError(OFF_OR_EXPIRED if self.fixed else OFF)
                if code in CALL:
                    raise MoodleError(CALL[code])
                raise MoodleError(f"Moodle-Fehler: {code}: {plain(d.get('message'))[:200]}")
            return d

    async def cached(self, fn, **args):
        key = (fn, tuple(sorted(args.items())))
        hit = self.memo.get(key)
        if hit and time.monotonic() - hit[0] < 300:
            return hit[1]
        value = await self.call(fn, **args)
        if len(self.memo) > 300:
            self.memo.clear()
        self.memo[key] = (time.monotonic(), value)
        return value

    async def me(self, fresh=False):
        if fresh or not self.info:
            self.info = await self.call("core_webservice_get_site_info")
            site = (self.info.get("siteurl") or "").rstrip("/")
            # Gleiches Moodle, andere Schreibweise (z. B. Unterordner). Fremde Hosts nie übernehmen.
            if site and urlsplit(site)[:2] == urlsplit(self.url)[:2]:
                self.bases.add(site)
                self.url = site
        return self.info

    async def courses(self):
        return await self.cached("core_enrol_get_users_courses", userid=(await self.me())["userid"])

    def file_id(self, url):
        """Datei-ID = Pfad innerhalb dieses Moodles. Fremde Links bekommen keine."""
        for base in self.bases:
            if (url or "").startswith(base + "/"):
                u = urlsplit(url[len(base):])
                path = unquote(u.path)
                if path.endswith("/pluginfile.php"):
                    path += parse_qs(u.query).get("file", [""])[0]
                if path.startswith(("/webservice/pluginfile.php/", "/pluginfile.php/")):
                    return path.replace("/webservice/", "/", 1)
        return None

    async def download(self, fid, deadline=None):
        path = "/webservice" + fid.replace("/webservice/pluginfile.php/", "/pluginfile.php/", 1)
        if not path.startswith("/webservice/pluginfile.php/") or ".." in path.split("/"):
            raise MoodleError("Ungültige Datei-ID.")
        if not self.token:
            await self.login("")
        for attempt in (0, 1):
            used, buf = self.token, bytearray()
            try:
                async with self.http.stream("POST", self.url + quote(path), data={"token": used}) as r:
                    if r.status_code == 404:
                        raise MoodleError("Diese Datei gibt es in Moodle nicht mehr.")
                    if r.status_code != 200:
                        check_status(r, self.url)
                    kind = r.headers.get("content-type", "")
                    async for chunk in r.aiter_bytes():
                        buf += chunk
                        if len(buf) > MAX_FILE:
                            raise MoodleError("Die Datei ist größer als 40 MB. Bitte in Moodle öffnen.")
                        if deadline and time.monotonic() > deadline:
                            raise MoodleError("Die Datei lädt zu langsam. Bitte gleich nochmal versuchen oder in Moodle öffnen.")
            except httpx.TimeoutException:
                raise MoodleError("Moodle liefert die Datei nicht rechtzeitig. Bitte gleich nochmal versuchen.") from None
            except httpx.HTTPError as e:
                raise MoodleError(f"Download fehlgeschlagen ({type(e).__name__}).") from None
            if "json" in kind and b'"errorcode"' in buf[:3000]:
                code = "invalidtoken" if b"invalidtoken" in buf else "accessexception" if b"accessexception" in buf else ""
                if not attempt and await self.renew(used, code):
                    continue
                raise MoodleError("Moodle erlaubt den Zugriff auf diese Datei nicht.")
            return bytes(buf)
