"""Zugriff auf Moodle über die offizielle App-Schnittstelle. Nur lesend."""
import asyncio
import base64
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
# Nur diese Funktionen darf die App aufrufen. Keine davon ändert etwas in Moodle.
ALLOWED = {
    "core_webservice_get_site_info", "core_enrol_get_users_courses", "core_course_get_contents",
    "mod_assign_get_assignments", "mod_assign_get_submission_status", "mod_forum_get_forums_by_courses",
    "mod_forum_get_forum_discussions", "mod_quiz_get_quizzes_by_courses", "gradereport_user_get_grade_items",
    "core_calendar_get_action_events_by_timesort", "message_popup_get_popup_notifications",
}


APP_OFF = "Die Schule hat die Schnittstelle für die Moodle-App nicht aktiviert."
KNOWN = {
    "invalidlogin": "Benutzername oder Passwort falsch, oder die Anmeldung geht nur über eine andere Seite (SSO).",
    "enablewsdescription": APP_OFF, "servicenotavailable": APP_OFF,
    "sitepolicynotagreed": "Bitte zuerst im Browser den Moodle-Richtlinien zustimmen.",
    "forcepasswordchangenotice": "Bitte zuerst im Browser das Moodle-Passwort ändern.",
    "usernotfullysetup": "Bitte zuerst im Browser das Moodle-Profil vervollständigen.",
}
# Geht von allein vorbei, darum wird die Anmeldung danach nicht gesperrt.
TEMPORARY = {
    "sitemaintenance": "Moodle wird gerade gewartet. Bitte später nochmal versuchen.",
    "upgraderunning": "Moodle wird gerade aktualisiert. Bitte später nochmal versuchen.",
}


class MoodleError(Exception):
    """Fehler mit verständlicher Meldung (enthält nie Zugangsdaten)."""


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
    if "token=" in value:
        value = unquote(value.split("token=", 1)[1])
        try:
            parts = base64.b64decode(value + "=" * (-len(value) % 4)).decode().split(":::")
            value = parts[1]
        except (ValueError, IndexError):
            raise MoodleError("Der eingefügte Token-Link ist unvollständig.") from None
    return value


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
        self.lock, self.memo, self.running = asyncio.Lock(), {}, {}
        self.http = httpx.AsyncClient(
            # Große Kurse brauchen lange. Auf eine freie Verbindung zu warten ist kein Fehler (pool=None).
            timeout=httpx.Timeout(45, connect=10, pool=None), follow_redirects=False, limits=httpx.Limits(max_connections=4))
        self.cache = data / "token.json"
        if not self.token and self.cache.exists():
            try:
                c = json.loads(self.cache.read_text())
                if c.get("url") == url and c.get("user") == self.user:
                    self.token = c["token"]
            except (ValueError, KeyError):
                pass
        self.entered = url

    async def post(self, path, **kw):
        if not self.url:
            raise MoodleError("In der App-Konfiguration fehlt die Moodle-Adresse.")
        try:
            r = await self.http.post(self.url + path, **kw)
        except httpx.ReadTimeout:
            raise MoodleError("Moodle antwortet gerade zu langsam. Bitte gleich nochmal versuchen.") from None
        except (httpx.HTTPError, httpx.InvalidURL) as e:
            raise MoodleError(f"Moodle ist nicht erreichbar ({type(e).__name__}).") from None
        if r.is_redirect:
            host = urlsplit(urljoin(self.url, r.headers.get("location", ""))).netloc
            raise MoodleError(f"Moodle leitet weiter auf {host}. Bitte die genaue Adresse eintragen.")
        if r.status_code >= 500 or r.status_code == 429:
            raise MoodleError(f"Moodle ist gerade gestört, überlastet oder in Wartung (Status {r.status_code}). Bitte später nochmal versuchen.")
        if r.status_code != 200:
            raise MoodleError(f"Moodle antwortet mit Status {r.status_code}. Stimmt die Adresse?")
        try:
            return r.json()
        except ValueError:
            raise MoodleError("Unerwartete Antwort. Stimmt die Moodle-Adresse?") from None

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
            if not isinstance(d, dict) or not d.get("token"):
                code = str(d.get("errorcode") or "") if isinstance(d, dict) else ""
                if code in TEMPORARY:
                    raise MoodleError(TEMPORARY[code])
                self.blocked = KNOWN.get(code, f"Anmeldung abgelehnt ({code or 'unbekannt'}).") + " Danach App neu starten."
                raise MoodleError(self.blocked)
            self.token = d["token"]
            private_write(self.cache, json.dumps({"url": self.entered, "user": self.user, "token": self.token}))

    async def call(self, fn, **args):
        if fn not in ALLOWED:
            raise MoodleError("Diese Funktion ist nicht erlaubt.")
        if not self.token:
            await self.login("")
        for attempt in (0, 1):
            used = self.token
            d = await self.post("/webservice/rest/server.php", data={
                "wstoken": used, "wsfunction": fn, "moodlewsrestformat": "json", "moodlewssettingfileurl": "1",
                "moodlewssettingfilter": "1", **args})
            if isinstance(d, dict) and d.get("exception"):
                code = d.get("errorcode")
                if code == "invalidtoken" and not attempt:
                    await self.login(used)
                    continue
                if code in ("accessexception", "invalidrecord"):
                    raise MoodleError("Diese Abfrage ist in eurem Moodle nicht freigegeben.")
                raise MoodleError(TEMPORARY.get(code) or KNOWN.get(code) or f"Moodle-Fehler: {code}: {plain(d.get('message'))[:200]}")
            if not isinstance(d, (dict, list)):
                raise MoodleError("Moodle hat eine leere Antwort geschickt.")
            return d

    async def cached(self, fn, **args):
        key = (fn, tuple(sorted(args.items())))
        hit = self.memo.get(key)
        if hit and time.monotonic() - hit[0] < 300:
            return hit[1]
        task = self.running.get(key)
        if not task:
            task = self.running[key] = asyncio.create_task(self.fetch(key, fn, args))
            task.add_done_callback(lambda t: (self.running.pop(key, None), t.cancelled() or t.exception()))
        # Gleiche Abfragen laufen nur einmal. Bricht der Aufrufer ab, lädt sie weiter und ist beim nächsten Versuch da.
        return await asyncio.shield(task)

    async def fetch(self, key, fn, args):
        value = await self.call(fn, **args)
        if len(self.memo) > 300:
            self.memo.clear()
        self.memo[key] = (time.monotonic(), value)
        return value

    async def me(self, fresh=False):
        if fresh or not self.info:
            info = await self.call("core_webservice_get_site_info")
            if not isinstance(info, dict) or "userid" not in info:
                raise MoodleError("Unerwartete Antwort. Stimmt die Moodle-Adresse?")
            self.info = info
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

    async def download(self, fid):
        path = "/webservice" + fid.replace("/webservice/pluginfile.php/", "/pluginfile.php/", 1)
        if not path.startswith("/webservice/pluginfile.php/") or ".." in path.split("/"):
            raise MoodleError("Ungültige Datei-ID.")
        if not self.token:
            await self.login("")
        for attempt in (0, 1):
            used, buf = self.token, bytearray()
            try:
                async with self.http.stream("POST", self.url + quote(path), data={"token": used}) as r:
                    kind = r.headers.get("content-type", "")
                    # Manche Versionen melden einen abgelaufenen Token als JSON mit Fehlerstatus.
                    if r.status_code != 200 and "json" not in kind:
                        gone = " Sie wurde wohl gelöscht oder ersetzt." if r.status_code == 404 else ""
                        raise MoodleError(f"Datei nicht abrufbar (Status {r.status_code}).{gone}")
                    async for chunk in r.aiter_bytes():
                        buf += chunk
                        if len(buf) > MAX_FILE:
                            raise MoodleError("Die Datei ist größer als 40 MB.")
            except httpx.HTTPError as e:
                raise MoodleError(f"Download fehlgeschlagen ({type(e).__name__}).") from None
            if "json" in kind and b'"errorcode"' in buf[:3000]:
                if b"invalidtoken" in buf and not attempt:
                    await self.login(used)
                    continue
                raise MoodleError("Moodle erlaubt den Zugriff auf diese Datei nicht.")
            if r.status_code != 200:
                raise MoodleError(f"Datei nicht abrufbar (Status {r.status_code}).")
            return bytes(buf)
