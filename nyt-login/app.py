"""nyt-login – viser en statisk side (nyhedsbrevet), men kun for Plex-konti med adgang til Stream365-serveren.

Sådan virker det (samme metode som login i Seerr):
1. Brugeren trykker "Log ind med Plex". Brugerens browser beder plex.tv om en engangskode (PIN), så Plex ser brugerens
   egen adresse (ikke feeders i Finland). Virker det ikke, beder appen selv om koden. Brugeren sendes til Plex.
2. Plex sender brugeren tilbage. Appen henter brugerens nøgle hos plex.tv og spørger, hvilke servere kontoen har adgang til.
3. Er Stream365-serveren på listen, får brugeren en cookie (underskrevet, gælder SESSION_DAYS dage) og ser siden.
Brugerens kodeord ses aldrig, og brugerens Plex-nøgle gemmes ikke – den bruges kun til det ene opslag.
"""

import asyncio
import base64
import datetime
import hashlib
import hmac
import html
import json
import logging
import mimetypes
import os
import re
import secrets
import threading
import time
import urllib.parse
import uuid
import xml.etree.ElementTree as ET

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

from find_js import FIND_JS   # 2.8.0: Find og ønsk
from buddy_js import BUDDY_JS   # 3.25.0: Buddy – profiler og "Hvem ser?"

# 3.51.2: browseren gemmer find.js og buddy.js i fem minutter. Et mærke på adressen, der skifter med indholdet, gør at en ny udgave bruges,
# så snart siden hentes igen – ellers så en rettelse ud til ikke at virke lige efter en opdatering (Buddy-knappen, 10. dec.)
JS_V = {"find": hashlib.sha1(FIND_JS.encode("utf-8")).hexdigest()[:10], "buddy": hashlib.sha1(BUDDY_JS.encode("utf-8")).hexdigest()[:10]}

SITE_DIR = os.path.realpath(os.environ.get("SITE_DIR", "/site"))
# Fra 29. nov. 2026 ligger guidens tekst (index.html) i repoet som nyt-login/guide.html og bygges med ind i appen.
# Billeder (img/) og _regler.json ligger stadig i SITE_DIR. GUIDE: "site" bruger index.html i SITE_DIR som før.
GUIDE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "guide.html")
GUIDE_FROM_REPO = os.environ.get("GUIDE", "repo") != "site" and os.path.isfile(GUIDE_FILE)


def guide_index():
    """Stien til guidens forside: repoets guide.html (standard) eller index.html i SITE_DIR."""
    return GUIDE_FILE if GUIDE_FROM_REPO else os.path.join(SITE_DIR, "index.html")
DATA_DIR = os.environ.get("DATA_DIR", "/config")
PUBLIC_URL = (os.environ.get("PUBLIC_URL") or "https://nyt.stream365.vip").rstrip("/")
PLEX_URL = (os.environ.get("PLEX_URL") or "https://plex.stream365.vip").rstrip("/")
PLEXTV_URL = (os.environ.get("PLEXTV_URL") or "https://plex.tv").rstrip("/")
PLEX_AUTH_URL = os.environ.get("PLEX_AUTH_URL") or "https://app.plex.tv/auth"
MACHINE_ID = (os.environ.get("PLEX_MACHINE_ID") or "").strip()
PRODUCT = os.environ.get("PRODUCT_NAME") or "Stream365"
SESSION_DAYS = int(os.environ.get("SESSION_DAYS") or "90")
CONTACT = os.environ.get("CONTACT_TEXT") or "Skriv til Stream365, hvis du mener, det er en fejl."
OLD_HOSTS = {h.strip().lower() for h in (os.environ.get("OLD_HOSTS") or "").split(",") if h.strip()}   # gamle adresser, der sendes videre
UPTIME_URL = (os.environ.get("UPTIME_URL") or "").rstrip("/")             # fx http://uptime:3001 (Uptime Kuma internt på feeder)
UPTIME_SLUG = (os.environ.get("UPTIME_SLUG") or "kunder").strip()          # statussiden i Uptime Kuma
# Tekst vist under en monitor, fx adressen kunderne kan skrive af: "IPTV 1=http://…;IPTV 2=http://…"
def link_key(name):
    """'IPTV 3', 'iptv3' og 'IPTV-3 ' er samme monitor."""
    return re.sub(r"[^a-z0-9æøå]+", "", str(name or "").lower())


STATUS_LINKS = {link_key(k): v.strip() for k, _, v in
                (x.partition("=") for x in (os.environ.get("STATUS_LINKS") or "").split(";")) if link_key(k) and v.strip()}
# Tælleren (hvem har været inde, hvilke afsnit, hvilke søgeord). Fangarr læser mappen og viser fanen Guide.
STAT_ON = (os.environ.get("STAT") or "1").strip() != "0"
STAT_DIR = os.environ.get("STAT_DIR") or os.path.join(DATA_DIR, "statistik")
STAT_DAYS = int(os.environ.get("STAT_DAYS") or "90")           # ældre dage slettes automatisk
STAT_VISIT_GAP = 30 * 60                                        # pause på 30 min. = et nyt besøg
# Konti, der ikke tælles med (Plex-brugernavn eller Plex-id, adskilt med komma) – fx din egen
STAT_EXCLUDE = {x.strip().lower() for x in (os.environ.get("STAT_EXCLUDE") or "Stream365").split(",") if x.strip()}
# Nyheder øverst i guiden (fra 21. nov. 2026). Hentes hos Fangarr inde i Docker-netværket – NEWS=0 slår dem fra.
NEWS_ON = (os.environ.get("NEWS") or "1").strip() != "0"
NEWS_URL = (os.environ.get("NEWS_URL") or "http://fangarr:8080/api/nyheder/guide").strip()
NEWS_EVERY = 30                                                   # sekunder mellem hver hentning
NEWS_FILE = os.path.join(DATA_DIR, "nyheder.json")                # seneste svar – så nyhederne vises, selv om Fangarr genstarter
# Køb i guiden ("Få flere ønsker", fra 21. nov. 2026): spørger Fangarr internt med en hemmelig nøgle (samme som NYT_TOKEN
# i /opt/fangarr/fangarr.env). Nøglen ligger i filen /opt/nyt/data/fangarr_token (eller miljøvariablen NYT_TOKEN).
KOB_URL = (os.environ.get("KOB_URL") or "http://fangarr:8080/api/kob").rstrip("/")
KOB_TOKEN_FILE = os.path.join(DATA_DIR, "fangarr_token")
RULES_FILE = os.path.join(SITE_DIR, "_regler.json")      # regler + spørgsmål ved første login (ligger sammen med siden)
ACCEPT_FILE = os.path.join(DATA_DIR, "accepteret.json")  # hvem har accepteret reglerne, og hvornår
COOKIE, PIN_COOKIE = "s365_nyt", "s365_pin"
SECURE = PUBLIC_URL.startswith("https://")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("nyt-login")
logging.getLogger("httpx").setLevel(logging.WARNING)   # httpx skriver adresser i loggen – vis kun advarsler

app = FastAPI(title="nyt-login", docs_url=None, redoc_url=None, openapi_url=None)


def _stored(name, make):
    """En værdi, der laves én gang og gemmes i DATA_DIR (hemmelig nøgle, appens id hos Plex)."""
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, name)
    try:
        with open(path) as f:
            val = f.read().strip()
        if val:
            return val
    except OSError:
        pass
    val = make()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(val)
    return val


SECRET = _stored("secret", lambda: secrets.token_hex(32)).encode()   # slet filen = alle logges ud
CLIENT_ID = _stored("client_id", lambda: "stream365-nyt-" + uuid.uuid4().hex)
_machine = {"id": MACHINE_ID, "ts": 0.0}


def plex_headers(token=None):
    h = {"Accept": "application/json", "X-Plex-Product": PRODUCT, "X-Plex-Client-Identifier": CLIENT_ID,
         "X-Plex-Device-Name": "Stream365 nyhedsbrev"}
    if token:
        h["X-Plex-Token"] = token
    return h


def machine_id():
    """Serverens id hos Plex. Sættes med PLEX_MACHINE_ID eller hentes fra PLEX_URL/identity (kræver ingen nøgle)."""
    if _machine["id"]:
        return _machine["id"]
    if time.time() - _machine["ts"] < 30:
        return ""
    _machine["ts"] = time.time()
    try:
        r = httpx.get(PLEX_URL + "/identity", timeout=10)
        r.raise_for_status()
        _machine["id"] = ET.fromstring(r.text).get("machineIdentifier") or ""
        log.info("Plex-serverens id er hentet fra %s", PLEX_URL)
    except Exception as e:
        log.warning("Kunne ikke hente serverens id fra %s/identity: %s", PLEX_URL, e.__class__.__name__)
    return _machine["id"]


def sign(value):
    return hmac.new(SECRET, value.encode(), hashlib.sha256).hexdigest()


def make_cookie(value, seconds):
    body = f"{value}.{int(time.time()) + seconds}"
    return f"{body}.{sign(body)}"


def read_cookie(raw):
    """Returnerer værdien, hvis underskriften passer, og cookien ikke er udløbet. Ellers None."""
    try:
        value, exp, sig = str(raw or "").rsplit(".", 2)
        if hmac.compare_digest(sig, sign(f"{value}.{exp}")) and int(exp) > time.time():
            return value
    except ValueError:
        pass
    return None


def session(req: Request):
    """Den indloggede bruger som (plex-id, brugernavn) – eller None."""
    val = read_cookie(req.cookies.get(COOKIE))
    if val is None:
        return None
    uid, _, name = val.partition(":")
    try:
        name = base64.urlsafe_b64decode(name.encode()).decode() if name else ""
    except Exception:
        name = ""
    return uid, name


def logged_in(req: Request):
    return session(req) is not None


# ---------------------------------------------------------------- regler ved første login
_rules = {"mtime": 0.0, "data": None}
_accept_lock = threading.Lock()


def rules():
    """Reglerne og spørgsmålene fra _regler.json. Findes filen ikke (eller er den forkert), spørges der ikke."""
    try:
        m = os.path.getmtime(RULES_FILE)
    except OSError:
        return None
    if m != _rules["mtime"]:
        _rules["mtime"] = m
        try:
            with open(RULES_FILE, encoding="utf-8") as f:
                d = json.load(f)
            qs = d.get("questions") or []
            ok = bool(d.get("rules")) and all(isinstance(q.get("options"), list) and 0 <= int(q.get("correct", -1)) < len(q["options"]) for q in qs)
            _rules["data"] = d if ok else None
            if not ok:
                log.warning("_regler.json er ikke gyldig – reglerne vises ikke")
        except Exception as e:
            _rules["data"] = None
            log.warning("_regler.json kunne ikke læses (%s) – reglerne vises ikke", e.__class__.__name__)
    return _rules["data"]


def _accepted_all():
    try:
        with open(ACCEPT_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def has_accepted(uid):
    r = rules()
    if not r:
        return True
    with _accept_lock:
        a = _accepted_all().get(str(uid))
    return bool(a) and int(a.get("version") or 0) >= int(r.get("version") or 1)


def save_accept(uid, name):
    r = rules() or {}
    with _accept_lock:
        d = _accepted_all()
        d[str(uid)] = {"user": name, "version": int(r.get("version") or 1),
                       "at": datetime.datetime.now().isoformat(timespec="seconds")}
        tmp = ACCEPT_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ACCEPT_FILE)
    stat_copy_accepted()
    log.info("Reglerne (version %s) er accepteret af Plex-kontoen %s", r.get("version") or 1, name or uid)


# ---------------------------------------------------------------- kundens valg i guiden (2.20.0)
# Udseende, "Ny bruger" skjult, lukkede/læste nyheder og hvornår klokken sidst blev åbnet – gemt pr. Plex-konto,
# så valgene følger med på alle kundens enheder. Ingen persondata ud over Plex-id.
PREFS_FILE = os.path.join(DATA_DIR, "indstillinger.json")
_prefs_lock = threading.Lock()


def _prefs_all():
    try:
        with open(PREFS_FILE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def prefs_for(uid):
    with _prefs_lock:
        p = dict(_prefs_all().get(str(uid)) or {})
    if p.get("theme") == "lys":  # 3.13.0: Lys er fjernet – kunder, der havde valgt det, får Mørk
        p["theme"] = "mork"
    return p


def prefs_update(uid, b):
    with _prefs_lock:
        d = _prefs_all()
        p = dict(d.get(str(uid)) or {})
        if b.get("theme") in TEMA_NAVNE:
            p["theme"] = b["theme"]
        if isinstance(b.get("start_off"), bool):
            p["start_off"] = b["start_off"]
        for key, src in (("news_closed", "news_close"), ("news_read", "news_read"), ("bell_hidden", "bell_hide"), ("wish_hidden", "wish_hide")):
            v = b.get(src)
            ids = [v] if isinstance(v, str) else v if isinstance(v, list) else []
            ids = [str(x)[:40] for x in ids if isinstance(x, (str, int))][:30]
            if ids:
                old = [x for x in p.get(key) or [] if x not in ids]
                p[key] = (old + ids)[-80:]
        # 3.5.0 – Tilpas forsiden: skjul det sete, hylder slået fra og rækkefølge (hylde-id'er fra Fangarr)
        if isinstance(b.get("hy_hide"), bool):
            p["hy_hide"] = b["hy_hide"]
        for key in ("hy_off", "hy_order"):
            v = b.get(key)
            if isinstance(v, list):
                p[key] = [str(x)[:12] for x in v if isinstance(x, (str, int))][:60]
        if b.get("hy_reset") is True:
            for key in ("hy_hide", "hy_off", "hy_order"):
                p.pop(key, None)
        if b.get("bell_seen") is True:
            p["bell_seen"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        d[str(uid)] = p
        tmp = PREFS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, PREFS_FILE)
        return p


def prefs_head(uid):
    """Lille script i <head>: kundens valg er klar, før siden tegnes (tema og "Ny bruger" uden blink)."""
    p = prefs_for(uid)
    js = json.dumps(p, ensure_ascii=False).replace("<", "\\u003c")
    return ("<script>window.S365P=" + js + ";(function(){try{var P=window.S365P;"
            "if(P.theme)localStorage.setItem('s365tema',P.theme);"
            "if(P.start_off||(P.start_off!==false&&localStorage.getItem('s365start')==='off'))document.documentElement.classList.add('s365-start-off');"
            "}catch(e){}})();</script>")


def safe_next(path):
    """Kun stier på denne side (ikke adresser til andre sider)."""
    path = str(path or "/")
    return path if re.fullmatch(r"/[A-Za-z0-9_\-./%]*", path) and not path.startswith("//") else "/"


PAGE = """<!doctype html>
<html lang="da"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><meta name="theme-color" content="#0B0C0E">__ICON_TAGS__
<title>Nyt på Stream365 – log ind</title>
<style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0B0C0E;color:#ECEEF1;
font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;padding:24px}
main{width:100%;max-width:420px;background:#121418;border:1px solid #262A32;border-radius:18px;padding:32px 28px;text-align:center}
.logo{width:56px;height:56px;border-radius:13px;overflow:hidden;margin:0 auto 18px;box-shadow:0 0 0 1px rgba(255,255,255,.1)}.logo img{display:block;width:56px;height:56px}
h1{font-size:24px;line-height:1.25;margin:0 0 8px}p{color:#9BA3AE;margin:0 0 22px}
a.btn,button.btn{display:flex;align-items:center;justify-content:center;width:100%;min-height:50px;border-radius:12px;border:0;background:#58D9AE;color:#06231A;
font:inherit;font-weight:700;cursor:pointer;text-decoration:none}
a.btn:hover,button.btn:hover{background:#6FE2BC}a.btn:focus-visible,button.btn:focus-visible{outline:2px solid #ECEEF1;outline-offset:3px}
.small{font-size:13.5px;margin:18px 0 0}.err{color:#F27D77}
main.wide{max-width:640px;text-align:left;padding:28px 24px}main.wide .logo{margin:0 0 16px}
.eyebrow{font-size:12.5px;letter-spacing:.14em;text-transform:uppercase;color:#58D9AE;font-weight:700;margin:0 0 6px}
ol.r{list-style:none;margin:0 0 22px;padding:0;border:1px solid #262A32;border-radius:14px;overflow:hidden}
ol.r li{display:grid;grid-template-columns:36px minmax(0,1fr);gap:12px;padding:14px 16px;border-bottom:1px solid #262A32}
ol.r li:last-child{border-bottom:0}ol.r b{display:block;color:#ECEEF1}ol.r span.t{color:#C9CFCD;font-size:15px}
ol.r i{width:32px;height:32px;border-radius:50%;display:grid;place-items:center;border:1.5px solid #58D9AE;color:#58D9AE;font:700 14px/1 system-ui;font-style:normal}
h2{font-size:19px;margin:0 0 4px}fieldset{border:1px solid #262A32;border-radius:14px;margin:0 0 12px;padding:14px 16px}
fieldset.bad{border-color:#F27D77}legend{font-weight:700;padding:0 6px}
label.o{display:flex;gap:10px;align-items:flex-start;padding:9px 4px;min-height:44px;cursor:pointer;color:#D5D9DF}
label.acc{margin:18px 0 14px;padding:14px 16px;border:1px solid #2F6B5A;border-radius:14px;background:rgba(88,217,174,.08);color:#F4F5F6;font-weight:600}
label.acc input{width:20px;height:20px;accent-color:#58D9AE;flex:none;margin-top:1px}
label.o input{width:20px;height:20px;margin-top:2px;accent-color:#58D9AE;flex:none}
.note{background:#3A1C1B;border:1px solid #5A2A28;color:#FFC1BD;border-radius:12px;padding:12px 14px;margin:0 0 14px}
</style></head><body><main>
<div class="logo" aria-hidden="true"><img src="/icon-192.png?v=3540" alt="" width="56" height="56"></div>
__BODY__
</main></body></html>"""


def rules_page(req_path, name="", wrong=None, chosen=None):
    """Reglerne som det første, brugeren møder – fra Fangarr 2.16.0 skal de kun godkendes (Jesper, 30. nov.).
    Spørgsmålene i _regler.json bruges ikke længere."""
    r, e = rules(), html.escape
    wrong, chosen = wrong or set(), chosen or {}
    items = "".join(f'<li><i>{n}</i><div><b>{e(str(x.get("title") or ""))}</b><span class="t">{e(str(x.get("text") or ""))}</span></div></li>'
                    for n, x in enumerate(r["rules"], 1))
    note = ('<p class="note" role="alert">Sæt flueben ved "Jeg har læst reglerne og accepterer dem" for at fortsætte.</p>'
            if wrong else "")
    q = urllib.parse.quote(safe_next(req_path), safe="/")
    body = f"""<p class="eyebrow">Før du går i gang</p>
<h1>{e(str(r.get("title") or "Reglerne for din konto"))}</h1>
<p>{e(str(r.get("intro") or ""))}</p>
<ol class="r">{items}</ol>
{note}<form method="post" action="/regler?next={q}">
<label class="o acc"><input type="checkbox" name="ok" value="1" required> <span>Jeg har læst reglerne og accepterer dem</span></label>
<button class="btn" type="submit">{e(str(r.get("button") or "Jeg accepterer reglerne"))}</button></form>
<p class="small">Du ser kun denne side første gang, du logger ind.</p>"""
    return HTMLResponse(PAGE.replace('<main>', '<main class="wide">').replace("__BODY__", body), status_code=200,
                        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})


def page(body, status=200):
    return HTMLResponse(PAGE.replace("__BODY__", body), status_code=status,
                        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})


def login_page(next_path="/", note=""):
    q = urllib.parse.quote(safe_next(next_path), safe="/")
    return page(f"""<h1>Nyt på Stream365</h1>
<p>Siden er kun for brugere af Stream365. Log ind med den Plex-konto, du bruger til Stream365.</p>
{f'<p class="err">{note}</p>' if note else ''}
<form id="lf" method="post" action="/auth/start?next={q}"><button class="btn" type="submit">Log ind med Plex</button></form>
<p class="small">Du logger ind hos Plex. Stream365 ser ikke dit kodeord. Du bliver husket på denne enhed i {SESSION_DAYS} dage.</p>
{login_script(q)}""")


def login_script(q):
    """Knappen beder selv plex.tv om koden fra brugerens browser. Så viser Plex brugerens egen adresse og by
    i stedet for feeders (Helsinki, Finland), og der kommer ingen advarsel om en fremmed enhed.
    Virker det ikke (gammel browser, plex.tv afviser), sendes formularen som før, og feeder beder om koden."""
    cfg = json.dumps({"plextv": PLEXTV_URL, "next": q, "headers": {
        k: v for k, v in plex_headers().items()}}).replace("</", "<\\/")
    return """<script>(function(){var c=__CFG__,f=document.getElementById("lf");if(!f||!window.fetch)return;
f.addEventListener("submit",function(ev){ev.preventDefault();var b=f.querySelector("button");b.disabled=true;b.textContent="Åbner Plex …";
fetch(c.plextv+"/api/v2/pins?strong=true",{method:"POST",headers:c.headers}).then(function(r){if(!r.ok)throw 0;return r.json()})
.then(function(p){return fetch("/auth/pin?next="+c.next,{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},
body:JSON.stringify({id:p.id,code:p.code})})}).then(function(r){if(!r.ok)throw 0;return r.json()})
.then(function(j){location.href=j.url}).catch(function(){f.submit()})});})();</script>""".replace("__CFG__", cfg)


@app.on_event("startup")
def startup():
    stat_copy_accepted()
    if NEWS_ON:
        threading.Thread(target=news_loop, daemon=True, name="nyheder").start()


@app.middleware("http")
async def old_hosts(req: Request, call_next):
    """Gamle adresser (fx nyt.stream365.vip) sendes videre til den nye."""
    host = (req.headers.get("host") or "").split(":")[0].lower()
    if host in OLD_HOSTS and req.url.path != "/health":
        return RedirectResponse(PUBLIC_URL + safe_next(req.url.path), status_code=301)
    return await call_next(req)


@app.get("/health")
def health():
    return {"ok": True, "site": os.path.isfile(guide_index()), "guide": "repo" if GUIDE_FROM_REPO else "site", "server_id": bool(machine_id()),
            "rules": bool(rules()), "status": (status_data()["ok"] if UPTIME_URL else None),
            "news": (_news["ok"] if NEWS_ON else None)}


@app.post("/regler")
async def rules_accept(req: Request, next: str = "/"):
    """Godkendelse af reglerne (flueben). Fra 2.16.0 ingen spørgsmål."""
    s = session(req)
    if not s:
        return RedirectResponse("/login", status_code=303)
    r = rules()
    if not r:
        return RedirectResponse(safe_next(next), status_code=303)
    form = urllib.parse.parse_qs((await req.body()).decode("utf-8", "replace"))
    if (form.get("ok") or [""])[0] != "1":
        return rules_page(next, s[1], {0}, {})
    save_accept(s[0], s[1])
    return RedirectResponse(safe_next(next), status_code=303)


@app.get("/login")
def login(req: Request, next: str = "/"):
    if logged_in(req):
        return RedirectResponse(safe_next(next), status_code=303)
    return login_page(next)


@app.post("/auth/start")
def auth_start(next: str = "/"):
    """Bed plex.tv om en engangskode, og send brugeren til Plex' login."""
    try:
        r = httpx.post(PLEXTV_URL + "/api/v2/pins", headers=plex_headers(), timeout=15,
                       data={"strong": "true", "X-Plex-Product": PRODUCT, "X-Plex-Client-Identifier": CLIENT_ID})
        r.raise_for_status()
        pin = r.json()
        pin_id, code = int(pin["id"]), str(pin["code"])
    except Exception as e:
        log.warning("Kunne ikke få en kode hos plex.tv: %s", e.__class__.__name__)
        return login_page(next, "Plex svarer ikke lige nu. Prøv igen om lidt.")
    resp = RedirectResponse(plex_auth_url(code), status_code=303)
    set_pin_cookie(resp, pin_id, code, next)
    return resp


def plex_auth_url(code):
    params = {"clientID": CLIENT_ID, "code": code, "context[device][product]": PRODUCT, "forwardUrl": PUBLIC_URL + "/auth/done"}
    return PLEX_AUTH_URL + "#?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)


def set_pin_cookie(resp, pin_id, code, next_path):
    resp.set_cookie(PIN_COOKIE, make_cookie(f"{int(pin_id)}|{code}|{safe_next(next_path)}", 900), max_age=900,
                    httponly=True, secure=SECURE, samesite="lax")


@app.post("/auth/pin")
async def auth_pin(req: Request, next: str = "/"):
    """Koden er lavet i brugerens browser (så Plex ser brugerens egen adresse). Gem den, og giv adressen til Plex' login."""
    origin = (req.headers.get("origin") or "").rstrip("/")
    if origin and origin != PUBLIC_URL:   # kun fra vores egen side
        return JSONResponse({"error": "origin"}, status_code=403)
    try:
        d = json.loads(await req.body())
        pin_id, code = int(d["id"]), str(d["code"])
        if pin_id <= 0 or not re.fullmatch(r"[A-Za-z0-9]{4,64}", code):
            raise ValueError
    except Exception:
        return JSONResponse({"error": "pin"}, status_code=400)
    resp = JSONResponse({"url": plex_auth_url(code)}, headers={"Cache-Control": "no-store"})
    set_pin_cookie(resp, pin_id, code, next)
    return resp


@app.get("/auth/done")
def auth_done(req: Request):
    """Brugeren kommer tilbage fra Plex: hent nøglen, og tjek at kontoen har adgang til serveren."""
    raw = read_cookie(req.cookies.get(PIN_COOKIE))
    if not raw:
        return login_page("/", "Login tog for lang tid eller blev afbrudt. Prøv igen.")
    pin_id, code, next_path = (raw.split("|", 2) + ["", ""])[:3]
    token, user, uid = "", "", ""
    try:
        r = httpx.get(f"{PLEXTV_URL}/api/v2/pins/{int(pin_id)}", headers=plex_headers(), timeout=15,
                      params={"code": code, "X-Plex-Client-Identifier": CLIENT_ID})
        r.raise_for_status()
        token = str(r.json().get("authToken") or "")
    except Exception as e:
        log.warning("Kunne ikke hente svaret fra plex.tv: %s", e.__class__.__name__)
    keep_tok = token   # 2.9.7: lægges KRYPTERET i kundens egen cookie (til watchlist) – aldrig på serveren
    if not token:
        return login_page(next_path, "Du blev ikke logget ind hos Plex. Prøv igen.")
    mid = machine_id()
    if not mid:
        return login_page(next_path, "Stream365 kan ikke tjekke din adgang lige nu. Prøv igen om lidt.")
    try:
        u = httpx.get(PLEXTV_URL + "/api/v2/user", headers=plex_headers(token), timeout=15)
        if u.status_code == 200:
            user, uid = str(u.json().get("username") or u.json().get("email") or ""), str(u.json().get("id") or "")
        res = httpx.get(PLEXTV_URL + "/api/v2/resources", headers=plex_headers(token), params={"includeHttps": 1}, timeout=20)
        res.raise_for_status()
        ok = any(str(x.get("clientIdentifier")) == mid and "server" in str(x.get("provides") or "") for x in res.json())
    except Exception as e:
        log.warning("Kunne ikke tjekke adgangen hos plex.tv: %s", e.__class__.__name__)
        return login_page(next_path, "Plex svarer ikke lige nu. Prøv igen om lidt.")
    finally:
        token = ""   # nøglen gemmes ikke
    if not ok:
        log.info("Afvist: Plex-kontoen %s har ikke adgang til serveren", user or "?")
        resp = page(f"""<h1>Kun for brugere af Stream365</h1>
<p>Plex-kontoen{f' <b style="color:#ECEEF1">{user}</b>' if user and re.fullmatch(r'[\w.@+\- ]{1,80}', user) else ''} har ikke adgang til Stream365. {CONTACT}</p>
<a class="btn" href="/login">Prøv med en anden konto</a>""", 403)
        resp.delete_cookie(PIN_COOKIE)
        return resp
    if not uid:
        return login_page(next_path, "Plex svarer ikke lige nu. Prøv igen om lidt.")
    log.info("Adgang givet til Plex-kontoen %s", user or "?")
    stat_log(uid, user, "login")
    resp = RedirectResponse(safe_next(next_path), status_code=303)
    val = uid + ":" + base64.urlsafe_b64encode(user.encode()).decode()
    resp.set_cookie(COOKIE, make_cookie(val, SESSION_DAYS * 86400), max_age=SESSION_DAYS * 86400,
                    httponly=True, secure=SECURE, samesite="lax")
    set_wl_cookie(resp, uid, keep_tok)
    keep_tok = ""
    resp.delete_cookie(PIN_COOKIE)
    return resp


# ---------------------------------------------------------------- driftstatus (fra Uptime Kuma)
_status = {"ts": 0.0, "data": None}
_status_lock = threading.Lock()
STATUS_TTL = 30   # sekunder – Uptime Kuma spørges højst to gange i minuttet, uanset antal brugere
_STATE = {0: "down", 1: "up", 2: "pending", 3: "maintenance"}


def fetch_status():
    """Statussiden UPTIME_SLUG fra Uptime Kuma: navn, seneste status og oppetid 24 t for hver monitor."""
    base = f"{UPTIME_URL}/api/status-page"
    page_ = httpx.get(f"{base}/{UPTIME_SLUG}", timeout=8)
    page_.raise_for_status()
    beats = httpx.get(f"{base}/heartbeat/{UPTIME_SLUG}", timeout=8)
    beats.raise_for_status()
    p, b = page_.json(), beats.json()
    hb, up = b.get("heartbeatList") or {}, b.get("uptimeList") or {}
    items, seen = [], set()
    for group in p.get("publicGroupList") or []:
        for m in group.get("monitorList") or []:
            mid = str(m.get("id"))
            last = (hb.get(mid) or hb.get(m.get("id")) or [])
            last = last[-1] if last else {}
            u = up.get(f"{mid}_24")
            name = str(m.get("name") or "")
            seen.add(link_key(name))
            items.append({
                "name": name,
                # adressen under lampen: fra STATUS_LINKS – ellers monitorens egen adresse, hvis den er slået til på statussiden
                "link": STATUS_LINKS.get(link_key(name)) or (str(m.get("url") or "") if m.get("sendUrl") else ""),
                "state": _STATE.get(last.get("status"), "unknown"),
                "uptime": round(float(u) * 100, 2) if isinstance(u, (int, float)) else None,
                "since": str(last.get("time") or ""),
            })
    missing = sorted(k for k in STATUS_LINKS if k not in seen)
    if items and missing != _status.get("warned"):
        _status["warned"] = missing
        if missing:
            log.warning("STATUS_LINKS: %s passer ikke til nogen monitor på statussiden (monitorer: %s)",
                        ", ".join(missing), ", ".join(i["name"] for i in items))
    inc = p.get("incident") or None
    notice = None
    if inc and (inc.get("title") or inc.get("content")):
        notice = {"title": str(inc.get("title") or ""), "text": str(inc.get("content") or ""), "style": str(inc.get("style") or "info")}
    maint = [str(x.get("title") or "") for x in (p.get("maintenanceList") or []) if x.get("title")]
    return {"ok": True, "items": items, "notice": notice, "maintenance": maint,
            "updated": datetime.datetime.now().strftime("%H:%M")}


def status_data():
    with _status_lock:
        if _status["data"] is not None and time.time() - _status["ts"] < STATUS_TTL:
            return _status["data"]
        try:
            data = fetch_status()
        except Exception as e:
            log.warning("Kunne ikke hente driftstatus fra Uptime Kuma: %s", e.__class__.__name__)
            data = {"ok": False, "items": [], "notice": None, "maintenance": [],
                    "updated": datetime.datetime.now().strftime("%H:%M")}
        _status.update(ts=time.time(), data=data)
        return data


STATUS_JS = r"""(function(){
var TOOLS_CSS="#s365-tools{display:flex;gap:8px;align-items:center}#s365-tools.m{margin-left:auto}.gbar #s365-tools+[data-s365-konto]{margin-left:0!important}"+
"#s365-tools.d{margin-left:auto}#s365-tools.d [data-s365-konto]{order:3;margin:0!important;display:inline-block!important}header.top.s365-t{justify-content:flex-end}header.top.s365-t>.brand{display:none}"+
"#s365-tools.f{position:fixed;top:12px;right:16px;z-index:50}#s365-tools [data-s365-tool=status]{order:1}#s365-tools [data-s365-tool=bell]{order:2}"+
"@media(min-width:961px){.gnav a[data-nav=klokke]{display:none!important}}";
function s365tools(){var t=document.getElementById("s365-tools");if(t)return t;
 t=document.createElement("div");t.id="s365-tools";var st=document.createElement("style");st.textContent=TOOLS_CSS;document.head.appendChild(st);
 var mq=window.matchMedia("(max-width: 960px)");
 function place(){var bar=document.querySelector(".gbar"),br=document.querySelector(".gnav .brand");
  var hd=document.querySelector("header.top"),nk=null;
  if(br)[].forEach.call(br.parentNode.children,function(c){if(c.hasAttribute&&c.hasAttribute("data-s365-konto"))nk=c;});
  if(!nk)nk=t.querySelector("[data-s365-konto]");
  if(mq.matches&&bar){var k=bar.querySelector(":scope > [data-s365-konto]");if(k)bar.insertBefore(t,k);else bar.appendChild(t);t.className="m";
   if(nk&&nk.parentNode===t&&br)br.parentNode.insertBefore(nk,br.nextSibling);if(hd)hd.classList.remove("s365-t");}
  else if(hd){hd.appendChild(t);hd.classList.add("s365-t");t.className="d";if(nk&&nk.parentNode!==t)t.appendChild(nk);}   // 2.22.0 (valg B): øverst til højre
  else if(br){br.parentNode.insertBefore(t,br.nextSibling);t.className="d";}
  else{document.body.appendChild(t);t.className="f";}}
 place();if(mq.addEventListener)mq.addEventListener("change",place);else if(mq.addListener)mq.addListener(place);
 setTimeout(place,800);setTimeout(place,2500);return t;}
var TOOL_BTN="button{all:unset;box-sizing:border-box;cursor:pointer;position:relative;display:inline-flex;align-items:center;justify-content:center;min-width:44px;min-height:44px;padding:0 12px;border-radius:10px;"+
"border:1px solid var(--line,#262A30);background:var(--surface,#15171B);color:var(--fg,#F4F5F6)}button:hover{border-color:var(--mint,#58D9AE)}button:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}";
function gbarBottom(){var g=document.querySelector(".gbar");if(!g||getComputedStyle(g).display==="none")return null;return Math.max(0,g.getBoundingClientRect().bottom);}
var L={up:"Kører",down:"Nede",pending:"Ustabil",maintenance:"Vedligehold",unknown:"Ukendt"};
var css="#w{background:var(--d-bg,#0F1C18);border-bottom:2px solid var(--d-line,rgba(88,217,174,.55));color:var(--d-fg,#ECEEF1);font:15px/1.45 system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;position:relative;z-index:50}"+
"#w.down{background:var(--d-down,#3A1C1B);border-bottom-color:#F27D77}#w.pending{background:var(--d-pend,#33290F);border-bottom-color:#F2C14E}"+
"#w.maintenance,#w.info{background:var(--d-info,#141E33);border-bottom-color:#7AA7FF}#w.na{background:var(--d-na,#121418);border-bottom-color:var(--d-cardline,#262A32)}"+
"#w *{box-sizing:border-box}#w summary{list-style:none;cursor:pointer;display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;padding:10px 16px;min-height:48px;max-width:1200px;margin:0 auto}"+
"#w summary::-webkit-details-marker{display:none}#w summary:focus-visible{outline:2px solid var(--d-accent,#58D9AE);outline-offset:-2px}"+
"#w .d{width:10px;height:10px;border-radius:50%;flex:none;background:#6B7280;display:inline-block}#w .up{background:var(--d-updot,#58D9AE);box-shadow:0 0 0 3px rgba(88,217,174,.18)}"+
"#w .down{background:#F27D77;box-shadow:0 0 0 3px rgba(242,125,119,.25)}#w .pending{background:#F2C14E}#w .maintenance{background:#7AA7FF}"+
"#w .hd{display:flex;flex-wrap:wrap;align-items:center;gap:2px 10px;flex:1 1 150px;min-width:0}#w .hd b{font-weight:700;white-space:nowrap}#w .sum{font-weight:600;min-width:0}"+
"#w.ok .sum{color:var(--d-ok,#8FE8C8)}#w .more{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--d-edge,rgba(236,238,241,.28));border-radius:999px;padding:5px 12px;font-size:13px;font-weight:600;white-space:nowrap;min-height:32px}"+
"#w summary:hover .more{border-color:var(--d-accent,#58D9AE)}#w .chev{transition:transform .15s}#w details[open] .chev{transform:rotate(180deg)}"+
"#w .chips{display:flex;flex-wrap:wrap;gap:6px 8px;flex:1 0 100%}#w details[open] .chips{display:none}"+
"#w .c{display:inline-flex;align-items:center;gap:7px;background:var(--d-chip,rgba(11,12,14,.55));border:1px solid var(--d-chipline,rgba(236,238,241,.14));border-radius:999px;padding:4px 11px 4px 9px;font-size:13.5px;font-weight:600;white-space:nowrap}"+
"#w .c.bad{border-color:currentColor}#w .c small{font-weight:500;color:var(--d-soft,#C9CFCD);font-size:12.5px}"+
"#w .body{max-width:1200px;margin:0 auto;padding:2px 16px 14px}#w ul{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:8px;align-items:start}"+
"#w li{background:var(--d-card,#0B0C0E);border:1px solid var(--d-cardline,#262A32);border-radius:12px;padding:10px 12px;display:grid;grid-template-columns:auto 1fr auto;gap:4px 10px;align-items:center}"+
"#w li .n{font-weight:600}#w li .st{color:var(--d-muted,#9BA3AE);font-size:13px;text-align:right}#w li .u{grid-column:2/4;color:var(--d-muted,#9BA3AE);font-size:12.5px}"+
"#w li .lk{grid-column:2/4;display:flex;gap:8px;align-items:center;min-width:0}#w li code{font:13px ui-monospace,Menlo,Consolas,monospace;color:var(--d-soft,#C9CFCD);user-select:all;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}"+
"#w button{background:none;border:1px solid var(--d-cardline,#262A32);color:var(--d-accent,#58D9AE);border-radius:8px;font:600 12.5px system-ui,sans-serif;padding:4px 9px;min-height:30px;cursor:pointer;flex:none}"+
"#w button:hover{border-color:var(--d-accent,#58D9AE)}#w .note{background:var(--d-note,#1A1F27);border:1px solid var(--d-noteline,#2F3846);border-radius:12px;padding:10px 12px;margin:0 0 10px;color:var(--d-notefg,#D5D9DF)}"+
"#w .note.danger{background:var(--d-down,#3A1C1B);border-color:var(--d-downline,#5A2A28);color:var(--d-downfg,#FFC1BD)}#w .note.warning{background:var(--d-pend,#3A311B);border-color:var(--d-pendline,#5A4A28);color:var(--d-pendfg,#FFE3A8)}#w .note b{display:block;color:inherit}"+
"#w .upd{color:var(--d-muted,#9BA3AE);font-size:12.5px;margin:10px 0 0}#w .more .sm{display:none}"+
"@media(max-width:600px){#w .more .lg{display:none}#w .more .sm{display:inline}}";
// Linjen ligger i sin egen "skygge" (shadow DOM), så guidens egne stilarter ikke kan ændre dens udseende – og omvendt.
var host=document.createElement("div");host.id="s365s";host.style.cssText="display:block;position:relative;z-index:50";
document.body.insertBefore(host,document.body.firstChild);
var root=host.attachShadow?host.attachShadow({mode:"open"}):host;
var st=document.createElement("style");st.textContent=":host{all:initial;display:block}"+css;root.appendChild(st);
var box=document.createElement("div");box.id="w";box.setAttribute("role","region");box.setAttribute("aria-label","Driftstatus");root.appendChild(box);
var userToggled=false,lastOpen=null;
// 2.20.0 (Jespers valg B): ingen linje øverst, når alt kører – en prik i topbjælken åbner status. Ved problemer vises linjen.
var ST={cls:"na",problem:false,txt:""},PANEL=false;host.style.display="none";
var dh=document.createElement("span");dh.setAttribute("data-s365-tool","status");var dr=dh.attachShadow?dh.attachShadow({mode:"open"}):dh;
dr.innerHTML="<style>"+TOOL_BTN+".d{width:11px;height:11px;border-radius:50%;background:#6B7280}.ok .d{background:var(--d-updot,#58D9AE);box-shadow:0 0 0 3px rgba(88,217,174,.2)}"+
".down .d{background:#F27D77;box-shadow:0 0 0 3px rgba(242,125,119,.3)}.pending .d{background:#F2C14E}.maintenance .d,.info .d{background:#7AA7FF}.lb{margin-left:8px;font:700 13.5px/1 inherit;font-family:inherit}@media(max-width:359px){.lb{display:none}}</style><button type='button' aria-expanded='false'><span class='d' aria-hidden='true'></span><span class='lb' aria-hidden='true'>Drift</span></button>";
var db=dr.querySelector("button");s365tools().appendChild(dh);
function paintDot(){db.className=ST.cls;db.setAttribute("aria-label","Driftstatus: "+(ST.txt||"henter")+" – tryk for adresser og oppetid");db.title="Driftstatus: "+(ST.txt||"");db.setAttribute("aria-expanded",PANEL?"true":"false");}
function layout(){var d=box.querySelector("details");
 if(PANEL){var gb=gbarBottom();var rc=db.getBoundingClientRect();host.style.cssText="display:block;position:fixed;z-index:2147483000;top:"+((gb==null?rc.bottom+2:gb)+6)+"px;"+(gb==null?"right:"+Math.max(8,innerWidth-rc.right-8)+"px;width:min(640px,92vw);":"left:8px;right:8px;")+
  "max-height:76vh;overflow:auto;border-radius:14px;box-shadow:0 18px 40px rgba(0,0,0,.55)";if(d&&!d.open)d.open=true;}
 else if(ST.problem)host.style.cssText="display:block;position:relative;z-index:50";
 else host.style.cssText="display:none";db.setAttribute("aria-expanded",PANEL?"true":"false");}
db.addEventListener("click",function(e){e.stopPropagation();PANEL=!PANEL;if(!PANEL){userToggled=false;var d=box.querySelector("details");if(d&&!ST.problem)d.open=false;}layout();});
document.addEventListener("click",function(e){if(PANEL&&!host.contains(e.target)&&e.composedPath().indexOf(dh)<0){PANEL=false;layout();}});
document.addEventListener("keydown",function(e){if(PANEL&&e.key==="Escape"){PANEL=false;layout();db.focus();}});
paintDot();
function esc(t){return String(t==null?"":t).replace(/[&<>"']/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}
function pct(u){return u==null?"":(u>=99.995?"100":u.toFixed(u>=99?2:1).replace(".",","))+" %";}
function render(s){
 var items=s.items||[],bad=items.filter(function(i){return i.state!=="up";}),dot,txt,cls;
 if(!s.ok||!items.length){dot="";cls="na";txt="kan ikke hentes lige nu";}
 else if(!bad.length){dot="up";cls="ok";txt="Alle tjenester kører";}
 else if(bad.every(function(i){return i.state==="maintenance";})){dot=cls="maintenance";txt="Vedligehold: "+bad.map(function(i){return i.name;}).join(", ");}
 else{var dn=bad.filter(function(i){return i.state==="down";});dot=cls=dn.length?"down":"pending";
  txt=(dn.length?dn:bad).map(function(i){return i.name;}).join(", ")+(dn.length?" er nede":" er ustabil");}
 if(cls==="ok"&&(s.notice||(s.maintenance||[]).length))cls=s.notice&&s.notice.style==="danger"?"down":s.notice&&s.notice.style==="warning"?"pending":"info";
 var note="";
 if(s.notice){note='<div class="note '+esc(s.notice.style)+'"><b>'+esc(s.notice.title)+'</b>'+esc(s.notice.text)+'</div>';}
 (s.maintenance||[]).forEach(function(m){note+='<div class="note"><b>Planlagt vedligehold</b>'+esc(m)+'</div>';});
 var chips=items.map(function(i){return '<span class="c'+(i.state==="up"?"":" bad")+'"><span class="d '+esc(i.state)+'" aria-hidden="true"></span>'+esc(i.name)+
  (i.state==="up"?'<span style="position:absolute;left:-9999px"> kører</span>':' <small>'+L[i.state]+'</small>')+'</span>';}).join("");
 var li=items.map(function(i){
  return '<li><span class="d '+esc(i.state)+'" aria-hidden="true"></span><span class="n">'+esc(i.name)+'</span><span class="st">'+L[i.state]+'</span>'+
   (i.link?'<span class="lk"><code>'+esc(i.link)+'</code><button type="button" data-c="'+esc(i.link)+'">Kopiér</button></span>':'')+
   '<span class="u">Oppetid seneste 24 timer: '+(i.uptime==null?"–":pct(i.uptime))+'</span></li>';}).join("");
 var problem=!!(bad.length||s.notice||(s.maintenance||[]).length);
 ST.cls=cls;ST.problem=problem;ST.txt=txt;
 var open=PANEL||(userToggled?lastOpen:false);
 var links=items.some(function(i){return i.link;});
 box.className=cls;
 box.innerHTML='<details'+(open?" open":"")+'><summary><span class="hd"><span class="d '+dot+'" aria-hidden="true"></span><b>Driftstatus</b><span class="sum">'+esc(txt)+
  '</span></span>'+(items.length||note?'<span class="more"><span class="lg">'+(links?"Adresser og oppetid":"Oppetid")+'</span><span class="sm">'+(links?"Adresser":"Oppetid")+'</span> <span class="chev" aria-hidden="true">▾</span></span>':'')+
  (chips?'<span class="chips">'+chips+'</span>':'')+'</summary><div class="body">'+note+
  (items.length?'<ul>'+li+'</ul>':'')+'<p class="upd">Opdateret kl. '+esc(s.updated||"")+' – opdateres hvert minut</p></div></details>';
 var d=box.querySelector("details");d.addEventListener("toggle",function(){userToggled=true;lastOpen=d.open;if(PANEL&&!d.open){PANEL=false;layout();}});
 paintDot();layout();
 box.querySelectorAll("button[data-c]").forEach(function(b){b.addEventListener("click",function(){
  var t=b.getAttribute("data-c");(navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(function(){b.textContent="Kopieret";},function(){b.textContent="Markér og kopiér";});
  setTimeout(function(){b.textContent="Kopiér";},2000);});});
}
function load(){fetch("/api/status",{credentials:"same-origin",cache:"no-store"}).then(function(r){return r.ok?r.json():null;}).then(function(s){if(s)render(s);}).catch(function(){});}
load();setInterval(load,60000);
document.addEventListener("visibilitychange",function(){if(!document.hidden)load();});
})();"""


def status_allowed(req: Request):
    s = session(req)
    return bool(UPTIME_URL) and s is not None and has_accepted(s[0])


@app.get("/api/status")
def api_status(req: Request):
    """Driftstatus til linjen øverst i guiden – kun for brugere, der er logget ind."""
    if not status_allowed(req):
        return JSONResponse({"detail": "log ind først"}, status_code=401)
    return JSONResponse(status_data(), headers={"Cache-Control": "no-store"})


BELL_JS = r"""(function(){
if(window.S365Bell)return;
var TOOLS_CSS="#s365-tools{display:flex;gap:8px;align-items:center}#s365-tools.m{margin-left:auto}.gbar #s365-tools+[data-s365-konto]{margin-left:0!important}"+
"#s365-tools.d{margin:14px 18px 0}#s365-tools.f{position:fixed;top:12px;right:130px;z-index:50}#s365-tools [data-s365-tool=status]{order:1}#s365-tools [data-s365-tool=bell]{order:2}";
function s365tools(){var t=document.getElementById("s365-tools");if(t)return t;
 t=document.createElement("div");t.id="s365-tools";var st=document.createElement("style");st.textContent=TOOLS_CSS;document.head.appendChild(st);
 var mq=window.matchMedia("(max-width: 960px)");
 function place(){var bar=document.querySelector(".gbar"),br=document.querySelector(".gnav .brand");
  if(mq.matches&&bar){var k=bar.querySelector("[data-s365-konto]");if(k)bar.insertBefore(t,k);else bar.appendChild(t);t.className="m";}
  else if(br){var k2=null;[].forEach.call(br.parentNode.children,function(c){if(c.hasAttribute("data-s365-konto"))k2=c;});br.parentNode.insertBefore(t,(k2||br).nextSibling);t.className="d";}
  else{document.body.appendChild(t);t.className="f";}}
 place();if(mq.addEventListener)mq.addEventListener("change",place);else if(mq.addListener)mq.addListener(place);
 setTimeout(place,1500);return t;}
var TOOL_BTN="button{all:unset;box-sizing:border-box;cursor:pointer;position:relative;display:inline-flex;align-items:center;justify-content:center;min-width:44px;min-height:44px;padding:0 12px;border-radius:10px;"+
"border:1px solid var(--line,#262A30);background:var(--surface,#15171B);color:var(--fg,#F4F5F6)}button:hover{border-color:var(--mint,#58D9AE)}button:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}";
function gbarBottom(){var g=document.querySelector(".gbar");if(!g||getComputedStyle(g).display==="none")return null;return Math.max(0,g.getBoundingClientRect().bottom);}
var P=window.S365P||{};var MSG=[],NEWS=[],CONTACT=null,OPEN=false,PREV="";
function esc(t){return String(t==null?"":t).replace(/[&<>"']/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}
var IC='<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.9 1.9 0 0 0 3.4 0"/></svg>';
var CSS=TOOL_BTN+".b{position:absolute;top:-7px;right:-7px;min-width:19px;height:19px;padding:0 5px;border-radius:999px;background:#E0457B;color:#fff;font:700 11.5px/19px 'DM Sans',system-ui,sans-serif;text-align:center}.b[hidden]{display:none}"+
".p{position:fixed;z-index:61;max-height:78vh;overflow:auto;background:var(--surface,#15171B);color:var(--fg,#F4F5F6);border:1px solid var(--line,#262A30);border-radius:16px;box-shadow:0 18px 44px rgba(0,0,0,.6);padding:14px;font:15px/1.4 'DM Sans','Segoe UI',system-ui,sans-serif}.p[hidden]{display:none}"+
".p h3{margin:4px 2px 6px;font-size:15px;font-weight:700}.p h3+.e{color:var(--muted,#A3ABA8);font-size:14px;margin:0 2px 8px}.it{all:unset;box-sizing:border-box;cursor:pointer;display:flex;gap:10px;align-items:flex-start;width:100%;padding:10px 8px;border-radius:10px}"+
".it:hover{background:rgba(var(--acc-rgb,88,217,174),.08)}.it:focus-visible{outline:2px solid var(--mint,#58D9AE)}.it b{display:block;font-weight:700}.it small{display:block;color:var(--muted,#A3ABA8);font-size:13px;margin-top:2px}"+
".k{flex:none;width:30px;height:30px;border-radius:9px;display:grid;place-items:center;font-size:15px;background:rgba(var(--acc-rgb,88,217,174),.14);color:var(--mint,#58D9AE)}.k.svar{background:rgba(242,184,75,.16);color:#F7D58A}.k.foelg{background:rgba(247,195,95,.16);color:#F7C35F}"+
".nw{font-weight:700}.old{opacity:.62}.dt{flex:none;width:9px;height:9px;border-radius:50%;margin-top:6px}.hd{display:flex;align-items:center;justify-content:space-between;margin-bottom:4px}"+
".x{all:unset;cursor:pointer;width:36px;height:36px;border-radius:50%;display:grid;place-items:center;font-size:20px;color:var(--muted,#A3ABA8)}.x:hover{color:var(--fg,#F4F5F6)}"+
".rw{display:flex;align-items:center;gap:2px}.rw .it{flex:1;min-width:0}.rm{all:unset;cursor:pointer;flex:none;width:34px;height:34px;border-radius:50%;display:grid;place-items:center;font-size:18px;color:var(--muted,#A3ABA8);opacity:.7}"+
".rm:hover,.rm:focus-visible{opacity:1;color:var(--fg,#F4F5F6);background:rgba(127,127,127,.14)}.un{flex:none;width:9px;height:9px;border-radius:50%;background:#E0457B;margin:7px 2px 0 6px}";
var h=document.createElement("span");h.setAttribute("data-s365-tool","bell");var r=h.attachShadow?h.attachShadow({mode:"open"}):h;
r.innerHTML="<style>"+CSS+"</style><button type='button' class='bb' aria-haspopup='dialog' aria-expanded='false' aria-label='Beskeder og nyheder'>"+IC+"<span class='b' hidden></span></button>";
var ph=document.createElement("div");ph.setAttribute("data-s365-bell-panel","");ph.style.cssText="position:relative;z-index:2147483000";document.body.appendChild(ph);
var pr=ph.attachShadow?ph.attachShadow({mode:"open"}):ph;pr.innerHTML="<style>:host{all:initial}"+CSS+"</style><div class='p' role='dialog' aria-label='Beskeder og nyheder' hidden></div>";
var bb=r.querySelector(".bb"),badge=r.querySelector(".b"),panel=pr.querySelector(".p");s365tools().appendChild(h);
function hid(id){return (P.bell_hidden||[]).indexOf(id)>=0;}
function vm(){return MSG.filter(function(m){return !hid(m.id||m.at+m.title);});}
function vn(){return NEWS.filter(function(n){return !hid("nyhed:"+n.id);});}
function strs(a){return (a||[]).map(String);}
function unread(){var seen=P.bell_seen||"",rd=strs(P.news_read),cl=strs(P.news_closed);
 return vm().filter(function(m){return m.at>seen;}).length+vn().filter(function(n){return rd.indexOf(n.id)<0&&cl.indexOf(n.id)<0;}).length;}
var navA=null;
function paint(){var n=unread();badge.hidden=!n;badge.textContent=n>9?"9+":String(n);bb.setAttribute("aria-label","Beskeder og nyheder"+(n?" – "+n+" nye":""));
 if(navA)navA.querySelector("i").textContent=n?String(n):"";}
var KI={klar:"✓",svar:"✉",foelg:"★",gave:"🎁",point:"S"};
function when(iso){var d=new Date(iso);if(isNaN(d))return "";var now=new Date(),t=("0"+d.getHours()).slice(-2)+":"+("0"+d.getMinutes()).slice(-2);
 if(d.toDateString()===now.toDateString())return "i dag "+t;var y=new Date(now);y.setDate(y.getDate()-1);if(d.toDateString()===y.toDateString())return "i går "+t;
 return d.getDate()+". "+["jan.","feb.","mar.","apr.","maj","jun.","jul.","aug.","sep.","okt.","nov.","dec."][d.getMonth()];}
function row(attr,icon,title,small,isNew,old,key){return "<div class='rw"+(old?" old":"")+"'><button type='button' class='it' "+attr+">"+icon+"<span style='flex:1;min-width:0'><span class='"+(isNew?"nw":"")+"'>"+esc(title)+"</span>"+(small?"<small>"+esc(small)+"</small>":"")+"</span>"+
 (isNew?"<span class='un' aria-label='Ny'></span>":"")+"</button><button type='button' class='rm' data-h='"+esc(key)+"' aria-label='Fjern "+esc(title)+" fra listen'>×</button></div>";}
function render(){var seen=PREV,rd=strs(P.news_read_prev),cl=strs(P.news_closed),ms=vm(),ns=vn();
 var o="<div class='hd'><h3 style='margin:0'>Beskeder</h3><button type='button' class='x' data-a='x' aria-label='Luk'>×</button></div>";
 if(!ms.length)o+="<p class='e' style='color:var(--muted,#A3ABA8);font-size:14px;margin:0 2px 10px'>Ingen beskeder lige nu. Her ser du, når et ønske er klar, når vi har svaret dig, og nyt om titler, du følger.</p>";
 ms.forEach(function(m){o+=row("data-m='"+esc(m.id||m.at+m.title)+"'","<span class='k "+esc(m.kind)+"' aria-hidden='true'>"+(KI[m.kind]||"•")+"</span>",m.title,(m.text||"")+(m.at?" · "+when(m.at):""),m.at>seen,false,m.id||m.at+m.title);});
 if(ns.length){o+="<h3 style='margin-top:12px'>Nyheder</h3>";
  ns.forEach(function(n){var c=cl.indexOf(n.id)>=0,nw=rd.indexOf(n.id)<0&&!c;o+=row("data-n='"+esc(n.id)+"'","<span class='k' style='background:rgba(127,127,127,.14);color:var(--fg,#F4F5F6)' aria-hidden='true'>★</span>",n.title,n.text||"",nw,c,"nyhed:"+n.id);});}
 panel.innerHTML=o;}
function place(){var gb=gbarBottom(),rc=bb.getBoundingClientRect();panel.style.cssText=gb==null?"top:"+(rc.bottom+8)+"px;right:"+Math.max(8,innerWidth-rc.right-80)+"px;width:min(420px,92vw)":"top:"+(gb+6)+"px;left:8px;right:8px";}
function save(b){try{return fetch("/api/prefs",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)}).then(function(r){return r.ok?r.json():null;}).then(function(j){if(j){var keep=P.news_read_prev;P=j;window.S365P=j;P.news_read_prev=keep;paint();if(OPEN)render();}}).catch(function(){});}catch(e){}}
function open(){if(OPEN)return;OPEN=true;PREV=P.bell_seen||"";P.news_read_prev=(P.news_read||[]).slice();render();place();panel.hidden=false;bb.setAttribute("aria-expanded","true");
 var f=panel.querySelector(".x");if(f)f.focus();P.bell_seen=new Date().toISOString().replace(/\.\d+Z$/,"Z");P.news_read=(P.news_read||[]).concat(NEWS.map(function(n){return n.id;}));paint();
 save({bell_seen:true,news_read:NEWS.map(function(n){return n.id;})});}
function close(){if(!OPEN)return;OPEN=false;panel.hidden=true;bb.setAttribute("aria-expanded","false");}
function go(id){if(window.S365Go){S365Go(id);return;}var el=document.getElementById(id);if(el)el.scrollIntoView({behavior:"smooth",block:"start"});}
bb.addEventListener("click",function(e){e.stopPropagation();OPEN?close():open();});
panel.addEventListener("click",function(e){e.stopPropagation();var b=e.target.closest("[data-a],[data-m],[data-n],[data-h]");if(!b)return;
 if(b.getAttribute("data-a")==="x"){close();bb.focus();return;}
 if(b.hasAttribute("data-h")){var k=b.getAttribute("data-h");P.bell_hidden=(P.bell_hidden||[]).concat([k]);render();paint();save({bell_hide:[k]});return;}
 if(b.hasAttribute("data-m")){var mid=b.getAttribute("data-m"),m=MSG.filter(function(x){return (x.id||x.at+x.title)===mid;})[0]||{},a=m.act||{};close();
  if(a.konto&&window.S365Konto)S365Konto.open();else if(a.type&&window.S365Find&&S365Find.title)S365Find.title(a.type,a.id);else if(window.S365Find)S365Find.open();return;}
 var nid=b.getAttribute("data-n"),n=NEWS.filter(function(x){return x.id===nid;})[0];if(!n)return;close();
 if(n.action==="shop"&&window.S365News&&S365News.shop){S365News.shop({});return;}
 // 2.22.1: nyheder uden egen pop-up (knap til et afsnit eller ingen knap) vises også som pop-up med titel og tekst
 var pn=n.popup?n:Object.assign({},n,{popup:{title:n.title,intro:n.text||"",steps:[],price:"",price_sub:"",contact:false,close:"Luk",art:n.art||"",
  read:n.section?{id:n.section,title:n.section_title||n.btn||n.section}:null}});
 if(window.S365News&&S365News.popup)S365News.popup(pn,CONTACT,{goSection:go});else if(n.section)go(n.section);});
document.addEventListener("click",function(e){var pa=e.composedPath();if(OPEN&&pa.indexOf(h)<0&&pa.indexOf(ph)<0)close();});
document.addEventListener("keydown",function(e){if(OPEN&&e.key==="Escape"){close();bb.focus();}});
window.addEventListener("resize",function(){if(OPEN)place();});
// menupunkt i burgermenuen (Jespers valg 3a)
(function(){var gs=document.querySelector(".gnav #hits")||document.querySelector(".gnav .gsearch");if(!gs)return;navA=document.createElement("a");navA.href="#";navA.setAttribute("data-nav","klokke");
 navA.innerHTML='<svg class="gi" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.9 1.9 0 0 0 3.4 0"/></svg><span>Beskeder og nyheder</span><i style="margin-left:auto;font-style:normal;background:#E0457B;color:#fff;border-radius:999px;padding:0 7px;font-size:12px;line-height:19px"></i>';
 navA.addEventListener("click",function(e){e.preventDefault();setTimeout(open,60);});gs.parentNode.insertBefore(navA,gs.nextSibling);
 var st=document.createElement("style");st.textContent='.gnav a[data-nav=klokke] i:empty{display:none}';document.head.appendChild(st);})();
function load(){var a=fetch("/api/find/klokke",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:"{}"}).then(function(r){return r.ok?r.json():null;}).then(function(j){if(j&&j.items)MSG=j.items;}).catch(function(){});
 var b=fetch("/api/nyheder",{credentials:"same-origin",cache:"no-store"}).then(function(r){return r.ok?r.json():null;}).then(function(d){if(d){NEWS=(d.news||[]).map(function(n){return Object.assign({},n,{id:String(n.id)});});CONTACT=d.contact;}}).catch(function(){});
 Promise.all([a,b]).then(function(){paint();if(OPEN)render();});}
load();setInterval(function(){if(!document.hidden)load();},120000);
window.S365Bell={open:open,refresh:load,paint:paint};
})();"""


@app.get("/api/klokke.js")
def api_klokke_js(req: Request):
    if not konto_allowed(req):
        return HTMLResponse("", status_code=401, media_type="application/javascript")
    return HTMLResponse(BELL_JS, media_type="application/javascript", headers={"Cache-Control": "private, max-age=300"})


@app.get("/api/status.js")
def api_status_js(req: Request):
    if not status_allowed(req):
        return HTMLResponse("", status_code=401, media_type="application/javascript")
    return HTMLResponse(STATUS_JS, media_type="application/javascript", headers={"Cache-Control": "private, max-age=300"})


# ---------------------------------------------------------------- nyheder (skrives i Fangarr › Guide › Nyheder)
# Fangarr laver alt: teksterne, farverne, illustrationerne og selve tegningen (JavaScript). Appen her henter det hvert
# 30. sekund, gemmer seneste svar i NEWS_FILE og viser det kun for kunder, der er logget ind og har accepteret reglerne.
# Fangarr får guidens afsnit (<section id> + overskrift) med, så knappen kan føre til et afsnit. Ingen kundedata sendes.
_news_lock = threading.Lock()
_news = {"data": None, "ok": False, "fails": 0, "sections": None, "site_mtime": None}


# 3.2.1: ingen orddeling ved bindestreg ("Plex-/konto") og ingen enlige ord på sidste linje (Jesper 1. dec.)
_NW_SKIP = ("head", "title", "script", "style", "code", "pre", "textarea", "svg", "option")
_NW_WORD = re.compile(r"(?<![\w\-])([0-9A-Za-zÆØÅæøåÉéÜüÖöÄä]+(?:-[0-9A-Za-zÆØÅæøåÉéÜüÖöÄä']+)+)(?![\w\-])")
NW_CSS = "<style>.nw{white-space:nowrap}p,li,dd,figcaption,.lead{text-wrap:pretty}h1,h2,h3,h4{text-wrap:balance}</style>"
_nw_cache = {"key": None, "doc": None}


def nobreak_hyphens(doc):
    """Sætter ord med bindestreg (Plex-konto, Stream365-guiden) i <span class="nw">, så linjen aldrig deles ved stregen.
    Kun i almindelig tekst – ikke i tags, attributter, script, style, code, pre eller svg."""
    out, skip = [], []
    for part in re.split(r"(<[^>]+>)", doc):
        if part.startswith("<"):
            m = re.match(r"<(/?)([a-zA-Z0-9]+)", part)
            if m and m.group(2).lower() in _NW_SKIP and not part.endswith("/>"):
                if m.group(1):
                    if skip and skip[-1] == m.group(2).lower():
                        skip.pop()
                else:
                    skip.append(m.group(2).lower())
            out.append(part)
        elif skip or "-" not in part:
            out.append(part)
        else:
            out.append(_NW_WORD.sub(r'<span class="nw">\1</span>', part))
    doc = "".join(out)
    return doc.replace("</head>", NW_CSS + "</head>", 1) if "</head>" in doc else NW_CSS + doc


def guide_doc(full):
    """Guidens HTML med orddelings-rettelsen (gemt, til filen ændres)."""
    key = (full, os.path.getmtime(full))
    if _nw_cache["key"] != key:
        with open(full, encoding="utf-8", errors="replace") as f:
            _nw_cache.update(key=key, doc=nobreak_hyphens(f.read()))
    return _nw_cache["doc"]


def site_sections():
    """Guidens afsnit: [{"id": …, "title": …}] fra <section id="…"> og den første overskrift i afsnittet."""
    path = guide_index()
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return []
    if _news["sections"] is not None and _news["site_mtime"] == mtime:
        return _news["sections"]
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            doc = f.read()
    except OSError:
        return []
    out, seen = [], set()
    for m in re.finditer(r"<section\b[^>]*\bid=[\"']([\w\-:.]{1,80})[\"'][^>]*>(.*?)(?=<section\b|</main>|</body>|$)", doc, flags=re.S | re.I):
        sid = m.group(1)
        if sid in seen:
            continue
        seen.add(sid)
        h = re.search(r"<h[1-4]\b[^>]*>(.*?)</h[1-4]>", m.group(2), flags=re.S | re.I)
        title = html.unescape(re.sub(r"<[^>]+>", " ", h.group(1))) if h else sid
        out.append({"id": sid, "title": _clean_text(title, 80) or sid})
        if len(out) >= 80:
            break
    _news.update(sections=out, site_mtime=mtime)
    return out


def news_fetch():
    try:
        r = httpx.post(NEWS_URL, json={"sections": site_sections()}, timeout=6)
        r.raise_for_status()
        data = r.json()
        if not isinstance(data, dict) or not isinstance(data.get("news"), list):
            raise ValueError("uventet svar")
    except Exception as e:
        with _news_lock:
            _news["fails"] += 1
            first = _news["fails"] == 1
            _news["ok"] = False
        if first:
            log.warning("Nyhederne kunne ikke hentes hos Fangarr (%s) – viser de senest hentede", e.__class__.__name__)
        return
    with _news_lock:
        if _news["fails"]:
            log.info("Nyhederne hentes igen hos Fangarr")
        changed = data.get("news") != (_news["data"] or {}).get("news") or data.get("js_v") != (_news["data"] or {}).get("js_v") \
            or data.get("contact") != (_news["data"] or {}).get("contact")
        _news.update(data=data, ok=True, fails=0)
    if changed:
        try:
            tmp = NEWS_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            os.replace(tmp, NEWS_FILE)
        except OSError as e:
            log.warning("Nyhederne kunne ikke gemmes (%s)", e.__class__.__name__)


def news_loop():
    try:
        with open(NEWS_FILE, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            _news["data"] = d
    except (OSError, ValueError):
        pass
    while True:
        news_fetch()
        time.sleep(NEWS_EVERY)


def news_for(uid):
    """De nyheder, denne kunde skal se lige nu (periode og "kun for nye brugere")."""
    d = _news["data"] or {}
    now = time.time()
    acc = None
    out = []
    for n in d.get("news") or []:
        if not isinstance(n, dict):
            continue
        if n.get("start_ts") and n["start_ts"] > now:
            continue
        if n.get("end_ts") and n["end_ts"] <= now:
            continue
        if n.get("only_new"):
            if acc is None:
                with _accept_lock:
                    acc = (_accepted_all().get(str(uid)) or {}).get("at") or ""
            try:
                days = (datetime.datetime.now() - datetime.datetime.fromisoformat(acc)).days if acc else 10 ** 6
            except ValueError:
                days = 10 ** 6
            if days >= int(d.get("new_days") or 14):
                continue
        out.append(n)
    return out


def news_allowed(req: Request):
    s = session(req)
    return s if NEWS_ON and s is not None and has_accepted(s[0]) else None


@app.get("/api/nyheder")
def api_news(req: Request):
    s = news_allowed(req)
    if not s:
        return JSONResponse({"detail": "log ind først"}, status_code=401)
    d = _news["data"] or {}
    shop = d.get("shop") if isinstance(d.get("shop"), dict) and d["shop"].get("open") and kob_token() else None
    return JSONResponse({"news": news_for(s[0]), "contact": d.get("contact"), "shop": shop}, headers={"Cache-Control": "no-store"})


# ---------------------------------------------------------------- køb i guiden ("Få flere ønsker")
# Appen her sender kun Plex-id og brugernavn på den indloggede kunde til Fangarr (aldrig hvad browseren påstår) og
# viser svaret. Fangarr finder kunden, regner beløbet ud, lægger det på næste betaling og retter Seerr.
_kob = {"token": None, "mtime": None}


def kob_token():
    t = (os.environ.get("NYT_TOKEN") or "").strip()
    if t:
        return t
    try:
        m = os.path.getmtime(KOB_TOKEN_FILE)
    except OSError:
        return ""
    if _kob["mtime"] != m:
        try:
            with open(KOB_TOKEN_FILE, encoding="utf-8") as f:
                _kob.update(token=f.read().strip(), mtime=m)
        except OSError:
            return ""
    return _kob["token"] if len(_kob["token"] or "") >= 32 else ""


def kob_call(path, body):
    t = kob_token()
    if not t:
        return JSONResponse({"detail": "Køb i guiden er ikke sat op."}, status_code=404)
    try:
        r = httpx.post(KOB_URL + path, json=body, headers={"X-Nyt-Token": t}, timeout=12)
    except Exception as e:
        log.warning("Køb i guiden: Fangarr svarer ikke (%s)", e.__class__.__name__)
        return JSONResponse({"detail": "Det kan ikke lade sig gøre lige nu. Prøv igen om lidt."}, status_code=503)
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code == 404:
        return JSONResponse({"detail": "Køb i guiden er ikke åbent."}, status_code=404)
    if r.status_code >= 400:
        detail = data.get("detail") if isinstance(data.get("detail"), str) else "Det kan ikke lade sig gøre lige nu."
        return JSONResponse({"detail": detail}, status_code=r.status_code if r.status_code in (400, 409, 429) else 502)
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


async def kob_body(req: Request, s):
    origin = (req.headers.get("origin") or "").rstrip("/")
    if origin and origin != PUBLIC_URL:
        return None
    try:
        raw = await req.body()
        b = json.loads(raw) if len(raw) <= 2000 else None
    except Exception:
        b = None
    if not isinstance(b, dict):
        return None
    out = {"uid": s[0], "name": s[1], "what": "buy" if b.get("what") == "buy" else "package"}
    for k in ("package", "film", "tv", "expect"):
        if k in b and isinstance(b[k], (str, int, float)) and not isinstance(b[k], bool):
            out[k] = b[k]
    return out


@app.get("/api/kob")
def api_kob(req: Request):
    s = news_allowed(req)
    if not s:
        return JSONResponse({"detail": "Log ind først."}, status_code=401)
    return kob_call("/mig", {"uid": s[0], "name": s[1]})


@app.post("/api/kob/tilbud")
async def api_kob_quote(req: Request):
    s = news_allowed(req)
    if not s:
        return JSONResponse({"detail": "Log ind først."}, status_code=401)
    b = await kob_body(req, s)
    if b is None:
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    return kob_call("/tilbud", b)


@app.post("/api/kob/vaelg")
async def api_kob_choose(req: Request):
    s = news_allowed(req)
    if not s:
        return JSONResponse({"detail": "Log ind først."}, status_code=401)
    b = await kob_body(req, s)
    if b is None:
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    res = kob_call("/vaelg", b)
    if res.status_code == 200:
        log.info("Køb i guiden: Plex-kontoen %s har valgt (%s)", s[1] or s[0], b.get("what"))
    return res


@app.get("/api/nyheder.js")
def api_news_js(req: Request):
    if not news_allowed(req):
        return HTMLResponse("", status_code=401, media_type="application/javascript")
    js = (_news["data"] or {}).get("js") or ""
    body = (js + "\n;window.S365News&&window.S365News.guide();") if js else ""
    return HTMLResponse(body, media_type="application/javascript", headers={"Cache-Control": "private, no-cache"})


# ---------------------------------------------------------------- tæller (læses af Fangarr, fanen Guide)
# Én fil pr. dag i STAT_DIR (fx 2026-11-15.jsonl), én linje pr. hændelse: login, besøg, afsnit, søgning.
# Der gemmes Plex-id, brugernavn og tidspunkt – ingen IP-adresser. Filer ældre end STAT_DAYS dage slettes.
_stat_lock = threading.Lock()
_stat = {"last": {}, "rate": {}, "cleaned": ""}


def stat_excluded(uid, name):
    return not STAT_ON or str(uid).lower() in STAT_EXCLUDE or str(name or "").lower() in STAT_EXCLUDE


def _clean_text(v, n):
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", str(v or ""))).strip()[:n]


def stat_log(uid, name, event, **fields):
    """Skriv én hændelse. Fejl her må aldrig give brugeren en fejl."""
    if stat_excluded(uid, name):
        return
    now = datetime.datetime.now()
    row = {"t": now.isoformat(timespec="seconds"), "uid": str(uid), "user": str(name or ""), "e": event}
    row.update({k: v for k, v in fields.items() if v})
    try:
        with _stat_lock:
            os.makedirs(STAT_DIR, exist_ok=True)
            day = now.strftime("%Y-%m-%d")
            with open(os.path.join(STAT_DIR, day + ".jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            if _stat["cleaned"] != day:
                _stat["cleaned"] = day
                limit = (now - datetime.timedelta(days=STAT_DAYS)).strftime("%Y-%m-%d")
                for fn in os.listdir(STAT_DIR):
                    if re.fullmatch(r"\d{4}-\d\d-\d\d\.jsonl", fn) and fn[:10] < limit:
                        os.remove(os.path.join(STAT_DIR, fn))
    except OSError as e:
        log.warning("Tælleren kunne ikke skrive (%s)", e.__class__.__name__)


def stat_visit(uid, name):
    """Et besøg = brugeren åbner guiden efter mindst 30 minutters pause."""
    if stat_excluded(uid, name):
        return
    now = time.time()
    with _stat_lock:
        new = now - _stat["last"].get(str(uid), 0) > STAT_VISIT_GAP
        _stat["last"][str(uid)] = now
    if new:
        stat_log(uid, name, "visit")


def stat_rate_ok(uid, n):
    """Højst 120 hændelser pr. bruger pr. 10 minutter – resten smides væk."""
    now, key = time.time(), str(uid)
    with _stat_lock:
        start, used = _stat["rate"].get(key, (now, 0))
        if now - start > 600:
            start, used = now, 0
        ok = used + n <= 120
        _stat["rate"][key] = (start, used + n if ok else used)
        return ok


def stat_copy_accepted():
    """Kopi af listen over accepterede regler til Fangarr (uden dine egne konti)."""
    if not STAT_ON:
        return
    try:
        d = {k: v for k, v in _accepted_all().items() if not stat_excluded(k, (v or {}).get("user"))}
        os.makedirs(STAT_DIR, exist_ok=True)
        tmp = os.path.join(STAT_DIR, "accepteret.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, os.path.join(STAT_DIR, "accepteret.json"))
    except OSError as e:
        log.warning("Listen over accepterede regler kunne ikke kopieres til tælleren (%s)", e.__class__.__name__)


STAT_JS = r"""(function(){
var q=[],timer=null,done={},cur=null,ticks=0,lastQ="";
function flush(){if(!q.length)return;var b=JSON.stringify({events:q.splice(0,20)});
 try{if(navigator.sendBeacon&&navigator.sendBeacon("/api/stat",new Blob([b],{type:"application/json"})))return;}catch(e){}
 try{fetch("/api/stat",{method:"POST",credentials:"same-origin",keepalive:true,headers:{"Content-Type":"application/json"},body:b}).catch(function(){});}catch(e){}}
function push(ev){q.push(ev);clearTimeout(timer);timer=setTimeout(flush,2000);}
function txt(el){return (el.textContent||"").replace(/\s+/g," ").trim().slice(0,80);}
function list(){
 var a=[].slice.call(document.querySelectorAll("section[id],article[id]")).filter(function(e){return e.id!=="s365s"&&!e.closest("#s365s");});
 a=a.filter(function(e){return !e.querySelector("section[id],article[id]");});
 if(a.length>=3)return {mode:"box",els:a};
 return {mode:"head",els:[].slice.call(document.querySelectorAll("h2[id],h3[id]")).filter(function(e){return !e.closest("#s365s");})};}
function title(el){if(/^H\d$/.test(el.tagName))return txt(el);var h=el.querySelector("h1,h2,h3,h4");return h?txt(h):el.id;}
function current(){var L=list(),mid=window.innerHeight/2,hit=null,i,r;
 for(i=0;i<L.els.length;i++){r=L.els[i].getBoundingClientRect();if(!r.width&&!r.height)continue;
  if(L.mode==="box"){if(r.top<=mid&&r.bottom>mid){hit=L.els[i];break;}}
  else if(r.top<=mid)hit=L.els[i];else break;}
 return hit;}
setInterval(function(){if(document.hidden)return;var el=current();
 if(!el){cur=null;ticks=0;return;}
 if(el!==cur){cur=el;ticks=0;return;}
 if(++ticks===5&&!done[el.id]){done[el.id]=1;push({e:"section",id:el.id,title:title(el)});}},1000);
var st=null;
document.addEventListener("input",function(ev){var el=ev.target;
 if(!el||el.tagName!=="INPUT"||el.closest("#s365s"))return;
 var isSearch=el.type==="search"||/s(ø|oe)g|search/i.test((el.placeholder||"")+" "+(el.id||"")+" "+(el.name||"")+" "+(el.getAttribute("aria-label")||""));
 if(!isSearch)return;clearTimeout(st);
 st=setTimeout(function(){var v=(el.value||"").replace(/\s+/g," ").trim().toLowerCase().slice(0,60);
  if(v.length>=3&&v!==lastQ){lastQ=v;var hb=document.getElementById("hits"),ev={e:"search",q:v};
   if(hb)ev.h=String(hb.querySelectorAll("a").length);push(ev);}},1500);},true);
window.addEventListener("pagehide",flush);
document.addEventListener("visibilitychange",function(){if(document.hidden)flush();});
})();"""


@app.post("/api/stat")
async def api_stat(req: Request):
    """Tælleren: hvilke afsnit en indlogget bruger har læst, og hvad der er søgt efter. Svarer altid kort og uden indhold."""
    s = session(req)
    if not s or not has_accepted(s[0]):
        return JSONResponse({"detail": "log ind først"}, status_code=401)
    origin = (req.headers.get("origin") or "").rstrip("/")
    if origin and origin != PUBLIC_URL:   # kun fra vores egen side
        return JSONResponse({"error": "origin"}, status_code=403)
    empty = HTMLResponse("", status_code=204)
    if stat_excluded(s[0], s[1]):
        return empty
    try:
        body = await req.body()
        events = json.loads(body).get("events") if len(body) <= 8000 else None
    except Exception:
        events = None
    if not isinstance(events, list):
        return empty
    events = [e for e in events[:20] if isinstance(e, dict)]
    if not events or not stat_rate_ok(s[0], len(events)):
        return empty
    stat_visit(s[0], s[1])
    for e in events:
        if e.get("e") == "section" and re.fullmatch(r"[\w\-:.]{1,80}", str(e.get("id") or "")):
            stat_log(s[0], s[1], "section", id=str(e["id"]), title=_clean_text(e.get("title"), 80))
        elif e.get("e") == "news" and str(e.get("id") or "").isdigit() and e.get("a") in ("seen", "click", "popup", "contact", "close"):
            stat_log(s[0], s[1], "news", id=int(e["id"]), a=e["a"])
        elif e.get("e") == "search":
            term = _clean_text(e.get("q"), 60).lower()
            if len(term) >= 3:
                h = str(e.get("h") or "")      # antal svar i guidens søgning (fra Fangarr 2.2.0) – "0" = intet svar
                stat_log(s[0], s[1], "search", q=term, h=h if h.isdigit() and len(h) <= 4 else None)
    return empty


@app.get("/api/stat.js")
def api_stat_js(req: Request):
    s = session(req)
    if not s or not has_accepted(s[0]) or stat_excluded(s[0], s[1]):
        return HTMLResponse("", status_code=401, media_type="application/javascript")
    return HTMLResponse(STAT_JS, media_type="application/javascript", headers={"Cache-Control": "private, max-age=300"})


# ---------------------------------------------------------------- temaer (Mørk og Varm – fra 28. nov. 2026; Lys fjernet i 3.13.0, 3. dec. 2026)
# Kunden vælger tema i guiden (knapperne "Udseende" øverst på forsiden). Valget gemmes i browseren
# (localStorage "s365tema") på hver enhed. Mørk er standard og ser ud præcis som før.
# Temaet sættes i <head>, før siden tegnes (intet blink). Guidens egne farvevariabler (--bg, --fg, --mint …) skiftes,
# og nogle få faste farver i guidens stilark laves om til variabler, når siden sendes (index.html på disken røres ikke).
# Plakateksemplerne (.poster, .chip) beholder de mørke farver, fordi de viser, hvordan plakaterne ser ud i Plex.
# Driftlinjen og nyhederne ligger i deres egen skygge og læser variablerne --d-* og --n-*.
TEMA_ON = os.environ.get("TEMA", "1") != "0"
TEMA_NAVNE = ("mork", "varm")
_DARK_VARS = ("--fg:#F4F5F6;--mint:#58D9AE;--mint-ink:#062219;--yellow:#FFD54F;--amber:#F7C35F;--coral:#FF8A80;"
              "--green:#6FE3BC;--pink:#F4A7D3;--sky:#8CC8FF;--purple:#F7D58A;--gold:#F2C94C;--line:#262A30;"
              "--muted:#A3ABA8;--surface:#15171B;--surface-2:#1C1F24;--bg:#0B0C0E;--acc-rgb:88,217,174")
TEMA_CSS = (
    "html[data-tema=varm]{color-scheme:dark;--bg:#24201C;--surface:#2E2924;--surface-2:#38322C;--line:#4A4239;"
    "--fg:#F3EEE7;--muted:#BDB2A4;--mint:#F0D39A;--mint-ink:#2A1E08;--acc-rgb:240,211,154;--soft:#DCD2C5;--soft2:#E6DED3;"
    "--nav:#1E1A17;--bar:rgba(36,32,28,.94);--pill:rgba(11,12,14,.92);"
    "--d-bg:#2C251D;--d-line:rgba(240,211,154,.5);--d-fg:#F3EEE7;--d-ok:#F0D39A;--d-accent:#F0D39A;--d-edge:rgba(243,238,231,.28);"
    "--d-chip:rgba(36,32,28,.6);--d-chipline:rgba(243,238,231,.16);--d-soft:#DCD2C5;--d-card:#24201C;--d-cardline:#4A4239;"
    "--d-muted:#BDB2A4;--d-na:#24201C;--d-note:#38322C;--d-noteline:#4A4239;--d-notefg:#E6DED3}"
    "html[data-tema] :is(.poster,.chip,.player){" + _DARK_VARS + "}"
)
TEMA_HEAD = ("<style id=\"s365-tema\">" + TEMA_CSS + "</style><script>(function(){try{var t=(window.S365P&&S365P.theme)||localStorage.getItem(\"s365tema\");"
             "if(t===\"lys\"){t=\"mork\";try{localStorage.setItem(\"s365tema\",t);}catch(e){}}"
             "if(t===\"varm\"){document.documentElement.setAttribute(\"data-tema\",t);"
             "var m=document.querySelector('meta[name=\"theme-color\"]');if(m)m.content=\"#24201C\";}}catch(e){}})();</script>")
# Faste farver i guidens stilark, der laves om til variabler (standardværdien er den gamle farve, så Mørk er uændret).
_TEMA_SWAP = [(re.compile(r"#C9CFCD\b", re.I), "var(--soft,#C9CFCD)"), (re.compile(r"#D3D8D6\b", re.I), "var(--soft2,#D3D8D6)"),
              (re.compile(r"#0E1012\b", re.I), "var(--nav,#0E1012)"), (re.compile(r"rgba\(11,\s*12,\s*14,\s*\.94\)"), "var(--bar,rgba(11,12,14,.94))"),
              (re.compile(r"rgba\(88,\s*217,\s*174,"), "rgba(var(--acc-rgb,88,217,174),")]




def tema_doc(doc):
    """Sætter temaet ind i guidens side: farver i <style> som variabler + TEMA_HEAD før </head>."""
    def fix(m):
        css = m.group(2)
        for rx, new in _TEMA_SWAP:
            css = rx.sub(new, css)
        return m.group(1) + css + m.group(3)
    doc = re.sub(r"(<style\b[^>]*>)(.*?)(</style>)", fix, doc, flags=re.S | re.I)
    return doc.replace("</head>", TEMA_HEAD + "</head>", 1) if "</head>" in doc else TEMA_HEAD + doc


TEMA_JS = r"""(function(){
if(window.S365Tema)return;
var V=[["mork","Mørk","#0B0C0E","#58D9AE"],["varm","Varm","#24201C","#F0D39A"]];
var META={mork:"#0B0C0E",varm:"#24201C"};
function cur(){var t=document.documentElement.getAttribute("data-tema");return t==="varm"?t:"mork";}
var css=":host{all:initial;display:block}*{box-sizing:border-box}"+
".t{display:flex;flex-wrap:wrap;align-items:center;gap:8px;font:600 14px/1.2 'DM Sans','Segoe UI',system-ui,sans-serif;color:var(--muted,#A3ABA8)}"+
".g{display:inline-flex;gap:4px;padding:4px;border-radius:999px;background:var(--surface,#15171B);border:1px solid var(--line,#262A30)}"+
"button{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:7px;min-height:36px;padding:0 13px 0 8px;border-radius:999px;color:var(--fg,#F4F5F6);font:600 14px/1 'DM Sans','Segoe UI',system-ui,sans-serif}"+
"button:hover{background:rgba(var(--acc-rgb,88,217,174),.12)}button:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}"+
"button[aria-pressed=true]{background:var(--mint,#58D9AE);color:var(--mint-ink,#062219)}"+
"i{width:18px;height:18px;border-radius:50%;flex:none;box-shadow:inset 0 0 0 1px rgba(127,127,127,.55)}"+
"";
var all=[];
function make(cls,label){
 var host=document.createElement("div");host.setAttribute("data-s365-tema","");
 var root=host.attachShadow?host.attachShadow({mode:"open"}):host;
 var st=document.createElement("style");st.textContent=css;root.appendChild(st);
 var w=document.createElement("div");w.className=cls;
 w.innerHTML='<div class="t" role="group" aria-label="Vælg udseende"><span>'+label+'</span><span class="g">'+V.map(function(v){
  return '<button type="button" data-t="'+v[0]+'"><i style="background:linear-gradient(135deg,'+v[2]+' 0 55%,'+v[3]+' 55%)" aria-hidden="true"></i>'+v[1]+'</button>';}).join("")+'</span></div>';
 root.appendChild(w);
 w.querySelectorAll("button").forEach(function(b){b.addEventListener("click",function(){set(b.getAttribute("data-t"));});});
 all.push(w);return host;}
function paint(){var t=cur();all.forEach(function(w){w.querySelectorAll("button").forEach(function(b){b.setAttribute("aria-pressed",b.getAttribute("data-t")===t?"true":"false");});});}
function set(t){
 if(t==="mork")document.documentElement.removeAttribute("data-tema");else document.documentElement.setAttribute("data-tema",t);
 try{localStorage.setItem("s365tema",t);}catch(e){}
 try{fetch("/api/prefs",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({theme:t})});}catch(e){}
 var m=document.querySelector('meta[name="theme-color"]');if(m)m.content=META[t];
 paint();
}
// 2.20.0 (Jesper 30. nov.): Udseende står i Min konto og gemmes på kundens konto (/api/prefs) – ikke længere på forsiden.
paint();
window.S365Tema={set:set,get:cur,widget:function(){var h=make("hr","");paint();return h;}};
})();"""


@app.post("/api/prefs")
async def api_prefs(req: Request):
    s = session(req)
    if s is None or not has_accepted(s[0]):
        return JSONResponse({"detail": "Log ind først."}, status_code=401)
    origin = (req.headers.get("origin") or "").rstrip("/")
    if origin and origin != PUBLIC_URL:
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    try:
        raw = await req.body()
        b = json.loads(raw) if len(raw) <= 3000 else None
    except Exception:
        b = None
    if not isinstance(b, dict):
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    return JSONResponse(prefs_update(s[0], b), headers={"Cache-Control": "no-store"})


OENSK_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "oensk")


@app.get("/oensk/{name}")
def oensk_img(name: str, req: Request):
    """2.23.1: billederne til guiden "Sådan ønsker du" (ligger i repoet, nyt-login/oensk/)."""
    if not logged_in(req) or not re.fullmatch(r"[0-9a-z-]+\.webp", name):
        return JSONResponse({"detail": "Siden findes ikke."}, status_code=404)
    path = os.path.join(OENSK_DIR, name)
    if not os.path.isfile(path):
        return JSONResponse({"detail": "Siden findes ikke."}, status_code=404)
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "private, max-age=86400"})


@app.get("/api/tema.js")
def api_tema_js(req: Request):
    if not TEMA_ON or not logged_in(req):
        return HTMLResponse("", status_code=401, media_type="application/javascript")
    return HTMLResponse(TEMA_JS, media_type="application/javascript", headers={"Cache-Control": "private, max-age=300"})


# ---------------------------------------------------------------- Min konto (fra 29. nov. 2026, Fangarr 2.6.0)
# Knappen "Min konto" i toppen af guiden (telefon) og øverst i menuen (computer) åbner kundens egne oplysninger:
# abonnement, næste betaling, betalinger, Seerr-ønsker, seneste ønsker, login til Plex og IPTV, henvisninger og hjælp.
# Appen her sender kun Plex-id og brugernavn på den indloggede kunde til Fangarr (samme nøgle som "Få flere ønsker"),
# og Fangarr svarer kun med den kundes egne oplysninger. Kodeord og IPTV-koder hentes først, når kunden trykker "Vis".
KONTO_ON = os.environ.get("KONTO", "1") != "0"
KONTO_URL = (os.environ.get("KONTO_URL") or KOB_URL.rsplit("/", 1)[0] + "/konto").rstrip("/")


def konto_allowed(req: Request):
    s = session(req)
    return s if KONTO_ON and s is not None and has_accepted(s[0]) else None


def konto_call(path, body):
    t = kob_token()
    if not t:
        return JSONResponse({"detail": "Min konto er ikke sat op."}, status_code=404)
    try:
        r = httpx.post(KONTO_URL + path, json=body, headers={"X-Nyt-Token": t}, timeout=15)
    except Exception as e:
        log.warning("Min konto: Fangarr svarer ikke (%s)", e.__class__.__name__)
        return None, JSONResponse({"detail": "Det kan ikke lade sig gøre lige nu. Prøv igen om lidt."}, status_code=503)
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400:
        detail = data.get("detail") if isinstance(data.get("detail"), str) else "Det kan ikke lade sig gøre lige nu."
        return None, JSONResponse({"detail": detail}, status_code=r.status_code if r.status_code in (400, 404, 409, 429) else 502)
    return data, None


@app.get("/api/konto")
def api_konto(req: Request):
    s = konto_allowed(req)
    if not s:
        return JSONResponse({"detail": "Log ind først."}, status_code=401)
    res = konto_call("/mig", {"uid": s[0], "name": s[1]})
    if not isinstance(res, tuple):
        return res
    data, err = res
    if err:
        return err
    with _accept_lock:
        a = _accepted_all().get(str(s[0])) or {}
    data["rules_at"] = (a.get("at") or "")[:10]
    data["contact"] = (_news["data"] or {}).get("contact")
    stat_log(s[0], s[1], "section", s="min-konto")
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


@app.post("/api/konto/kode")
async def api_konto_code(req: Request):
    s = konto_allowed(req)
    if not s:
        return JSONResponse({"detail": "Log ind først."}, status_code=401)
    origin = (req.headers.get("origin") or "").rstrip("/")
    if origin and origin != PUBLIC_URL:
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    try:
        raw = await req.body()
        b = json.loads(raw) if len(raw) <= 500 else None
    except Exception:
        b = None
    if not isinstance(b, dict) or b.get("kind") not in ("plex", "iptv") or not isinstance(b.get("id"), int):
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    res = konto_call("/kode", {"uid": s[0], "name": s[1], "kind": b["kind"], "id": b["id"]})
    if not isinstance(res, tuple):
        return res
    data, err = res
    if err:
        return err
    log.info("Min konto: Plex-kontoen %s så en kode (%s)", s[1] or s[0], b["kind"])
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


@app.post("/api/konto/fjern")
async def api_konto_remove(req: Request):
    """2.7.0: kunden fjerner sit eget Seerr-ønske (Fangarr tjekker selv, at intet er hentet)."""
    s = konto_allowed(req)
    if not s:
        return JSONResponse({"detail": "Log ind først."}, status_code=401)
    origin = (req.headers.get("origin") or "").rstrip("/")
    if origin and origin != PUBLIC_URL:
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    try:
        raw = await req.body()
        b = json.loads(raw) if len(raw) <= 200 else None
    except Exception:
        b = None
    if not isinstance(b, dict) or not isinstance(b.get("id"), int):
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    res = konto_call("/fjern", {"uid": s[0], "name": s[1], "id": b["id"]})
    if not isinstance(res, tuple):
        return res
    data, err = res
    if err:
        return err
    log.info("Min konto: Plex-kontoen %s fjernede et Seerr-ønske", s[1] or s[0])
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


@app.post("/api/konto/send/{kind}")
async def api_konto_send(kind: str, req: Request):
    """2.7.0: Henvis en ven, Meld en fejl og Ønske til abonnementet fra Min konto – sendes videre til Fangarr."""
    s = konto_allowed(req)
    if not s:
        return JSONResponse({"detail": "Log ind først."}, status_code=401)
    if kind not in ("ven", "fejl", "aendring"):
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    origin = (req.headers.get("origin") or "").rstrip("/")
    if origin and origin != PUBLIC_URL:
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    try:
        raw = await req.body()
        b = json.loads(raw) if len(raw) <= 3000 else None
    except Exception:
        b = None
    if not isinstance(b, dict):
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    keep = {"ven": ("name", "method", "value", "note", "consent"), "fejl": ("what", "device", "title", "text"),
            "aendring": ("choice", "freq", "text")}[kind]
    body = {k: b.get(k) for k in keep}
    body.update({"uid": s[0], "name_plex": s[1]})
    res = konto_call("/send/" + kind, body)
    if not isinstance(res, tuple):
        return res
    data, err = res
    if err:
        return err
    log.info("Min konto: Plex-kontoen %s sendte %s", s[1] or s[0], kind)
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


KONTO_JS = r"""(function(){
if(window.S365Konto)return;
var FT="Outfit,'DM Sans',system-ui,sans-serif",FB="'DM Sans',system-ui,-apple-system,'Segoe UI',Roboto,sans-serif";
function esc(v){return String(v==null?"":v).replace(/[&<>"']/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}
function kr(v){v=Number(v)||0;var s=Math.abs(Math.round(v)).toString().replace(/\B(?=(\d{3})+(?!\d))/g,".");return(v<0?"−":"")+s+" kr.";}
var I={out:'<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 17l5-5-5-5M15 12H4"/>',user:'<path d="M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c0-4 4-6 8-6s8 2 8 6"/>',x:'<path d="M6 6l12 12M18 6L6 18"/>',
copy:'<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/>',ok:'<path d="M5 12l5 5 9-10"/>'};
function ic(n,s){return '<svg width="'+(s||18)+'" height="'+(s||18)+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+I[n]+'</svg>';}
var BTN_CSS=":host{all:initial;display:inline-flex}*{box-sizing:border-box}"+
"button{all:unset;box-sizing:border-box;cursor:pointer;display:inline-flex;align-items:center;gap:7px;min-height:40px;padding:0 14px;border-radius:999px;"+
"font:700 14px/1 "+FB+";color:var(--mint,#58D9AE);border:1px solid rgba(var(--acc-rgb,88,217,174),.5);white-space:nowrap}"+
"button:hover{background:rgba(var(--acc-rgb,88,217,174),.12)}button:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}"+
".full{width:100%;justify-content:center;min-height:44px;margin:4px 0 12px}.lbl-s{display:none}@media(max-width:420px){.lbl-l,.lbl-l2{display:none}.lbl-s{display:inline}}";
function button(cls,full){var h=document.createElement("span");h.setAttribute("data-s365-konto","");if(cls)h.style.cssText=cls;
var r=h.attachShadow?h.attachShadow({mode:"open"}):h;r.innerHTML="<style>"+BTN_CSS+"</style><button type='button' class='"+(full?"full":"")+"' aria-haspopup='dialog'>"+ic("user")+"<span><span class='lbl-l'>Min </span>"+(full?"konto":"<span class='lbl-s'>K</span><span class='lbl-l2'>k</span>onto")+"</span></button>";
if(full)r.querySelector(".lbl-l").className="";
r.querySelector("button").addEventListener("click",function(e){open(e.currentTarget);});return h;}
var CSS=":host{all:initial}*{box-sizing:border-box}"+
".ov{position:fixed;inset:0;z-index:2147483000;background:rgba(4,5,6,.72);display:flex;align-items:flex-end;justify-content:center;font:15px/1.5 "+FB+";-webkit-font-smoothing:antialiased;opacity:0;transition:opacity .18s}.ov.in{opacity:1}"+
".sh{width:100%;max-width:600px;max-height:calc(100% - 28px);display:flex;flex-direction:column;background:var(--bg,#0B0C0E);color:var(--fg,#F4F5F6);border-radius:24px 24px 0 0;overflow:hidden;border:1px solid var(--line,#262A30);transform:translateY(30px);transition:transform .22s ease-out}.ov.in .sh{transform:none}"+
"@media(min-width:760px){.ov{align-items:center}.sh{border-radius:24px;max-height:calc(100% - 64px)}}"+
".hd{flex:none;display:flex;align-items:flex-start;justify-content:space-between;gap:12px;padding:18px 18px 10px}"+
".ey{font-size:12px;letter-spacing:.14em;font-weight:700;color:var(--mint,#58D9AE)}h1{margin:2px 0 0;font:700 26px/1.15 "+FT+"}"+
".out{all:unset;cursor:pointer;box-sizing:border-box;display:inline-flex;align-items:center;gap:6px;min-height:40px;padding:0 14px;margin-left:auto;margin-right:8px;border-radius:999px;border:1px solid var(--line,#262A30);color:var(--fg,#F4F5F6);font-weight:700;font-size:14px}.out:hover{border-color:var(--coral,#FF8A80);color:var(--coral,#FF8A80)}.out:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}.x{all:unset;cursor:pointer;width:44px;height:44px;border-radius:50%;display:grid;place-items:center;color:var(--muted,#A3ABA8);background:var(--surface,#15171B)}"+
".ps{flex:none;padding:0 16px 10px}.ps:empty{display:none}"+
".bd{flex:1;min-height:0;overflow-y:auto;padding:4px 16px 22px;display:flex;flex-direction:column;gap:12px;overscroll-behavior:contain}"+
".c{background:var(--surface,#15171B);border:1px solid var(--line,#262A30);border-radius:16px;padding:16px;display:flex;flex-direction:column;gap:10px}"+
"h2{margin:0;font:700 18px/1.25 "+FT+"}.r{display:flex;justify-content:space-between;gap:12px;font-size:14px;line-height:1.4}.r>span:first-child{color:var(--muted,#A3ABA8)}.r>span:last-child{text-align:right}"+
".hr{height:1px;background:var(--line,#262A30)}.b{font-weight:700}.mu{color:var(--muted,#A3ABA8);font-size:13px;line-height:1.45}"+
".pills{display:flex;gap:8px;flex-wrap:wrap}.p{font-size:12px;font-weight:700;padding:4px 10px;border-radius:999px;background:var(--surface-2,#1C1F24);color:var(--fg,#F4F5F6)}.p.on{background:var(--mint,#58D9AE);color:var(--mint-ink,#062219)}"+
".big{display:flex;justify-content:space-between;align-items:baseline;gap:12px}.big b{font:700 30px/1 "+FT+"}"+
".note{display:flex;gap:10px;padding:10px 12px;border-radius:12px;background:rgba(var(--acc-rgb,88,217,174),.08);border:1px solid rgba(var(--acc-rgb,88,217,174),.35);font-size:13px;line-height:1.4}.note b{color:var(--mint,#58D9AE)}"+
".g2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.tile{background:var(--surface-2,#1C1F24);border-radius:12px;padding:12px}.tile b{display:block;font:700 24px/1.1 "+FT+"}.tile i{font-style:normal;font-size:14px;color:var(--muted,#A3ABA8)}"+
".btns{display:flex;gap:10px;flex-wrap:wrap}.bt{all:unset;cursor:pointer;flex:1;min-width:130px;text-align:center;min-height:44px;display:flex;align-items:center;justify-content:center;border-radius:999px;font-weight:700;font-size:14px;border:1px solid var(--line,#262A30);color:var(--fg,#F4F5F6);text-decoration:none}"+
".bt.pri{background:var(--mint,#58D9AE);color:var(--mint-ink,#062219);border-color:transparent}.bt:focus-visible,.x:focus-visible,.sm:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}"+
".w{display:flex;align-items:center;gap:12px;font-size:14px;line-height:1.35}.w>div{flex:1;min-width:0}.w small{display:block;color:var(--muted,#A3ABA8);font-size:12px}"+
".st{flex:none;font-size:12px;font-weight:700;padding:4px 10px;border-radius:999px;background:var(--surface-2,#1C1F24)}.st.ok{background:var(--mint,#58D9AE);color:var(--mint-ink,#062219)}.st.busy{background:#F7C35F;color:#2A1E08}.st.no{background:#FF8A80;color:#2A0C09}"+
".lg{display:flex;align-items:center;gap:8px;font-size:14px;min-height:36px}.lg>span:first-child{flex:none;width:92px;color:var(--muted,#A3ABA8)}.lg code{flex:1;min-width:0;font:14px/1.3 ui-monospace,Menlo,monospace;overflow-wrap:anywhere}"+
".sm{all:unset;cursor:pointer;color:var(--mint,#58D9AE);font-weight:700;font-size:13px;padding:8px 10px;border-radius:8px;min-height:28px;display:inline-flex;align-items:center}.sm.ic{color:var(--muted,#A3ABA8)}"+
".sub{font-size:13px;font-weight:700;color:var(--soft,#C9CFCD)}.err{color:#FF8A80;font-size:13px}.ld{padding:40px 0;text-align:center;color:var(--muted,#A3ABA8)}"+
"a{color:var(--mint,#58D9AE)}"+
".f{display:flex;flex-direction:column;gap:6px}.f>label,.lb{font-size:13px;font-weight:700;color:var(--soft,#C9CFCD)}"+
"input[type=text],input[type=tel],textarea,select{all:unset;box-sizing:border-box;width:100%;min-height:46px;padding:11px 14px;border-radius:12px;background:var(--surface-2,#1C1F24);border:1px solid var(--line,#262A30);color:var(--fg,#F4F5F6);font:15px/1.4 "+FB+"}"+
"textarea{min-height:86px;white-space:pre-wrap}input:focus,textarea:focus,select:focus{border-color:var(--mint,#58D9AE)}select{appearance:auto}"+
".chips{display:flex;gap:8px;flex-wrap:wrap}.chip{all:unset;cursor:pointer;box-sizing:border-box;min-height:40px;padding:0 14px;display:inline-flex;align-items:center;border-radius:999px;border:1px solid var(--line,#262A30);font-size:14px;font-weight:700;color:var(--fg,#F4F5F6)}"+
".chip[aria-pressed=true]{background:var(--mint,#58D9AE);color:var(--mint-ink,#062219);border-color:transparent}.chip:focus-visible,.ck input:focus-visible{outline:2px solid var(--mint,#58D9AE);outline-offset:2px}"+
".ck{display:flex;gap:10px;align-items:flex-start;font-size:14px;line-height:1.4;cursor:pointer}.ck input{width:20px;height:20px;margin:1px 0 0;flex:none;accent-color:var(--mint,#58D9AE)}"+
".back{all:unset;cursor:pointer;color:var(--muted,#A3ABA8);font-size:14px;font-weight:700;align-self:flex-start;padding:4px 0}.hid{display:none!important}"+
".ok{color:var(--mint,#58D9AE);font-weight:700}.rp{font-size:13px;color:var(--soft,#C9CFCD);margin-top:2px}";
function card(t,inner){return '<section class="c"><h2>'+esc(t)+'</h2>'+inner+'</section>';}
function row(k,v,b){return '<div class="r"><span>'+esc(k)+'</span><span'+(b?' class="b"':'')+'>'+esc(v)+'</span></div>';}
function contactBtns(c){if(!c)return "";var o="";if(c.messenger)o+='<a class="bt" href="'+esc(c.messenger)+'" target="_blank" rel="noopener">Messenger</a>';
if(c.telegram)o+='<a class="bt" href="'+esc(c.telegram)+'" target="_blank" rel="noopener">Telegram</a>';return o?'<div class="btns">'+o+'</div>':"";}
function mountTema(){var hs=document.querySelectorAll("[data-s365-konto-ark]"),hh=hs[hs.length-1],rr=hh&&(hh.shadowRoot||hh),sl=rr&&rr.querySelector("[data-tema-slot]");if(sl&&!sl.firstChild&&window.S365Tema&&S365Tema.widget)sl.appendChild(S365Tema.widget());}
function render(d){
var UD=card("Udseende",'<p class="mu" style="margin:0 0 10px;font-size:14px">Vælg, hvordan guiden ser ud. Valget gemmes på din konto, så det følger med på alle dine enheder.</p><div data-tema-slot></div>');setTimeout(mountTema,0);
if(d.status!=="kunde")return card("Vi kan ikke finde din konto",'<p class="mu" style="margin:0;font-size:15px">Din Plex-konto er ikke koblet til et abonnement hos os endnu. Skriv til os, så ordner vi det.</p>'+contactBtns(d.contact))+UD;
var s=d.subscription,p=d.payments,o="";
var st={"aktiv":"Aktiv","prøve":"Prøveperiode","pause":"På pause","stoppet":"Stoppet"}[d.customer_status]||d.customer_status;
var sv=s.services.map(function(x){return row(x.name,kr(x.price)+"/md.");}).join("");
o+=card("Dit abonnement",'<div class="pills"><span class="p on">'+esc(st)+'</span></div>'+sv+
'<div class="hr"></div>'+row("I alt",kr(s.monthly)+"/md.",true)+(s.cycle?row("Du betaler",s.cycle):"")+(s.method?row("Betalingsmetode",s.method):"")+
inbox(d.inbox&&d.inbox.aendring,"Dine ønsker")+(d.options?'<div class="btns"><button type="button" class="bt" data-act="form" data-f="aendring">Ønsk en ændring</button></div>':''));
var pi="";
if(p.open)pi+='<div class="note"><b>Venter</b><span>Opkrævningen for '+esc(p.open.period)+' på '+esc(kr(p.open.amount))+' er sendt '+esc(p.open.requested)+' og venter på betaling.</span></div>';
if(p.next){pi+='<div class="big"><b>'+esc(kr(p.next.amount))+'</b><span class="mu" style="font-size:14px">'+esc(p.next.text)+'</span></div>'+
'<div class="mu">'+(p.next.months>1?esc(p.next.months)+' måneder. ':'')+'Du får en besked om betalingen et par dage før.</div>'+
p.next.adjust.map(function(a){return '<div class="note"><b>'+esc(kr(a.amount))+'</b><span>'+esc(a.text)+'</span></div>';}).join("");}
else if(!p.open)pi+='<div class="mu">Der er ingen kommende betaling.</div>';
o+=card("Næste betaling",pi);
if(p.history.length)o+=card("Betalinger",p.history.map(function(h){return '<div class="r"><span><span style="color:var(--fg,#F4F5F6);text-transform:capitalize">'+esc(h.period)+'</span><small style="display:block;font-size:12px">Betalt '+esc(h.paid)+'</small></span><span class="b">'+esc(kr(h.amount))+'</span></div>';}).join(""));
var se=d.seerr,si="",PTC=!!d.points;
if(PTC){var P=d.points,ty=P.typical||{film:55,ep:12};   // 3.0.0: Stream-point
si+='<div class="g2"><div class="tile"><span class="mu">Stream-point</span><b>'+esc(Number(P.balance||0).toLocaleString("da-DK"))+'</b></div><div class="tile"><span class="mu">Typisk pris</span><b style="font-size:15px">Film ca. '+esc(ty.film)+' · afsnit ca. '+esc(Math.round(ty.ep))+'</b></div></div>';
si+='<div class="mu">Pointene udløber aldrig. Købte point kan ikke returneres eller veksles til penge.</div>';
(P.history||[]).slice(0,5).forEach(function(x){var v=x.kind==="enkeltkoeb"?kr(x.amount):x.kind==="fortryd"?"+"+x.points:(x.delta>0?"+":"")+x.delta;si+='<div class="r"><span>'+esc(x.label)+'<small style="display:block;font-size:12px">'+esc(x.text)+'</small></span><span class="b">'+esc(v)+'</span></div>';});
si+='<div class="btns">'+(window.S365Find?'<button type="button" class="bt pri" data-act="buyp">Køb Stream-point</button><button type="button" class="bt" data-act="find">Find og ønsk</button>':'')+'</div>';
o+=card("Dine Stream-point",si);}
if(PTC){}else if(se.package){si+='<div class="mu">Din pakke: <b style="color:inherit">'+esc(se.package.name)+'</b></div><div class="g2"><div class="tile"><span class="mu">Film tilbage</span><b>'+esc(se.package.film_left)+' <i>af '+esc(se.package.film)+'</i></b></div>'+
'<div class="tile"><span class="mu">Sæsoner tilbage</span><b>'+esc(se.package.tv_left)+' <i>af '+esc(se.package.tv)+'</i></b></div></div><div class="mu">Ønskerne gælder pr. 30 dage.</div>';}
else si+='<div class="mu">Du har ingen pakke. Med en pakke kan du ønske film og serier her i guiden.</div>';
if(!PTC&&(se.credits.film||se.credits.tv))si+='<div class="mu">Købte ønsker, der aldrig udløber: '+[se.credits.film?se.credits.film+" film":"",se.credits.tv?se.credits.tv+" sæsoner":""].filter(Boolean).join(" og ")+'</div>';
if(!PTC&&se.pending)si+='<div class="mu">Skifter til '+esc(se.pending.name||"ingen pakke")+' '+esc(se.pending.date)+'.</div>';
if(!PTC)si+='<div class="btns">'+(se.shop&&window.S365News&&window.S365News.shop?'<button type="button" class="bt pri" data-act="shop">Få flere ønsker</button>':'')+(window.S365Find?'<button type="button" class="bt" data-act="find">Find og ønsk</button>':'')+'</div>';
if(!PTC)o+=card("Dine ønsker",si);
if(d.follows&&d.follows.length)o+=card("Titler du følger",d.follows.map(function(f){return '<div class="w"><div>'+esc(f.title)+(f.year?' ('+esc(f.year)+')':'')+'<small>'+esc(f.text)+'</small></div>'+(f.ready||f.plex?'<span class="st ok">'+(f.ready?'Kan ønskes':'I Plex')+'</span>':'')+'</div>';}).join("")+
(window.S365Find?'<div class="btns"><button type="button" class="bt" data-act="find">Åbn Find og ønsk</button></div>':''));
if(d.wishes&&d.wishes.length)o+=card("Mine ønsker",d.wishes.map(function(w){return '<div class="w" data-wish="'+esc(w.id)+'"><div>'+esc(w.title)+'<small>'+esc(w.what)+' · ønsket '+esc(w.date)+'</small></div><span class="st '+esc(w.kind)+'">'+esc(w.status)+'</span>'+(w.can_remove?'<button type="button" class="sm" data-act="rm" aria-label="Fjern ønsket '+esc(w.title)+'">Fjern</button>':'')+'</div>';}).join("")+
(d.wishes.some(function(w){return w.can_remove;})?'<div class="mu">Du kan fjerne et ønske, indtil vi er begyndt at hente det. Så får du '+(PTC?'pointene':'ønsket')+' tilbage.</div>':''));
var L=d.logins,li="";
L.plex.forEach(function(x){li+='<div class="sub">Plex</div>'+(x.username?line("Brugernavn",x.username):"")+(x.email?line("E-mail",x.email):"")+(x.has_password?secret("Kodeord","plex",x.id):"");});
if(L.plex.some(function(x){return x.has_password;}))li+='<div class="mu">Har du selv skiftet kodeord på plex.tv, er det dit nye, der gælder.</div>';
L.iptv.forEach(function(x){li+=(li?'<div class="hr"></div>':'')+'<div class="sub">IPTV'+(x.label?' · '+esc(x.label):'')+'</div>'+(x.username?line("Brugernavn",x.username):"")+(x.has_password?secret("Kode","iptv",x.id):"");});
if(li)o+=card("Login",li);
var r=d.referral;
var rv=d.inbox&&d.inbox.ven&&d.inbox.ven.length;
if(r&&(r.active||r.count||rv))o+=card("Henvis en ven",(r.active?'<p class="mu" style="margin:0;font-size:14px">Din ven får første måned gratis. Du får en måned gratis, når din ven har betalt første gang.</p>':'')+
(r.count?row("Blevet kunde",r.count+(r.count===1?" ven":" venner"))+row("Rabat optjent",kr(r.earned)):"")+inbox(d.inbox&&d.inbox.ven,"Dine henvisninger")+
(r.active&&d.options&&d.options.referral?'<div class="btns"><button type="button" class="bt pri" data-act="form" data-f="ven">Henvis en ven</button></div>':''));
o+=UD;
o+=card("Husets regler",(d.rules_at?'<div class="mu" style="font-size:14px;color:inherit">'+ic("ok",16)+' Forstået '+esc(fmtDate(d.rules_at))+'</div>':'')+'<a href="#konto" data-act="go">Læs reglerne</a>');
var cb=contactBtns(d.contact);o+=card("Brug for hjælp?",'<p class="mu" style="margin:0;font-size:14px">Virker noget ikke, så meld det her. Så kan vi se det hele med det samme.</p>'+inbox(d.inbox&&d.inbox.fejl,"Dine fejlmeldinger")+
(d.options?'<div class="btns"><button type="button" class="bt pri" data-act="form" data-f="fejl">Meld en fejl</button></div>':'')+(cb||'')+'<a href="#fejl" data-act="go">Når noget driller</a>');
return o;}
function inbox(list,t){if(!list||!list.length)return "";return '<div class="sub">'+esc(t)+'</div>'+list.map(function(x){return '<div class="w"><div>'+esc(x.title)+'<small>Sendt '+esc(fmtDate(x.date))+'</small>'+(x.reply?'<div class="rp">Svar: '+esc(x.reply)+'</div>':'')+'</div><span class="st'+(x.done?' ok':'')+'">'+esc(x.status)+'</span></div>';}).join("");}
function chips(name,opts,cur){return '<div class="chips" role="group" data-ch="'+name+'">'+opts.map(function(o){return '<button type="button" class="chip" data-v="'+esc(o[0])+'" aria-pressed="'+(o[0]===cur?'true':'false')+'">'+esc(o[1])+'</button>';}).join("")+'</div>';}
var VEN_IN={fb:["Link til din vens Facebook eller Messenger","fx facebook.com/fornavn.efternavn","url","Åbn din vens profil på Facebook, og kopiér adressen."],
sms:["Din vens telefonnummer","fx 12 34 56 78","tel","Vi sender en SMS – vi ringer ikke."],tg:["Din vens brugernavn på Telegram","fx @brugernavn","text","Står under Indstillinger i Telegram."]};
function form(f,d){var op=d.options||{},h='<button type="button" class="back" data-act="back">← Tilbage</button>';
if(f==="ven")return h+card("Henvis en ven",'<p class="mu" style="margin:0;font-size:14px">Din ven får første måned gratis, og du får en måned gratis, når din ven har betalt første gang. Vi skriver til din ven og hjælper med resten.</p>'+
'<div class="f"><label for="fv_name">Din vens navn</label><input type="text" id="fv_name" maxlength="60" autocomplete="off"></div>'+
'<div class="f"><span class="lb">Hvor kan vi skrive til din ven?</span>'+chips("method",op.methods||[],"fb")+'</div>'+
'<div class="f"><label for="fv_val" id="fv_lbl"></label><input type="text" id="fv_val" maxlength="200" autocomplete="off" spellcheck="false"><span class="mu" id="fv_help"></span></div>'+
'<div class="f"><label for="fv_note">Besked til os (valgfri)</label><textarea id="fv_note" maxlength="300" placeholder="fx Han vil gerne have IPTV"></textarea></div>'+
'<label class="ck"><input type="checkbox" id="fv_ok"><span>Min ven ved, at I skriver</span></label><div class="err" id="ferr" role="alert"></div>'+
'<div class="btns"><button type="button" class="bt pri" data-act="send" data-f="ven">Send</button></div>');
if(f==="fejl")return h+card("Meld en fejl",'<div class="f"><span class="lb">Hvad driller?</span>'+chips("what",op.fejl_what||[],"")+'</div>'+
'<div class="f hid" id="ff_tw"><label for="ff_title">Titel på filmen eller serien</label><input type="text" id="ff_title" maxlength="100" autocomplete="off"></div>'+
'<div class="f"><span class="lb">Hvad ser du på?</span>'+chips("device",op.fejl_device||[],"")+'</div>'+
'<div class="f"><label for="ff_text">Hvad sker der?</label><textarea id="ff_text" maxlength="500" placeholder="fx Billedet hakker efter et par minutter"></textarea></div><div class="err" id="ferr" role="alert"></div>'+
'<div class="btns"><button type="button" class="bt pri" data-act="send" data-f="fejl">Send</button></div><div class="mu">Vi kigger på det og svarer her og på Messenger eller Telegram.</div>');
if(f==="aendring")return h+card("Ønsk en ændring",'<div class="f"><span class="lb">Hvad ønsker du?</span>'+chips("choice",op.aendring||[],"")+'</div>'+
'<div class="f hid" id="fa_fw"><label for="fa_freq">Hvor tit vil du betale?</label><select id="fa_freq"><option value="">– vælg –</option>'+(op.freq||[]).map(function(o){return '<option value="'+esc(o[0])+'">'+esc(o[1])+'</option>';}).join("")+'</select></div>'+
'<div class="f"><label for="fa_text">Besked til os <span id="fa_opt">(valgfri)</span></label><textarea id="fa_text" maxlength="300" placeholder="fx Fra 1. januar"></textarea></div><div class="err" id="ferr" role="alert"></div>'+
'<div class="btns"><button type="button" class="bt pri" data-act="send" data-f="aendring">Send</button></div><div class="mu">Der ændres ikke noget, før vi har set på det. Du kan se svaret her.</div>');
return "";}
var MD=["januar","februar","marts","april","maj","juni","juli","august","september","oktober","november","december"];
function fmtDate(t){var m=/^(\d{4})-(\d{2})-(\d{2})/.exec(t||"");return m?(+m[3])+". "+MD[+m[2]-1]+" "+m[1]:"";}
function line(k,v){return '<div class="lg"><span>'+esc(k)+'</span><code>'+esc(v)+'</code><button type="button" class="sm ic" data-copy="'+esc(v)+'" aria-label="Kopiér '+esc(k)+'">'+ic("copy",16)+'</button></div>';}
function secret(k,kind,id){return '<div class="lg" data-sec="'+kind+':'+id+'"><span>'+esc(k)+'</span><code>••••••••</code><button type="button" class="sm" data-act="show">Vis</button><button type="button" class="sm ic" data-act="copysec" aria-label="Kopiér '+esc(k)+'">'+ic("copy",16)+'</button></div>';}
var cur=null;
window.S365Konto={open:function(from,opt){open(from||null,opt);}};
function open(from,opt){
if(cur)return;opt=opt||{};var host=document.createElement("div");host.setAttribute("data-s365-konto-ark","");document.body.appendChild(host);
var root=host.attachShadow?host.attachShadow({mode:"open"}):host;
root.innerHTML='<style>'+CSS+'</style><div class="ov"><div class="sh" role="dialog" aria-modal="true" aria-labelledby="kt"><div class="hd"><div><div class="ey">MIN KONTO</div><h1 id="kt">Din konto</h1></div><button type="button" class="out" data-act="logout">'+ic("out",16)+'<span>Log ud</span></button><button type="button" class="x" data-act="close" aria-label="Luk">'+ic("x",20)+'</button></div><div class="ps" data-profil-slot></div><div class="bd"><div class="ld">Henter dine oplysninger …</div></div></div></div>';
try{var psl=root.querySelector("[data-profil-slot]"),pw=window.S365Profil&&S365Profil.widget&&S365Profil.widget();if(psl&&pw)psl.appendChild(pw);}catch(e){}   // 3.25.1: "Du ser som …" og Skift profil (kun konti med Buddy)
var ov=root.querySelector(".ov"),bd=root.querySelector(".bd"),doc=document.documentElement,prev=doc.style.overflow,codes={},D=null,sending=false;
function show(html,top){bd.innerHTML=html;bd.scrollTop=0;var t=top&&root.getElementById(top);if(t)t.focus();}
function venInput(){var m=val("method")||"fb",c=VEN_IN[m],i=root.getElementById("fv_val");root.getElementById("fv_lbl").textContent=c[0];i.placeholder=c[1];i.type=c[2]==="tel"?"tel":"text";i.setAttribute("inputmode",c[2]);root.getElementById("fv_help").textContent=c[3];}
function val(n){var b=root.querySelector('[data-ch="'+n+'"] [aria-pressed=true]');return b?b.getAttribute("data-v"):"";}
function inp(id){var e=root.getElementById(id);return e?e.value.trim():"";}
function openForm(f){show(form(f,D),f==="ven"?"fv_name":null);if(f==="ven")venInput();}
function send(f,btn){if(sending)return;var b={};
if(f==="ven")b={name:inp("fv_name"),method:val("method"),value:inp("fv_val"),note:inp("fv_note"),consent:root.getElementById("fv_ok").checked};
if(f==="fejl")b={what:val("what"),device:val("device"),title:inp("ff_title"),text:inp("ff_text")};
if(f==="aendring")b={choice:val("choice"),freq:inp("fa_freq"),text:inp("fa_text")};
var er=root.getElementById("ferr");er.textContent="";sending=true;btn.textContent="Sender …";
fetch("/api/konto/send/"+f,{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)})
.then(function(r){return r.json().then(function(j){if(!r.ok)throw new Error(j.detail||"Det kan ikke lade sig gøre lige nu.");return j;});})
.then(function(j){sending=false;D.inbox=j.items;show('<div class="note" tabindex="-1" id="fok"><b>Tak!</b><span>'+({ven:"Vi skriver til din ven og giver besked her, når din ven er blevet kunde.",fejl:"Vi har fået din fejlmelding og kigger på det.",aendring:"Vi har fået dit ønske. Du kan se svaret her."}[f])+'</span></div>'+render(D),"fok");})
.catch(function(e){sending=false;btn.textContent="Send";er.textContent=e.message;});}
doc.style.overflow="hidden";cur={close:close};
function close(){doc.style.overflow=prev;document.removeEventListener("keydown",key,true);ov.classList.remove("in");setTimeout(function(){host.remove();},180);cur=null;if(from&&from.focus)try{from.focus();}catch(e){}}
function key(e){if(e.key==="Escape"){e.preventDefault();close();}}
document.addEventListener("keydown",key,true);
requestAnimationFrame(function(){ov.classList.add("in");root.querySelector(".x").focus();});
function copy(t,btn){if(navigator.clipboard)navigator.clipboard.writeText(t).then(function(){var o=btn.innerHTML;btn.innerHTML=ic("ok",16);setTimeout(function(){btn.innerHTML=o;},1200);}).catch(function(){});}
function getCode(el){var k=el.getAttribute("data-sec").split(":");if(codes[k.join(":")])return Promise.resolve(codes[k.join(":")]);
return fetch("/api/konto/kode",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({kind:k[0],id:+k[1]})})
.then(function(r){return r.json().then(function(j){if(!r.ok)throw new Error(j.detail||"Det kan ikke lade sig gøre lige nu.");codes[k.join(":")]=j.password;return j.password;});});}
ov.addEventListener("click",function(e){
if(e.target===ov){close();return;}
var b=e.target.closest("[data-act],[data-copy],.chip");if(!b)return;var a=b.getAttribute("data-act");
if(b.hasAttribute("data-copy")){copy(b.getAttribute("data-copy"),b);return;}
if(a==="close"){close();return;}
if(a==="go"){close();return;}
if(a==="shop"){close();setTimeout(function(){window.S365News.shop({});},200);return;}
if(a==="form"){openForm(b.getAttribute("data-f"));return;}
if(a==="find"){close();if(window.S365Find)window.S365Find.open();return;}
if(a==="buyp"){close();if(window.S365Find&&window.S365Find.buy)window.S365Find.buy();return;}
if(a==="logout"){close();if(window.S365Logout)S365Logout();else location.href="/logout";return;}
if(a==="back"){show(render(D));return;}
if(a==="send"){send(b.getAttribute("data-f"),b);return;}
if(a==="rm"){var wr=b.closest("[data-wish]"),wid=+wr.getAttribute("data-wish"),wt=wr.querySelector("div").firstChild.textContent;
var cf=document.createElement("div");cf.className="note";cf.setAttribute("data-cf",wid);cf.innerHTML='<span style="flex:1">Fjern <b>'+esc(wt)+'</b>? Du får ønsket tilbage.</span><button type="button" class="sm" data-act="rmyes">Ja, fjern</button><button type="button" class="sm ic" data-act="rmno">Nej</button>';
var old=root.querySelector("[data-cf]");if(old)old.remove();wr.parentNode.insertBefore(cf,wr.nextSibling);cf.querySelector("[data-act=rmyes]").focus();return;}
if(a==="rmno"){b.closest("[data-cf]").remove();return;}
if(a==="rmyes"){if(sending)return;var cfe=b.closest("[data-cf]"),id=+cfe.getAttribute("data-cf");sending=true;b.textContent="Fjerner …";
fetch("/api/konto/fjern",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({id:id})})
.then(function(r){return r.json().then(function(j){if(!r.ok)throw new Error(j.detail||"Det kan ikke lade sig gøre lige nu.");return j;});})
.then(function(j){sending=false;if(j.wishes)D.wishes=j.wishes;if(j.seerr)D.seerr=j.seerr;var sc=bd.scrollTop;bd.innerHTML='<div class="note" tabindex="-1" id="fok"><b>Fjernet</b><span>Ønsket er fjernet, og du har fået det tilbage.</span></div>'+render(D);bd.scrollTop=0;root.getElementById("fok").focus();})
.catch(function(e){sending=false;cfe.innerHTML='<span class="err" style="flex:1">'+esc(e.message)+'</span><button type="button" class="sm ic" data-act="rmno">OK</button>';});return;}
if(b.classList.contains("chip")){var g=b.parentNode;g.querySelectorAll(".chip").forEach(function(x){x.setAttribute("aria-pressed",x===b?"true":"false");});
var n=g.getAttribute("data-ch"),v=b.getAttribute("data-v");if(n==="method"){venInput();root.getElementById("fv_val").focus();}
if(n==="what")root.getElementById("ff_tw").classList.toggle("hid",v!=="titel");
if(n==="choice"){root.getElementById("fa_fw").classList.toggle("hid",v!=="freq");root.getElementById("fa_opt").textContent=v==="andet"?"":"(valgfri)";}return;}
var el=b.closest("[data-sec]");if(!el)return;
if(a==="show"){var c=el.querySelector("code");if(b.textContent==="Skjul"){c.textContent="••••••••";b.textContent="Vis";return;}
b.textContent="…";getCode(el).then(function(p){c.textContent=p;b.textContent="Skjul";}).catch(function(err){b.textContent="Vis";c.innerHTML='<span class="err">'+esc(err.message)+'</span>';});}
if(a==="copysec")getCode(el).then(function(p){copy(p,b);}).catch(function(){});
});
fetch("/api/konto",{credentials:"same-origin"}).then(function(r){return r.json().then(function(j){if(!r.ok)throw new Error(j.detail||"Det kan ikke lade sig gøre lige nu.");return j;});})
.then(function(d){D=d;if(d.first_name)root.getElementById("kt").textContent="Hej "+d.first_name;bd.innerHTML=render(d);
if(opt.form==="ven"&&d.options&&d.options.referral&&d.referral&&d.referral.active){openForm("ven");}
if(opt.form==="fejl"&&d.options){openForm("fejl");var tb=root.querySelector('[data-ch="what"] [data-v="titel"]');if(tb)tb.click();var ti=root.getElementById("ff_title");if(ti&&opt.title)ti.value=String(opt.title).slice(0,100);var tx=root.getElementById("ff_text");if(tx){if(opt.text&&!tx.value)tx.value=String(opt.text).slice(0,300);tx.focus();}}})
.catch(function(e){bd.innerHTML='<div class="ld">'+esc(e.message)+'</div>';});
}
var bar=document.querySelector(".gbar"),nav=document.querySelector(".gnav .brand");
if(bar){var h=button("margin-left:auto;flex:none");bar.appendChild(h);}
if(nav){var n=button("display:block;margin:14px 18px 4px",true);nav.parentNode.insertBefore(n,nav.nextSibling);}
if(!bar&&!nav){var f=button("position:fixed;top:12px;right:12px;z-index:50");document.body.appendChild(f);}
window.S365Konto={open:open};
})();"""


# ---------------------------------------------------------------- Find og ønsk (Fangarr 2.8.0)
FIND_ON = (os.environ.get("FIND") or "on").strip().lower() not in ("off", "0", "nej", "no")
FIND_SIZE = {"search": 300, "title": 200, "check": 200, "wish": 520, "mine": 50, "extra": 200, "season": 200, "forslag": 100, "ligner": 200, "person": 100, "follow": 300, "kalender": 50, "klokke": 50, "point": 50, "pointkoeb": 160, "hylder": 50,
             "buddy": 200, "buddyh": 300,      # 3.24.0: Buddy på titelkortet (Mere som denne) og målingen af tryk
             "profil": 420, "godk": 200,  # 3.60.0: rettigheder, admin-kode og ønsker til godkendelse
                                # 3.25.0: Buddy – profiler ("Hvem ser?")
             "selvset": 300,
             "gennemgang": 6000,               # 3.41.0: Buddy – gennemgangen "Hvad har du selv set?" (et hold svar og det, der er sprunget over)
             "spoerg": 900,                    # 3.49.0: Buddy i søgefeltet – ét spørgsmål (højst 500 tegn) og samtalens nummer
             "bud": 300,                       # 3.39.0: Buddy – dine tre bud på forsiden og "Har set den"
             "wl": 300,                        # 3.57.0: profilens egen del af Plex watchlist
             "nylig": 50}                      # 3.35.0: linjen under søgefeltet – det nyeste på Stream365                   # 3.26.0: Buddy – "Hvad syntes du?" (3.28.0: også de to spørgsmål)


@app.post("/api/find/{what}")
async def api_find(what: str, req: Request):
    """Søg, titelkort, Prowlarr-tjek, ønske og egne ønsker – sendes videre til Fangarr med NYT_TOKEN.
    Fejl med 402 (ønsker brugt op) sendes videre med detaljer, så guiden kan tilbyde køb i samme tryk."""
    if what not in FIND_SIZE:
        return JSONResponse({"detail": "Siden findes ikke."}, status_code=404)
    s = konto_allowed(req)
    if not s or not FIND_ON:
        return JSONResponse({"detail": "Log ind først."}, status_code=401)
    origin = (req.headers.get("origin") or "").rstrip("/")
    if origin and origin != PUBLIC_URL:
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    t = kob_token()
    if not t:
        return JSONResponse({"detail": "Find og ønsk er ikke sat op."}, status_code=404)
    try:
        raw = await req.body()
        b = json.loads(raw or b"{}") if len(raw) <= FIND_SIZE[what] else None
    except Exception:
        b = None
    if not isinstance(b, dict):
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    body = {k: b[k] for k in ("q", "page", "type", "id", "seasons", "buy", "n", "genre", "on", "title", "pay", "pk", "hide", "liste", "hvad", "pid", "navn", "svar", "fravalg", "form", "rolle", "sete", "ikke", "spring", "at", "tekst", "chat", "hele") + ("adm", "kode", "ny", "oensk", "koeb", "loft", "farve") if k in b}   # 3.60.0: admin-kode og rettigheder
    body.update(uid=s[0], name=s[1])
    try:
        async with httpx.AsyncClient(timeout=60 if what == "check" else 25) as cl:
            r = await cl.post(KONTO_URL + "/find/" + what, json=body, headers={"X-Nyt-Token": t})
    except Exception as e:
        log.warning("Find og ønsk: Fangarr svarer ikke (%s)", e.__class__.__name__)
        return JSONResponse({"detail": "Det kan ikke lade sig gøre lige nu. Prøv igen om lidt."}, status_code=503)
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400:
        d = data.get("detail") if isinstance(data, dict) else None
        if r.status_code == 402 and isinstance(d, dict):
            return JSONResponse({"detail": d}, status_code=402)
        return JSONResponse({"detail": d if isinstance(d, str) else "Det kan ikke lade sig gøre lige nu."},
                            status_code=r.status_code if r.status_code in (400, 404, 409, 429, 503) else 502)
    if what == "wish":
        log.info("Find og ønsk: Plex-kontoen %s ønskede en titel", s[1] or s[0])
    if what == "pointkoeb":
        log.info("Stream-point: Plex-kontoen %s købte point", s[1] or s[0])
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


_IKON, _IKON_MAX = {}, 60


@app.get("/api/ikon/{sid}")
async def api_ikon(sid: int, req: Request, v: str = ""):
    """3.40.0: hyldernes ikoner som almindelige billeder (før lå de inde i svaret med hylderne – ca. 1 MB ved hver visning af forsiden).
    Hentes hos Fangarr første gang og huskes her; adressen har billedets fingeraftryk (v), så kundens browser kan gemme det længe."""
    if not konto_allowed(req) or not FIND_ON:
        return JSONResponse({"detail": "Log ind først."}, status_code=401)
    t = kob_token()
    if not t or not re.fullmatch(r"[0-9a-f]{0,16}", v or ""):
        return JSONResponse({"detail": "Siden findes ikke."}, status_code=404)
    hit = _IKON.get((sid, v))
    if not hit:
        try:
            async with httpx.AsyncClient(timeout=15) as cl:
                r = await cl.get(KONTO_URL + "/find/ikon/%d" % sid, headers={"X-Nyt-Token": t})
        except Exception as e:
            log.warning("Ikon: Fangarr svarer ikke (%s)", e.__class__.__name__)
            return JSONResponse({"detail": "Prøv igen om lidt."}, status_code=503)
        typ = (r.headers.get("content-type") or "").split(";")[0]
        if r.status_code != 200 or typ not in ("image/png", "image/jpeg", "image/webp") or len(r.content) > 2_000_000:
            return JSONResponse({"detail": "Siden findes ikke."}, status_code=404)
        if len(_IKON) >= _IKON_MAX:
            _IKON.clear()
        hit = _IKON[(sid, v)] = (typ, r.content)
    from fastapi.responses import Response
    return Response(content=hit[1], media_type=hit[0], headers={"Cache-Control": "private, max-age=31536000, immutable" if v else "private, max-age=300",
                                                                "X-Content-Type-Options": "nosniff"})


@app.get("/api/find.js")
def api_find_js(req: Request):
    if not konto_allowed(req) or not kob_token() or not FIND_ON:
        return HTMLResponse("", status_code=401, media_type="application/javascript")
    return HTMLResponse(FIND_JS, media_type="application/javascript", headers={"Cache-Control": "private, max-age=300"})


@app.get("/api/buddy.js")
def api_buddy_js(req: Request):
    """Buddy – profiler. Scriptet spørger selv Fangarr, om kontoen har Buddy; har den ikke det, gør det ingenting."""
    if not konto_allowed(req) or not kob_token() or not FIND_ON:
        return HTMLResponse("", status_code=401, media_type="application/javascript")
    return HTMLResponse(BUDDY_JS, media_type="application/javascript", headers={"Cache-Control": "private, max-age=300"})


@app.get("/api/konto.js")
def api_konto_js(req: Request):
    if not konto_allowed(req) or not kob_token():
        return HTMLResponse("", status_code=401, media_type="application/javascript")
    return HTMLResponse(KONTO_JS, media_type="application/javascript", headers={"Cache-Control": "private, max-age=300"})


@app.get("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie(COOKIE)
    resp.delete_cookie(WL_COOKIE)
    return resp


# ---------------------------------------------------------------- watchlist (Fangarr 2.9.7)
# Kundens Plex-nøgle ligger KRYPTERET i kundens egen cookie (HttpOnly, Secure) – aldrig i en database eller log.
# Den låses op til det ene kald til plex.tv, når kunden trykker "Tilføj til min watchlist". Logger kunden ud, er den væk.
WL_COOKIE = "s365_wl"


def _fernet():
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(SECRET + b"|watchlist").digest()))


def set_wl_cookie(resp, uid, token):
    if not token or not uid:
        return
    try:
        val = _fernet().encrypt(f"{uid}|{token}".encode()).decode()
    except Exception as e:
        log.warning("Watchlist: kunne ikke kryptere (%s)", e.__class__.__name__)
        return
    resp.set_cookie(WL_COOKIE, val, max_age=SESSION_DAYS * 86400, httponly=True, secure=SECURE, samesite="lax")


def wl_token(req: Request, uid):
    raw = req.cookies.get(WL_COOKIE)
    if not raw:
        return ""
    try:
        cuid, _, tok = _fernet().decrypt(raw.encode()).decode().partition("|")
    except Exception:
        return ""
    return tok if cuid == str(uid) else ""


def _plex_guids(obj, out):
    """Saml alle plex://-guids i et svar fra Plex Discover (strukturen varierer)."""
    if isinstance(obj, dict):
        g = obj.get("guid")
        if isinstance(g, str) and g.startswith("plex://"):
            out.append((g, obj.get("type"), str(obj.get("year") or "")))
        for v in obj.values():
            _plex_guids(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _plex_guids(v, out)
    return out


def _guid_from_fangarr(kind, tmdb):
    """Titlens plex://-id fra vores eget Plex (via Fangarr). Virker også for danske titler, som Plex' søgning ikke kender."""
    t = kob_token()
    if not t:
        return ""
    try:
        r = httpx.post(KONTO_URL + "/find/plexguid", json={"type": kind, "id": int(tmdb)}, headers={"X-Nyt-Token": t}, timeout=15)
        g = str((r.json() if r.status_code == 200 else {}).get("guid") or "")
        return g if g.startswith("plex://") else ""
    except Exception:
        return ""


def _wl_put(h, hexid, fjern=False):
    """Plex har flyttet watchlisten fra metadata.provider til discover.provider (det gamle sted svarer 404).
    Prøv det nye sted først og det gamle bagefter. Et nej her betyder ikke, at titlen er ukendt (derfor 502, ikke 404)."""
    last = 0
    for host in ("https://discover.provider.plex.tv", "https://metadata.provider.plex.tv"):
        a = httpx.put(host + ("/actions/removeFromWatchlist" if fjern else "/actions/addToWatchlist"), headers=h, timeout=15, params={"ratingKey": hexid})
        if a.status_code in (200, 204):
            return 200
        if a.status_code == 401:
            return 401
        last = a.status_code
        log.warning("Watchlist: %s svarede %s", host.split("//")[1].split(".")[0], a.status_code)
    return 502 if last in (0, 404) else last


def plex_watchlist(token, kind, tmdb, title, year, fjern=False):
    """Find titlens plex://-id (først i vores eget Plex, ellers Plex' søgning bekræftet på TMDB-id) og læg den i
    kundens watchlist."""
    h = plex_headers(token)
    g = _guid_from_fangarr(kind, tmdb)
    if g:
        return _wl_put(h, g.rsplit("/", 1)[-1], fjern)
    want = "show" if kind == "tv" else "movie"
    r = httpx.get("https://discover.provider.plex.tv/library/search", headers=h, timeout=15,
                  params={"query": title, "limit": 15, "searchTypes": "tv" if kind == "tv" else "movies",
                          "searchProviders": "discover", "includeMetadata": 1})
    if r.status_code == 401:
        return 401
    cands = [c for c in _plex_guids(r.json() if r.content else {}, []) if (c[1] or want) == want]
    cands.sort(key=lambda c: 0 if (year and c[2] == str(year)) else 1)
    for guid, _, _ in cands[:6]:
        hexid = guid.rsplit("/", 1)[-1]
        m = httpx.get(f"https://discover.provider.plex.tv/library/metadata/{hexid}", headers=h, timeout=15,
                      params={"includeGuids": 1})
        md = ((m.json() if m.content else {}).get("MediaContainer") or {}).get("Metadata") or [{}]
        if any(x.get("id") == f"tmdb://{tmdb}" for x in md[0].get("Guid") or []):
            return _wl_put(h, hexid, fjern)
    return 404


@app.post("/api/watchlist")
async def api_watchlist(req: Request):
    s = konto_allowed(req)
    if not s:
        return JSONResponse({"detail": "Log ind først."}, status_code=401)
    origin = (req.headers.get("origin") or "").rstrip("/")
    if origin and origin != PUBLIC_URL:
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    try:
        b = json.loads(await req.body() or b"{}")
        kind, tmdb = b["type"], int(b["id"])
        title, year = str(b.get("title") or "")[:120], str(b.get("year") or "")[:4]
        if kind not in ("movie", "tv") or not title:
            raise ValueError
    except Exception:
        return JSONResponse({"detail": "Ugyldig forespørgsel."}, status_code=400)
    if b.get("fjern"):
        # review 11. dec.: én Plex-watchlist pr. konto – står titlen også på en anden profils liste, fjernes den kun fra denne profils liste
        andre = await _wl_fangarr(s, {"hvad": "andre", "pid": b.get("pid"), "type": kind, "id": tmdb}, felt="andre")
        if andre:
            items = await _wl_fangarr(s, {"hvad": "fjern", "pid": b.get("pid"), "type": kind, "id": tmdb})
            return JSONResponse({"ok": True, "items": items, "kun_listen": True}, headers={"Cache-Control": "no-store"})
    tok = wl_token(req, s[0])
    if not tok:
        return JSONResponse({"detail": {"need": "plex"}}, status_code=401)
    try:
        code = plex_watchlist(tok, kind, tmdb, title, year, bool(b.get("fjern")))     # 3.56.0: tryk igen = fjern fra watchlisten
    except Exception as e:
        log.warning("Watchlist: plex.tv svarer ikke (%s)", e.__class__.__name__)
        return JSONResponse({"detail": "Plex svarer ikke lige nu. Prøv igen om lidt."}, status_code=503)
    finally:
        tok = ""
    if code == 401:
        resp = JSONResponse({"detail": {"need": "plex"}}, status_code=401)
        resp.delete_cookie(WL_COOKIE)
        return resp
    if code == 404:
        return JSONResponse({"detail": "Plex kender ikke titlen endnu, så den kan ikke lægges i din watchlist."}, status_code=404)
    if code != 200:
        return JSONResponse({"detail": "Plex tog ikke imod det lige nu. Prøv igen om lidt."}, status_code=502)
    log.info("Watchlist: Plex-kontoen %s %s en titel", s[1] or s[0], "fjernede" if b.get("fjern") else "tilføjede")
    items = await _wl_fangarr(s, {"hvad": "fjern" if b.get("fjern") else "tilfoej", "pid": b.get("pid"), "type": kind, "id": tmdb, "title": title, "year": year})
    return JSONResponse({"ok": True, "items": items}, headers={"Cache-Control": "no-store"})


async def _wl_fangarr(s, body, felt="items"):
    """3.57.0: profilens egen del af Plex watchlist ligger i Fangarr. Fejler det, er Plex-delen stadig gjort – listen retter sig næste gang."""
    t = kob_token()
    if not t:
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as cl:
            r = await cl.post(KONTO_URL + "/find/wl", json={**body, "uid": s[0], "name": s[1]}, headers={"X-Nyt-Token": t})
        return (r.json() or {}).get(felt) if r.status_code == 200 else None
    except Exception:
        return None


_WL_TMDB = {}


def _wl_tmdb(h, key):
    """TMDB-id, år og plakat for én titel i Plex' katalog (husket, så hele listen ikke slås op hver gang)."""
    key = str(key or "")
    if not key:
        return {}
    if key in _WL_TMDB:
        return _WL_TMDB[key]
    try:
        m = httpx.get(f"https://discover.provider.plex.tv/library/metadata/{key}", headers=h, timeout=10, params={"includeGuids": 1})
        md = ((m.json() if m.content else {}).get("MediaContainer") or {}).get("Metadata") or [{}]
    except Exception:
        return {}
    d = md[0]
    tm = next((g.get("id", "")[7:] for g in d.get("Guid") or [] if str(g.get("id", "")).startswith("tmdb://")), "")
    if not tm:
        log.info("Watchlist (hele listen): Plex' titelopslag svarede %s – Guid: %s", m.status_code, str(d.get("Guid"))[:160])
    ud = {"tmdb": tm, "year": str(d.get("year") or ""), "thumb": d.get("thumb") if str(d.get("thumb") or "").startswith("https://") else ""}
    if tm:
        if len(_WL_TMDB) > 5000:
            _WL_TMDB.clear()
        _WL_TMDB[key] = ud
    return ud


def _wl_soeg(uid, title, kind, year):
    """3.57.5: sidste udvej – find titlen i Fangarrs søgning (TMDB via Seerr) på navn, type og år."""
    t = kob_token()
    if not t or not title:
        return {}
    try:
        r = httpx.post(KONTO_URL + "/find/search", json={"q": title, "uid": uid}, headers={"X-Nyt-Token": t}, timeout=15)
        res = (r.json() or {}).get("results") or [] if r.status_code == 200 else []
    except Exception:
        return {}
    res = [x for x in res if x.get("type") == kind]
    best = next((x for x in res if year and x.get("year") == year), None) or (res[0] if res else None)
    return {"tmdb": str(best["id"]), "year": best.get("year") or "", "thumb": best.get("poster") or ""} if best and best.get("id") else {}


def plex_watchlist_alle(token, uid=0):
    """Hele Plex-kontoens watchlist med TMDB-id – kun til kontoens admin."""
    # 3.57.4: Plex svarede 400 på forespørgslen i 3.57.3. Nu som Overseerr gør det: kun title/type + Guid, sortering efter dato,
    # og sidestørrelsen i hovederne (X-Plex-Container-Start/-Size) – ikke som parametre. Hentes i sider à 50.
    md, status = [], 0
    for start in range(0, 500, 50):
        h = {**plex_headers(token), "Accept": "application/json", "X-Plex-Container-Start": str(start), "X-Plex-Container-Size": "50"}
        r = httpx.get("https://discover.provider.plex.tv/library/sections/watchlist/all", headers=h, timeout=20,
                      params={"includeElements": "Guid", "sort": "watchlistedAt:desc"})          # 3.57.6: alle felter (ratingKey, år, plakat)
        if r.status_code == 400:
            r = httpx.get("https://discover.provider.plex.tv/library/sections/watchlist/all", headers=h, timeout=20,
                          params={"includeFields": "title,type", "includeElements": "Guid", "sort": "watchlistedAt:desc"})
        status = r.status_code
        if r.status_code == 401:
            return None
        if r.status_code != 200:
            log.warning("Watchlist (hele listen): Plex svarede %s: %s", r.status_code, (r.text or "")[:200])
            break
        try:
            mc = (r.json() if r.content else {}).get("MediaContainer") or {}
        except ValueError:
            break
        side = mc.get("Metadata") or []
        md += side
        if len(side) < 50 or len(md) >= int(mc.get("totalSize") or 0):
            break
    log.info("Watchlist (hele listen): Plex svarede %s med %d titler", status, len(md))
    out, hh = [], {**plex_headers(token), "Accept": "application/json"}
    if md:
        log.info("Watchlist (hele listen): første titel har felterne %s", ",".join(sorted(md[0].keys()))[:300])
    for m in md:
        key = m.get("ratingKey") or str(m.get("guid") or "").rsplit("/", 1)[-1]
        ex = _wl_tmdb(hh, key)     # år og plakat kommer ikke med i listen
        tm = next((g.get("id", "")[7:] for g in m.get("Guid") or [] if str(g.get("id", "")).startswith("tmdb://")), "") or ex.get("tmdb", "")
        if not tm.isdigit():
            ex = _wl_soeg(uid, m.get("title") or "", "tv" if m.get("type") == "show" else "movie", str(m.get("year") or ex.get("year") or ""))
            tm = ex.get("tmdb", "")
            log.info("Watchlist (hele listen): '%s' (nøgle %s) fandtes ikke hos Plex med TMDB-id – søgning gav %s", (m.get("title") or "")[:60], key or "ingen", tm or "intet")
        if not tm.isdigit():
            continue
        th = m.get("thumb") if str(m.get("thumb") or "").startswith("https://") else ""
        out.append({"type": "tv" if m.get("type") == "show" else "movie", "id": int(tm), "title": m.get("title") or "",
                    "year": str(m.get("year") or ex.get("year") or ""), "poster": ex.get("thumb") or th})
    log.info("Watchlist (hele listen): %d af %d titler fundet med TMDB-id", len(out), len(md))
    return out


@app.post("/api/watchlist/alle")
async def api_watchlist_alle(req: Request):
    """3.57.0: hele kontoens Plex watchlist – kun for kontoens admin (Fangarr afgør det ud fra profilen)."""
    s = konto_allowed(req)
    if not s:
        return JSONResponse({"detail": "Log ind først."}, status_code=401)
    try:
        b = json.loads(await req.body() or b"{}")
    except Exception:
        b = {}
    t = kob_token()
    try:
        async with httpx.AsyncClient(timeout=15) as cl:
            r = await cl.post(KONTO_URL + "/find/wl", json={"hvad": "master", "pid": b.get("pid"), "uid": s[0], "name": s[1]}, headers={"X-Nyt-Token": t or ""})
        master = r.status_code == 200 and (r.json() or {}).get("master")
    except Exception:
        master = False
    if not master:
        return JSONResponse({"detail": "Kun kontoens admin kan se hele watchlisten."}, status_code=403)
    tok = wl_token(req, s[0])
    if not tok:
        return JSONResponse({"detail": {"need": "plex"}}, status_code=401)
    try:
        items = await asyncio.to_thread(plex_watchlist_alle, tok, s[0])
    except Exception:
        return JSONResponse({"detail": "Plex svarer ikke lige nu."}, status_code=503)
    finally:
        tok = ""
    if items is None:
        return JSONResponse({"detail": {"need": "plex"}}, status_code=401)
    return JSONResponse({"items": items}, headers={"Cache-Control": "no-store"})


@app.get("/wl-login")
def wl_login(req: Request):
    """Lille vindue: godkend hos Plex én gang, så watchlist-knappen virker (kunder, der loggede ind før 2.9.7)."""
    if not logged_in(req):
        return RedirectResponse("/login", status_code=303)
    return HTMLResponse("""<!doctype html><html lang="da"><meta charset="utf-8"><title>Godkend hos Plex</title>
<body style="background:#0B0C0E;color:#F4F5F6;font-family:system-ui;display:grid;place-items:center;height:100vh;margin:0">
<form method="post" action="/auth/start?next=/wl-ok"><p>Sender dig til Plex …</p><button>Fortsæt</button></form>
<script>document.forms[0].submit();</script></body></html>""")


@app.get("/wl-ok")
def wl_ok():
    return HTMLResponse("""<!doctype html><html lang="da"><meta charset="utf-8"><title>Godkendt</title>
<body style="background:#0B0C0E;color:#F4F5F6;font-family:system-ui;display:grid;place-items:center;height:100vh;margin:0">
<p>Godkendt – du kan lukke vinduet.</p>
<script>try{window.opener&&window.opener.postMessage("s365-wl-ok",location.origin);}catch(e){}setTimeout(function(){window.close();},400);</script></body></html>""")


# ---------------------------------------------------------------- bogmærke- og app-ikon (Fangarr 2.12.0)
# Ligger i billedet (ikoner/), så de kan hentes uden login – browsere og telefoner henter ikonet uden cookie.
ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ikoner")
IKON_V = "3540"                   # 3.54.0: nyt logo og app-ikon (bølgerne) – skift tallet, når ikonerne laves om, så telefoner henter dem igen
ICON_TAGS = ('<link rel="icon" href="/favicon.svg?v=%s" type="image/svg+xml"><link rel="icon" href="/favicon.ico?v=%s" sizes="32x32">'
             '<link rel="apple-touch-icon" href="/apple-touch-icon.png?v=%s"><link rel="manifest" href="/site.webmanifest?v=%s">'
             '<meta name="apple-mobile-web-app-title" content="Stream365"><meta name="application-name" content="Stream365">') % ((IKON_V,) * 4)
ICONS = {"favicon.svg": "image/svg+xml", "favicon.ico": "image/x-icon", "apple-touch-icon.png": "image/png",
         "apple-touch-icon-precomposed.png": "image/png", "icon-192.png": "image/png", "icon-512.png": "image/png",
         "icon-maskable-512.png": "image/png", "logo-boelger.svg": "image/svg+xml"}
PAGE = PAGE.replace("__ICON_TAGS__", ICON_TAGS)
MANIFEST = {"name": "Stream365-guiden", "short_name": "Stream365", "start_url": "/?app=1", "scope": "/", "display": "minimal-ui",
            "background_color": "#0B0C0E", "theme_color": "#0B0C0E", "lang": "da",
            "icons": [{"src": "/icon-192.png?v=" + IKON_V, "sizes": "192x192", "type": "image/png", "purpose": "any"},
                      {"src": "/icon-512.png?v=" + IKON_V, "sizes": "512x512", "type": "image/png", "purpose": "any"},
                      {"src": "/icon-maskable-512.png?v=" + IKON_V, "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]}


@app.get("/site.webmanifest")
def manifest():
    return JSONResponse(MANIFEST, media_type="application/manifest+json", headers={"Cache-Control": "public, max-age=86400"})


def _icon(name):
    f = "apple-touch-icon.png" if name == "apple-touch-icon-precomposed.png" else name
    return FileResponse(os.path.join(ICON_DIR, f), media_type=ICONS[name], headers={"Cache-Control": "public, max-age=604800"})


for _n in ICONS:
    app.add_api_route("/" + _n, (lambda n: (lambda: _icon(n)))(_n), methods=["GET"], include_in_schema=False)

# 3.52.0: Buddys figur (popcorn-maskotten) – billederne hentes uden login som ikonerne; kun filerne i mappen kan hentes
from buddy_figur import MAPPE as BUDDY_DIR, filer as _buddy_filer   # noqa: E402
BUDDY_FILER = set(_buddy_filer())


@app.get("/buddy/{name}")
def buddy_figur(name: str):
    if name not in BUDDY_FILER:
        return JSONResponse({"detail": "findes ikke"}, status_code=404)
    return FileResponse(os.path.join(BUDDY_DIR, name), media_type="image/webp", headers={"Cache-Control": "public, max-age=604800"})


@app.get("/robots.txt")
def robots():
    return HTMLResponse("User-agent: *\nDisallow: /\n", media_type="text/plain")


@app.get("/{path:path}")
def site(path: str, req: Request):
    """Siden selv – kun for dem, der er logget ind."""
    if not logged_in(req):
        if path == "" or path.endswith((".html", "/")) or "." not in os.path.basename(path):
            return RedirectResponse("/login?next=" + urllib.parse.quote(safe_next("/" + path), safe="/"), status_code=303)
        return JSONResponse({"detail": "log ind først"}, status_code=401)
    s = session(req)
    wants_page = path == "" or path.endswith((".html", "/")) or "." not in os.path.basename(path)
    if not has_accepted(s[0]):
        return rules_page("/" + path, s[1]) if wants_page else JSONResponse({"detail": "acceptér reglerne først"}, status_code=401)
    full = os.path.realpath(os.path.join(SITE_DIR, path))
    if any(part.startswith(("_", ".")) for part in path.split("/") if part):
        full = ""    # filer, der begynder med _ eller . (fx _regler.json), vises aldrig
    if full != SITE_DIR and not full.startswith(SITE_DIR + os.sep):
        return page("<h1>Siden findes ikke</h1><p>Adressen er forkert.</p><a class=\"btn\" href=\"/\">Til forsiden</a>", 404)
    if os.path.isdir(full):
        full = os.path.join(full, "index.html")
    if full == os.path.join(SITE_DIR, "index.html"):
        full = guide_index()
    if not os.path.isfile(full):
        return page("<h1>Siden findes ikke</h1><p>Adressen er forkert.</p><a class=\"btn\" href=\"/\">Til forsiden</a>", 404)
    is_html = full.endswith(".html")
    if is_html:
        stat_visit(s[0], s[1])
    tags = ('<script src="/api/tema.js" defer></script>' if TEMA_ON else "") + \
           ('<script src="/api/status.js" defer></script>' if UPTIME_URL else "") + \
           ('<script src="/api/nyheder.js" defer></script>' if NEWS_ON else "") + \
           ('<script src="/api/konto.js" defer></script>' if KONTO_ON and has_accepted(s[0]) else "") + \
           ('<script src="/api/find.js?v=%s" defer></script>' % JS_V["find"] if KONTO_ON and FIND_ON and has_accepted(s[0]) else "") + \
           ('<script src="/api/buddy.js?v=%s" defer></script>' % JS_V["buddy"] if KONTO_ON and FIND_ON and has_accepted(s[0]) else "") + \
           ('<script src="/api/klokke.js" defer></script>' if KONTO_ON and has_accepted(s[0]) else "") + \
           ('<script src="/api/stat.js" defer></script>' if not stat_excluded(s[0], s[1]) else "")
    if is_html and tags:
        doc = guide_doc(full)
        doc = doc.replace("</head>", prefs_head(s[0]) + "</head>", 1) if "</head>" in doc else prefs_head(s[0]) + doc
        if TEMA_ON:
            doc = tema_doc(doc)
        doc = doc.replace("</body>", tags + "</body>", 1) if "</body>" in doc else doc + tags
        if "/site.webmanifest" not in doc:
            doc = doc.replace("</head>", ICON_TAGS + "</head>", 1)
        return HTMLResponse(doc, headers={"Cache-Control": "private, no-cache", "X-Robots-Tag": "noindex, nofollow"})
    return FileResponse(full, media_type=mimetypes.guess_type(full)[0] or "application/octet-stream",
                        headers={"Cache-Control": "private, no-cache" if is_html else "private, max-age=86400",
                                 "X-Robots-Tag": "noindex, nofollow"})
