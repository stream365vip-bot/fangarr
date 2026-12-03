"""Ny kunde og Stop kunde (2.5.0).

**Ny kunde** (Kunder › Ny kunde) er en guide i fire trin:
1. Oplysninger: navn, kontakt, tjenester og pris, hyppighed (standard kvartal), betalingsdato og -metode,
   evt. "henvist af" og en prøveperiode i dage.
2. Plex-kontoen: Fangarr foreslår brugernavn og e-mail (`s365` + initialer + MMDD @ eget domæne) og et kodeord,
   der er let at taste på et tv (`Skov-Lampe-4729`). Jesper opretter kontoen på plex.tv.
3. Fangarr logger ind på den nye konto, sætter kontoindstillingerne, deler alle biblioteker, accepterer invitationen,
   kobler kontoen til kundekortet og opretter brugeren i Seerr. Hvert trin vises med ✓/✗ og kan prøves igen –
   det, der fejler, kan gøres i hånden. Kontoens adgangsnøgle bruges kun under trinnet og gemmes aldrig.
4. Velkomstbeskeden med login lægges i send-køen. Jesper sender den selv.

**Opkrævning:** første opkrævning laves samme dag (cyklus = denne måned, betalingsdato = i dag). Henvist kunde:
én gratis måned trækkes fra. Den, der har henvist, får én måneds rabat på sin næste opkrævning – først når den nye
kunde har betalt første gang. Henvisning kan slås fra og gælder kun til en dato (1. jan. 2027).
Prøvekunder har status "prøve" og opkræves ikke; på dagen kommer der en besked med Fortsæt · Stop · +3 dage.
Trykkes der ikke, fortsætter adgangen, og kunden står under *Kræver din handling*.

**Stop kunde:** kontrolside først. Plex-delingen fjernes (præcis én deling skal passe til kontoen), status Stoppet
(så lukker Seerr-styringen selv for ønsker), ikke-anmodede opkrævninger springes over, anmodede men ubetalte efter
Jespers valg, IPTV "fornyes ikke", årsag og note på tidslinjen og farvel-besked i send-køen. Med det samme eller
på en dato. **Genåbn:** del igen (historikken bevares), status aktiv, opkrævning fra en valgt dato, IPTV efter valg.

Afprøvet mod plex.tv 28. nov. 2026: fjern og genskab en deling (owner-nøglen). IKKE afprøvet endnu: login på en helt
ny konto fra serveren, kontoindstillingerne og accept af invitationen – derfor er de lavet, så en fejl kun stopper
det ene trin. Kald og felter står samlet nedenfor, så de let kan rettes efter afprøvningen.
"""

import datetime
import json
import os
import re
import secrets
import time
import uuid
import xml.etree.ElementTree as ET

import httpx
from fastapi import APIRouter, HTTPException, Request

from . import beskeder, kunder

router = APIRouter(prefix="/api/forloeb")
D = {}   # udfyldes af main.py: db, kv_get, kv_set, now, iso, telegram_rows, log, oensker_kick

PLEX_URL = (os.environ.get("PLEX_URL") or "").rstrip("/")
PLEX_TOKEN = os.environ.get("PLEX_TOKEN") or ""
PLEX_TV = (os.environ.get("PLEX_TV_URL") or "https://plex.tv").rstrip("/")
SEERR_URL = (os.environ.get("SEERR_URL") or "").rstrip("/")
SEERR_APIKEY = os.environ.get("SEERR_APIKEY") or ""

rows, one, run = kunder.rows, kunder.one, kunder.run

SETTINGS_KEY = "forloeb_settings"
STEPS_KEY = "forloeb_konto"
TRIAL_KEY = "forloeb_trial_sent"
DEFAULTS = {
    "referral_on": True,              # henvisning slået til
    "referral_until": "2027-01-01",   # gælder for kunder oprettet før denne dato
    "mail_domain": "stream365.vip",   # Cloudflare Email Routing (catch-all) sender alt videre til Jesper
    "freq": "kvartal",                # standard for nye kunder
    "trial_hour": 8,                  # besked om udløbet prøveperiode fra kl.
    "stop_hour": 3,                   # planlagte stop udføres fra kl. (stille tidspunkt)
}
REASONS = {"selv": "Kunden har selv opsagt", "betaling": "Manglende betaling", "deling": "Kontodeling",
           "proeve": "Prøveperioden blev ikke fortsat", "andet": "Andet"}

# Ord til kodeord, der er lette at taste med en fjernbetjening: ingen æøå, ingen tegn, der ligner hinanden.
WORDS = ("Skov Lampe Bord Stol Hus Bil Sol Mane Hav Strand Bjerg Sko Hue Kat Hund Hest Fisk Fugl Ugle Ulv Kop Gaffel Ske Kage "
         "Brod Ost Kaffe Saft Vand Regn Sne Vind Storm Lyn Torden Sky Rose Tulipan Eg Bog Gran Birk Pil Ask Kirsebaer Pigen Kiwi "
         "Banan Citron Melon Druer Tog Bus Fly Skib Cykel Raket Traktor Kano Robot Pirat Ridder Konge Dronning Prins Trold Nisse "
         "Engel Drage Gul Rod Blaa Gron Hvid Sort Lilla Brun Orange Guld Solv Kobber Sommer Vinter Foraar Morgen Aften Middag "
         "Fest Sang Dans Musik Tromme Fiol Harpe Mus Abe Tiger Panda Zebra Krokodille Hval Frø Sal Tag Mur Port Nøgle").split()
WORDS = tuple(w for w in WORDS if re.fullmatch(r"[A-Za-z]{3,10}", w))   # ingen æøå, ingen meget korte ord


def setup(**deps):
    D.update(deps)


def now():
    return D["now"]()


def iso(dt=None):
    return D["iso"](dt or now())


def today():
    return now().date()


def settings():
    s = dict(DEFAULTS)
    s.update(D["kv_get"](SETTINGS_KEY, {}) or {})
    return s


def referral_active(s=None):
    s = s or settings()
    return bool(s["referral_on"]) and today().isoformat() < str(s["referral_until"] or "0000")


def init():
    con = D["db"]()
    with con:
        have = {r[1] for r in con.execute("PRAGMA table_info(k_customers)").fetchall()}
        for col in ("trial_end TEXT", "referred_by INTEGER", "stop_date TEXT", "stop_plan TEXT DEFAULT ''", "stopped_at TEXT",
                    "stop_reason TEXT DEFAULT ''"):
            if col.split(" ")[0] not in have:
                con.execute(f"ALTER TABLE k_customers ADD COLUMN {col}")
        con.execute("CREATE TABLE IF NOT EXISTS fl_ref (id INTEGER PRIMARY KEY AUTOINCREMENT, new_cid INTEGER, referrer_cid INTEGER,"
                    " created TEXT, rewarded_at TEXT, adjust_id INTEGER)")
    con.close()


def _customer(cid):
    c = one("SELECT * FROM k_customers WHERE id=?", (cid,))
    if not c:
        raise HTTPException(404, "kunden findes ikke")
    return c


def _fornavn(name):
    return beskeder.first_name(name)


# ---------------------------------------------------------------- forslag: brugernavn, e-mail og kodeord

def initials(name):
    words = [w for w in kunder.norm(name).split() if w]
    if not words:
        return ""
    ini = "".join(w[0] for w in words)
    return ini[:3] if len(ini) <= 3 else ini[0] + ini[1] + ini[-1]      # John Sebastian Smith -> jss · mange navne: første, anden, sidste


def username_taken(u):
    u = u.lower()
    return bool(one("SELECT 1 FROM k_services WHERE lower(username)=? OR lower(email) LIKE ?", (u, u + "@%"))
                or one("SELECT 1 FROM k_plex WHERE lower(username)=?", (u,)))


def suggest_username(name, when=None):
    d = when or today()
    base = f"s365{initials(name) or 'kunde'}{d.month:02d}{d.day:02d}"
    if not username_taken(base):
        return base
    for ch in "bcdefghjkmnpqrstuvwxyz":
        if not username_taken(base + ch):
            return base + ch
    return base + secrets.token_hex(2)


def password():
    a, b = secrets.choice(WORDS), secrets.choice(WORDS)
    while b == a:
        b = secrets.choice(WORDS)
    return f"{a}-{b}-{secrets.randbelow(9000) + 1000}"


@router.post("/forslag")
async def suggestion(req: Request):
    b = await req.json()
    name = str(b.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "skriv kundens navn først")
    u = suggest_username(name)
    return {"username": u, "email": f"{u}@{settings()['mail_domain']}", "password": password()}


@router.get("/ledigt")
def free(username: str = ""):
    u = username.strip().lower()
    return {"username": u, "taken": bool(u) and username_taken(u)}


# ---------------------------------------------------------------- plex.tv

def _client_id():
    cid = D["kv_get"]("plex_client_id")
    if not cid:
        cid = "fangarr-" + uuid.uuid4().hex[:16]
        D["kv_set"]("plex_client_id", cid)
    return cid


def _hdr(token=None, json_=True):
    h = {"X-Plex-Client-Identifier": _client_id(), "X-Plex-Product": "Fangarr", "X-Plex-Version": "2.5"}
    if token:
        h["X-Plex-Token"] = token
    if json_:
        h["Accept"] = "application/json"
    return h


def plex_ready():
    return bool(PLEX_URL and PLEX_TOKEN)


def _ptv(method, path, token=None, json_=True, **kw):
    """Kald til plex.tv. Fejlbeskeder indeholder aldrig nøgler eller kodeord."""
    try:
        r = httpx.request(method, PLEX_TV + path, headers=_hdr(token, json_), timeout=30, **kw)
    except httpx.HTTPError as e:
        raise RuntimeError(f"plex.tv svarer ikke ({e.__class__.__name__})") from None
    if r.status_code >= 400:
        txt = ""
        try:
            j = r.json()
            errs = j.get("errors") or []
            txt = "; ".join(str(e.get("message") or "") for e in errs if isinstance(e, dict)) or str(j.get("error") or "")
        except ValueError:
            txt = re.sub(r"<[^>]+>", " ", r.text or "")
        raise RuntimeError(f"plex.tv svarede {r.status_code}" + (f": {txt.strip()[:160]}" if txt.strip() else ""))
    return r


_mid = {"id": "", "at": 0.0}


def machine_id():
    if _mid["id"] and time.time() - _mid["at"] < 3600:
        return _mid["id"]
    try:
        r = httpx.get(PLEX_URL + "/identity", headers={"X-Plex-Token": PLEX_TOKEN, "Accept": "application/json"}, timeout=15)
        r.raise_for_status()
        mid = (r.json().get("MediaContainer") or {}).get("machineIdentifier")
    except (httpx.HTTPError, ValueError) as e:
        raise RuntimeError(f"Plex-serveren svarer ikke ({e.__class__.__name__})") from None
    if not mid:
        raise RuntimeError("Plex-serveren gav ikke sit id")
    _mid.update(id=mid, at=time.time())
    return mid


def library_ids():
    """Bibliotekernes plex.tv-id (ikke de lokale numre) – alle biblioteker på serveren."""
    r = _ptv("GET", f"/api/servers/{machine_id()}", PLEX_TOKEN, json_=False)
    ids = [s.get("id") for s in ET.fromstring(r.content).iter("Section") if s.get("id")]
    if not ids:
        raise RuntimeError("plex.tv gav ingen biblioteker for serveren")
    return [int(i) for i in ids]


def shares():
    r = _ptv("GET", f"/api/servers/{machine_id()}/shared_servers", PLEX_TOKEN, json_=False)
    out = []
    for s in ET.fromstring(r.content).iter("SharedServer"):
        try:
            uid = int(s.get("userID") or 0)
        except ValueError:
            uid = 0
        out.append({"id": s.get("id"), "username": s.get("username") or "", "email": s.get("email") or "", "user_id": uid,
                    "accepted": bool(s.get("acceptedAt") and s.get("acceptedAt") != "0"), "sections": len(list(s.iter("Section")))})
    return out


def share_for(pid=None, names=()):
    """Delinger, der passer til kontoen (Plex-bruger-id, ellers brugernavn/e-mail)."""
    names = {n.lower() for n in names if n}
    all_ = shares()
    hit = [s for s in all_ if pid and s["user_id"] == pid]
    if not hit and names:
        hit = [s for s in all_ if s["username"].lower() in names or s["email"].lower() in names]
    return hit


def share(identifier):
    mid = machine_id()
    body = {"server_id": mid, "shared_server": {"library_section_ids": library_ids(), "invited_email": identifier}, "sharing_settings": {}}
    r = _ptv("POST", f"/api/servers/{mid}/shared_servers", PLEX_TOKEN, json_=False, json=body)
    m = re.search(r'\bid="(\d+)"', r.text or "") or re.search(r'"id"\s*:\s*(\d+)', r.text or "")
    return m.group(1) if m else ""


def unshare(share_id):
    _ptv("DELETE", f"/api/servers/{machine_id()}/shared_servers/{share_id}", PLEX_TOKEN, json_=False)


# Kontoindstillinger på en ny konto – afprøvet og bekræftet på en ny konto 28. nov. 2026 (GET /api/v2/user viste værdierne).
PROFILE = {"defaultAudioLanguage": "da", "autoSelectAudio": "1", "defaultSubtitleLanguage": "da", "autoSelectSubtitle": "2",
           "defaultSubtitleAccessibility": "0", "defaultSubtitleForced": "0", "watchedIndicator": "1",
           "mediaReviewsVisibility": "3"}   # 3 = Intet indhold (aflæst på testkontoen 28. nov.; 0 = Plex-brugere og anmeldere)
# Online mediekilder og Opdag (aflæst på testkontoen, sat i hånden 28. nov.). scrobbling = "Synkronisér min visningsstatus og
# bedømmelser" – skal være opt_in (aktiv).
OPT_OUTS = {"tv.plex.provider.podcasts": "opt_out", "tv.plex.provider.news": "opt_out", "tv.plex.provider.webshows": "opt_out",
            "tv.plex.provider.music": "opt_out", "tv.plex.provider.vod": "opt_out", "tv.plex.provider.epg": "opt_out",
            "includeAvailabilities": "opt_out", "includeDiscoverSource": "opt_out", "includeMetadataInSearch": "opt_out",
            "includeSocialProof": "opt_out", "scrobbling": "opt_in"}


def signin(login, pw):
    r = _ptv("POST", "/api/v2/users/signin", data={"login": login, "password": pw, "rememberMe": "false"})
    j = r.json()
    if not j.get("authToken"):
        raise RuntimeError("plex.tv gav ingen adgang – tjek brugernavn og kodeord (eller om Plex beder om en captcha)")
    return {"token": j["authToken"], "id": int(j.get("id") or 0), "uuid": j.get("uuid") or "", "username": j.get("username") or ""}


def set_account(acc):
    """Sæt kontoindstillingerne. Returnerer liste af (hvad, ok, tekst) – hvert delskridt for sig.

    Afprøvet på en ny konto 28. nov. 2026: lyd og undertekster, set-indikatorer, bedømmelser og online mediekilder kan sættes.
    Sprog (PUT /api/v2/user locale) afvises af plex.tv for andre apps end Plex' egne ("not available for this device", 1068),
    og privatliv (visningshistorik, venner, kontosynlighed) ligger ikke i plex.tv's API (/api/v2/user/privacy er kun
    Plex' statistik). De to sættes i hånden, mens kontoen oprettes (trin 2 i guiden)."""
    out = []
    try:
        _ptv("PUT", "/api/v2/user/profile", acc["token"], params=PROFILE)
        out.append(("Lyd og undertekster dansk, set-indikatorer, bedømmelser", True, ""))
    except RuntimeError as e:
        out.append(("Lyd og undertekster dansk, set-indikatorer, bedømmelser", False, str(e)))
    bad = []
    for key, value in OPT_OUTS.items():
        try:
            _ptv("POST", f"/api/v2/user/{acc['uuid']}/settings/opt_outs", acc["token"], params={"key": key, "value": value})
        except RuntimeError as e:
            bad.append(f"{key}: {e}")
    out.append(("Online mediekilder og Opdag slået fra, synkronisering af visningsstatus slået til", not bad, "; ".join(bad)[:300]))
    return out


def accept(acc):
    """Acceptér invitationen fra serveren på den nye kontos vegne."""
    r = _ptv("GET", "/api/invites/requests", acc["token"], json_=False)
    inv = [i for i in ET.fromstring(r.content).iter("Invite") if i.get("server") in ("1", "true")]
    for i in inv:
        _ptv("PUT", f"/api/invites/requests/{i.get('id')}", acc["token"], json_=False, params={"friend": "0", "server": "1", "home": "0"})
    return len(inv)


def seerr_import(pid):
    if not (SEERR_URL and SEERR_APIKEY):
        return None
    r = httpx.post(SEERR_URL + "/api/v1/user/import-from-plex", headers={"X-Api-Key": SEERR_APIKEY}, json={"plexIds": [str(pid)]}, timeout=30)
    r.raise_for_status()
    return True


# ---------------------------------------------------------------- ny kunde

def _plex_service(cid):
    return one("SELECT * FROM k_services WHERE customer_id=? AND service='plex' ORDER BY active DESC, id LIMIT 1", (cid,))


def _first_charge(cid):
    """Første opkrævning for kunden – i dag, for hele perioden (gratis måned trækkes fra via fradraget)."""
    c = _customer(cid)
    if not kunder.FREQ.get(c["freq"]):
        return None
    period = kunder.cur_period()
    con = D["db"]()
    try:
        with con:
            if con.execute("SELECT id FROM k_charges WHERE customer_id=? AND period=?", (cid, period)).fetchone():
                return None
            sv = [dict(r) for r in con.execute("SELECT * FROM k_services WHERE customer_id=?", (cid,)).fetchall()]
            kunder._create_charge(con, dict(c), sv, period)
            r = con.execute("SELECT id FROM k_charges WHERE customer_id=? AND period=?", (cid, period)).fetchone()
            return r["id"] if r else None
    finally:
        con.close()


def _start_billing(cid, when=None):
    """Cyklus starter i den måned, betalingsdatoen er dagen (sat ved oprettelse, Fortsæt og Genåbn)."""
    d = when or today()
    run("UPDATE k_customers SET cycle=?, due_day=?, updated=? WHERE id=?", (d.month, d.day, iso(), cid))


def _money(v):
    return kunder.num(kunder.money(v))


@router.post("/ny")
async def new_customer(req: Request):
    b = await req.json()
    s = settings()
    # "email" er Plex-kontoens adresse på eget domæne – kundens egen e-mail (kontakt) hedder "customer_email"
    d = kunder.clean_customer({**b, "email": b.get("customer_email") or "", "status": "aktiv", "kind": "kunde", "freq": b.get("freq") or s["freq"]})
    username = str(b.get("username") or "").strip().lower()
    email = str(b.get("email") or "").strip().lower()
    pw = str(b.get("password") or "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,40}", username):
        raise HTTPException(400, "brugernavnet må kun have små bogstaver, tal, punktum, bindestreg og understreg (3–40 tegn)")
    if username_taken(username):
        raise HTTPException(400, f"brugernavnet {username} er allerede brugt af en kunde i Fangarr – vælg et andet")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", email):
        raise HTTPException(400, "skriv en gyldig e-mail til kontoen")
    if len(pw) < 8:
        raise HTTPException(400, "kodeordet skal være mindst 8 tegn")
    price = _money(b.get("price"))
    if price <= 0:
        raise HTTPException(400, "skriv prisen for Plex pr. måned")
    trial = max(0, min(int(_money(b.get("trial_days")) or 0), 90))
    ref = int(b.get("referred_by") or 0)
    if ref:
        if not referral_active(s):
            raise HTTPException(400, "henvisning er slået fra eller udløbet (Kunder › Indstillinger › Ny kunde)")
        rc = _customer(ref)
        if rc["kind"] != "kunde":
            raise HTTPException(400, "kun betalende kunder kan henvise")
    iptv = [x for x in (b.get("extra") or []) if isinstance(x, dict) and x.get("service") in dict(kunder.SERVICES)]
    if trial:
        d["status"] = "prøve"
    con = D["db"]()
    try:
        with con:
            cur = con.execute("INSERT INTO k_customers (name, status, kind, method, freq, cycle, due_day, phone, email, contact, notes, tg, fb,"
                              " revolut, created, updated, trial_end, referred_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              (d["name"], d["status"], "kunde", d["method"], d["freq"], today().month, today().day, d["phone"], d["email"],
                               d["contact"], d["notes"], d["tg"], d["fb"], d["revolut"], iso(), iso(),
                               (today() + datetime.timedelta(days=trial)).isoformat() if trial else None, ref or None))
            cid = cur.lastrowid
            con.execute("INSERT INTO k_services (customer_id, service, label, price, username, email, password, note, active)"
                        " VALUES (?,?,?,?,?,?,?,?,1)", (cid, "plex", "", price, username, email, pw, "oprettet med Ny kunde"))
            for x in iptv:
                con.execute("INSERT INTO k_services (customer_id, service, label, price, active) VALUES (?,?,?,?,1)",
                            (cid, x["service"], str(x.get("label") or "")[:60], _money(x.get("price"))))
            if ref:
                con.execute("INSERT INTO k_adjust (customer_id, amount, text, remaining, created) VALUES (?,?,?,?,?)",
                            (cid, -price, f"Gratis måned – henvist af {_fornavn(rc['name'])}", 1, iso()))
                con.execute("INSERT INTO fl_ref (new_cid, referrer_cid, created) VALUES (?,?,?)", (cid, ref, iso()))
    finally:
        con.close()
    txt = "Oprettet med Ny kunde" + (f" – prøveperiode {trial} dage" if trial else "") + (f" – henvist af {rc['name']}" if ref else "")
    beskeder.event(cid, "kunde", txt)
    if ref:
        beskeder.event(ref, "kunde", f"Har henvist {d['name']} – rabat på næste opkrævning, når {_fornavn(d['name'])} har betalt første gang")
    if not trial:
        _first_charge(cid)
    D["log"].info("Ny kunde oprettet (nr. %s)%s", cid, " med prøveperiode" if trial else "")
    return flow(cid)


STEP_TITLES = [("login", "Log ind på den nye konto"), ("settings", "Kontoindstillinger"), ("share", "Del alle biblioteker"),
               ("accept", "Acceptér invitationen"), ("link", "Kobl kontoen til kundekortet"), ("seerr", "Opret brugeren i Seerr"),
               ("navn", "Sæt kundens navn i Tautulli og Seerr")]


def _steps(cid):
    st = (D["kv_get"](STEPS_KEY, {}) or {}).get(str(cid)) or {}
    return [{"key": k, "title": t, **(st.get(k) or {"state": "venter", "text": ""})} for k, t in STEP_TITLES]


def _save_step(cid, key, state, text="", extra=None):
    allst = D["kv_get"](STEPS_KEY, {}) or {}
    st = allst.get(str(cid)) or {}
    st[key] = {"state": state, "text": str(text)[:600], "at": iso(), **(extra or {})}
    allst[str(cid)] = st
    D["kv_set"](STEPS_KEY, allst)


def flow(cid):
    c = _customer(cid)
    sv = _plex_service(cid)
    welcome = one("SELECT q.id, i.status FROM b_queue q JOIN b_items i ON i.queue_id=q.id WHERE q.kind='login' AND i.customer_id=? ORDER BY q.id DESC LIMIT 1", (cid,))
    return {"customer_id": cid, "name": c["name"], "status": c["status"], "trial_end": c["trial_end"],
            "username": sv["username"] if sv else "", "email": sv["email"] if sv else "", "service_id": sv["id"] if sv else None,
            "plex_user_id": sv["plex_user_id"] if sv else None, "steps": _steps(cid), "plex_ready": plex_ready(),
            "seerr": bool(SEERR_URL and SEERR_APIKEY), "welcome": welcome}


@router.get("/{cid}/konto")
def flow_get(cid: int):
    return flow(cid)


def _link(cid, sv, acc, c):
    con = D["db"]()
    try:
        with con:
            con.execute("INSERT INTO k_plex (user_id, username, friendly_name, email, last_seen, active, synced) VALUES (?,?,?,?,NULL,1,?)"
                        " ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, active=1", (acc["id"], acc["username"] or sv["username"],
                                                                                                   c["name"], sv["email"], iso()))
            con.execute("UPDATE k_services SET plex_user_id=? WHERE id=?", (acc["id"], sv["id"]))
    finally:
        con.close()


@router.post("/{cid}/konto")
async def flow_run(cid: int, req: Request):
    """Kør trinnene for kontoen. {"only": ["share"]} kører kun de valgte (Prøv igen). Et trin, der fejler, stopper kun sig selv."""
    b = await req.json()
    only = set(b.get("only") or [k for k, _ in STEP_TITLES])
    c = _customer(cid)
    sv = _plex_service(cid)
    if not sv:
        raise HTTPException(400, "kunden har ingen Plex-tjeneste")
    if not plex_ready():
        raise HTTPException(400, "PLEX_URL og PLEX_TOKEN mangler i fangarr.env")
    pw = (one("SELECT password FROM k_services WHERE id=?", (sv["id"],)) or {}).get("password") or ""
    acc = None
    need_login = only & {"login", "settings", "accept", "link"}
    if need_login:
        try:
            acc = signin(sv["username"] or sv["email"], pw)
            _save_step(cid, "login", "ok", f"logget ind som {acc['username'] or sv['username']}")
        except RuntimeError as e:
            _save_step(cid, "login", "fejl", f"{e}. Tjek at kontoen er oprettet med præcis det brugernavn og kodeord, der står på kundekortet.")
    if "settings" in only:
        if not acc:
            _save_step(cid, "settings", "fejl", "kræver login – sæt indstillingerne i hånden på plex.tv, eller prøv igen")
        else:
            res = set_account(acc)
            bad = [f"{w}: {t}" for w, ok, t in res if not ok]
            _save_step(cid, "settings", "ok" if not bad else "delvis" if len(bad) < len(res) else "fejl",
                       "dansk lyd og undertekster, set-indikatorer, bedømmelser (intet indhold), online mediekilder og Opdag fra, synkronisering til (sprog og privatliv sætter du selv i trin 2)"
                       if not bad else "Sæt i hånden på plex.tv: " + " · ".join(bad))
    if "share" in only:
        try:
            have = share_for(acc["id"] if acc else sv["plex_user_id"], (sv["username"], sv["email"]))
            if have:
                _save_step(cid, "share", "ok", "kontoen var allerede delt" + (" og har accepteret" if have[0]["accepted"] else ""))
            else:
                sid = share(sv["username"] or sv["email"])
                _save_step(cid, "share", "ok", f"delt med alle biblioteker" + (f" (deling {sid})" if sid else ""))
        except RuntimeError as e:
            _save_step(cid, "share", "fejl", f"{e}. Del serveren i hånden i Plex › Indstillinger › Administrer biblioteksadgang.")
    if "accept" in only:
        if not acc:
            _save_step(cid, "accept", "fejl", "kræver login – log ind på kontoen i app.plex.tv og acceptér invitationen")
        else:
            try:
                n = accept(acc)
                time.sleep(0.5 if n else 0)
                ok = [s for s in share_for(acc["id"], (sv["username"], sv["email"])) if s["accepted"]]
                _save_step(cid, "accept", "ok" if ok else "fejl",
                           ("invitationen er accepteret" if n else "ingen invitation at acceptere – delingen er aktiv") if ok
                           else "delingen er ikke accepteret endnu – log ind på kontoen i app.plex.tv og acceptér invitationen")
            except RuntimeError as e:
                _save_step(cid, "accept", "fejl", f"{e}. Log ind på kontoen i app.plex.tv og acceptér invitationen.")
    if "link" in only:
        if acc and acc["id"]:
            _link(cid, sv, acc, c)
            _save_step(cid, "link", "ok", f"Plex-bruger {acc['id']} koblet til kundekortet")
            sv = _plex_service(cid)
        elif sv["plex_user_id"]:
            _save_step(cid, "link", "ok", "allerede koblet")
        else:
            _save_step(cid, "link", "fejl", "kræver login – ellers kobles kontoen ved nattens synk fra Tautulli, når den har været i brug")
    if "seerr" in only:
        pid = sv["plex_user_id"] or (acc or {}).get("id")
        if not (SEERR_URL and SEERR_APIKEY):
            _save_step(cid, "seerr", "sprunget", "Seerr er ikke sat op i fangarr.env – kunden opretter sig selv ved første login i Seerr")
        elif not pid:
            _save_step(cid, "seerr", "fejl", "kontoen er ikke koblet endnu")
        else:
            try:
                seerr_import(pid)
                _save_step(cid, "seerr", "ok", "oprettet uden ret til at ønske (pakker styres af Fangarr)")
                if D.get("oensker_kick"):
                    D["oensker_kick"]()
            except httpx.HTTPError as e:
                _save_step(cid, "seerr", "fejl", f"Seerr svarede ikke ({e.__class__.__name__}) – kunden opretter sig selv ved første login i Seerr")
    if "navn" in only:
        # 3.12.0: uden navnet står kunden med sit Plex-brugernavn (s365…) i Tautulli, Seerr og Fangarrs lister
        pid = sv["plex_user_id"] or (acc or {}).get("id")
        if not pid:
            _save_step(cid, "navn", "fejl", "kontoen er ikke koblet endnu")
        else:
            ok, bad = [], []
            for label, on, fn in (("Tautulli", D.get("tautulli_enabled") and D["tautulli_enabled"](), D.get("tautulli_set_name")),
                                  ("Seerr", bool(SEERR_URL and SEERR_APIKEY), D.get("seerr_set_name"))):
                if not on or not fn:
                    continue
                try:
                    fn(pid, c["name"])
                    ok.append(label)
                except Exception as e:
                    bad.append(f"{label}: {str(e)[:120] if isinstance(e, RuntimeError) else e.__class__.__name__}")
            if ok and "Tautulli" in ok:
                run("UPDATE k_plex SET friendly_name=? WHERE user_id=?", (c["name"], pid))
            if not ok and not bad:
                _save_step(cid, "navn", "sprunget", "hverken Tautulli eller Seerr er sat op i fangarr.env")
            else:
                _save_step(cid, "navn", "ok" if not bad else "fejl",
                           (f"{c['name']} sat i " + " og ".join(ok) if ok else "") + ((" · " if ok else "") + "; ".join(bad) +
                           " – prøv igen om lidt, eller ret navnet i Tautulli (Users › blyanten)" if bad else ""))
    acc = None   # adgangsnøglen til kontoen gemmes aldrig
    done = [s for s in _steps(cid) if s["state"] == "ok"]
    if len(done) == len(STEP_TITLES) or (b.get("only") is None):
        beskeder.event(cid, "kunde", "Plex-konto: " + ", ".join(f"{s['title']} {'✓' if s['state'] == 'ok' else '✗'}" for s in _steps(cid)))
    return flow(cid)


LOGIN_TEMPLATE = ("Hej {fornavn} 👋\n\nVelkommen til Stream365! Her er dit login til Plex:\n\n👤 Brugernavn: {brugernavn}\n🔑 Kodeord: {kodeord}\n\n"
                  "Hent appen Plex på dit tv eller din telefon, og log ind med brugernavnet og kodeordet. Du kan skifte kodeordet "
                  "på plex.tv, når du er logget ind.\n\nI guiden står alt, du skal vide – sådan kommer du i gang, reglerne og "
                  "hvordan du ønsker film og serier:\n{guide}\n\nSkriv endelig, hvis du har spørgsmål.\n\nMvh Stream365")
FAREWELL_TEMPLATE = ("Hej {fornavn}\n\nTak, fordi du har været kunde hos Stream365. Din adgang til Plex er nu lukket.\n\n"
                     "Du er altid velkommen tilbage – skriv bare, så åbner vi igen, og alt det, du har set, er gemt.\n\nMvh Stream365")


def ensure_templates():
    """2.5: skabelonerne Velkomst med login og Farvel (kun hvis de mangler – dine egne rettelser røres ikke)."""
    for kind, name, text in (("login", "Velkomst med login", LOGIN_TEMPLATE), ("farvel", "Farvel", FAREWELL_TEMPLATE)):
        if not one("SELECT id FROM b_templates WHERE kind=?", (kind,)):
            run("INSERT INTO b_templates (kind, name, text, updated) VALUES (?,?,?,?)", (kind, name, text, iso()))


def _queue_one(cid, kind, name):
    t = beskeder.template(kind=kind)
    c = _customer(cid)
    sv = _plex_service(cid)
    data = {"service_id": sv["id"]} if sv else {}
    qid = beskeder.new_queue(f"{name}: {c['name']}", t["text"], [c], kind=kind, template_id=t["id"], data_for={cid: data})
    return qid


@router.post("/{cid}/velkomst")
def welcome(cid: int):
    ensure_templates()
    qid = _queue_one(cid, "login", "Velkomst")
    return {"queue_id": qid, **flow(cid)}


# ---------------------------------------------------------------- prøveperiode

def trial_due():
    return rows("SELECT * FROM k_customers WHERE status='prøve' AND trial_end IS NOT NULL AND trial_end<=? ORDER BY trial_end", (today().isoformat(),))


def trial_go(cid):
    c = _customer(cid)
    if c["status"] != "prøve":
        return f"{c['name']} er ikke på prøve længere", None
    run("UPDATE k_customers SET status='aktiv', updated=? WHERE id=?", (iso(), cid))
    _start_billing(cid)
    chid = _first_charge(cid)
    beskeder.event(cid, "kunde", "Prøveperioden fortsat som kunde – første opkrævning lavet")
    return f"{c['name']} fortsætter som kunde – første opkrævning er lavet", {"id": cid, "charge": chid, "trial_end": c["trial_end"]}


def trial_go_undo(u):
    ch = one("SELECT * FROM k_charges WHERE id=?", (u.get("charge") or 0,))
    if ch and not ch["requested_at"] and not ch["paid_at"]:
        run("DELETE FROM k_charges WHERE id=?", (ch["id"],))
    run("UPDATE k_customers SET status='prøve', trial_end=?, updated=? WHERE id=?", (u.get("trial_end"), iso(), u["id"]))
    beskeder.event(u["id"], "kunde", "Fortrudt: tilbage på prøve")
    return "Fortrudt – kunden er på prøve igen"


def trial_more(cid, days=3):
    c = _customer(cid)
    if c["status"] != "prøve":
        return f"{c['name']} er ikke på prøve længere", None
    base = max(today(), datetime.date.fromisoformat(c["trial_end"] or today().isoformat()))
    new = (base + datetime.timedelta(days=days)).isoformat()
    run("UPDATE k_customers SET trial_end=?, updated=? WHERE id=?", (new, iso(), cid))
    beskeder.event(cid, "kunde", f"Prøveperioden forlænget til {new}")
    sent = D["kv_get"](TRIAL_KEY, {}) or {}
    sent.pop(str(cid), None)
    D["kv_set"](TRIAL_KEY, sent)
    return f"{c['name']}: prøveperioden forlænget {days} dage", {"id": cid, "old": c["trial_end"]}


def trial_more_undo(u):
    run("UPDATE k_customers SET trial_end=? WHERE id=?", (u.get("old"), u["id"]))
    return "Fortrudt – den gamle dato gælder igen"


def trial_stop(cid):
    c = _customer(cid)
    if c["status"] != "prøve":
        return f"{c['name']} er ikke på prøve længere", None
    res = execute_stop(cid, {"reason": "proeve", "note": "", "unpaid": "annuller", "farvel": True})
    return f"{c['name']} er stoppet – {res['summary']}", None


@router.post("/{cid}/proeve")
async def trial_action(cid: int, req: Request):
    a = (await req.json()).get("action")
    if a == "fortsaet":
        txt, _ = trial_go(cid)
    elif a == "forlaeng":
        txt, _ = trial_more(cid)
    elif a == "stop":
        txt, _ = trial_stop(cid)
    else:
        raise HTTPException(400, "ukendt handling")
    return {"message": txt, **flow(cid)}


# ---------------------------------------------------------------- henvisning

def rewards():
    """Den, der har henvist, får én måneds rabat (sin egen månedspris), når den nye kunde har betalt første gang."""
    made = 0
    for r in rows("SELECT * FROM fl_ref WHERE rewarded_at IS NULL"):
        if not one("SELECT id FROM k_charges WHERE customer_id=? AND paid_at IS NOT NULL", (r["new_cid"],)):
            continue
        ref = one("SELECT * FROM k_customers WHERE id=?", (r["referrer_cid"],))
        new = one("SELECT name FROM k_customers WHERE id=?", (r["new_cid"],))
        if not ref:
            run("UPDATE fl_ref SET rewarded_at=? WHERE id=?", (iso(), r["id"]))
            continue
        price = kunder.monthly(rows("SELECT * FROM k_services WHERE customer_id=?", (ref["id"],)))
        aid = None
        if price > 0:
            aid = run("INSERT INTO k_adjust (customer_id, amount, text, remaining, created) VALUES (?,?,?,?,?)",
                      (ref["id"], -price, f"Tak for henvisningen af {_fornavn(new['name'] if new else '')} – gratis måned".replace("af  ", "af "), 1, iso()))
            beskeder.event(ref["id"], "kunde", f"Rabat for henvisning: {kunder._kr(price)} trækkes fra næste opkrævning")
        run("UPDATE fl_ref SET rewarded_at=?, adjust_id=? WHERE id=?", (iso(), aid, r["id"]))
        made += 1
    return made


# ---------------------------------------------------------------- stop og genåbn

def _plex_accounts(cid):
    out = []
    for s in rows("SELECT * FROM k_services WHERE customer_id=? AND service='plex' AND active=1", (cid,)):
        p = one("SELECT * FROM k_plex WHERE user_id=?", (s["plex_user_id"],)) if s["plex_user_id"] else None
        out.append({"service_id": s["id"], "plex_user_id": s["plex_user_id"], "name": (p or {}).get("friendly_name") or s["label"] or s["username"] or "Plex",
                    "names": [x for x in ((p or {}).get("username"), (p or {}).get("email"), s["username"], s["email"]) if x]})
    return out


def paid_until(cid):
    """Dagen, den betalte periode udløber (forslag til planlagt stop)."""
    c = _customer(cid)
    n = kunder.FREQ.get(c["freq"])
    last = one("SELECT period FROM k_charges WHERE customer_id=? AND paid_at IS NOT NULL ORDER BY period DESC LIMIT 1", (cid,))
    if not n or not last:
        return None
    return kunder._due_date(c["due_day"], kunder._add_months(last["period"][:7], n)).isoformat()


def stop_plan(cid):
    c = _customer(cid)
    accts = _plex_accounts(cid)
    plex = []
    err = ""
    if accts and plex_ready():
        try:
            for a in accts:
                hit = share_for(a["plex_user_id"], a["names"])
                plex.append({**a, "shares": len(hit), "share_id": hit[0]["id"] if len(hit) == 1 else None})
        except RuntimeError as e:
            err = str(e)
    else:
        plex = [{**a, "shares": None, "share_id": None} for a in accts]
    charges = rows("SELECT * FROM k_charges WHERE customer_id=? AND skipped=0 AND paid_at IS NULL ORDER BY period", (cid,))
    return {"customer_id": cid, "name": c["name"], "kind": c["kind"], "status": c["status"], "plex": plex, "plex_error": err,
            "plex_ready": plex_ready(), "skip": [{"period": x["period"], "amount": kunder.num(x["amount"])} for x in charges if not x["requested_at"]],
            "unpaid": [{"period": x["period"], "amount": kunder.num(x["amount"])} for x in charges if x["requested_at"]],
            "iptv": [{"label": l["label"] or l["username"] or "Linje", "expires": l["expires"]} for l in
                     rows("SELECT * FROM k_iptv WHERE customer_id=? AND renew=1", (cid,))],
            "paid_until": paid_until(cid), "stop_date": c["stop_date"], "reasons": REASONS,
            "warn": "Kunden er familie (Egen). Er du sikker på, at kontoen skal lukkes?" if c["kind"] == "egen" else ""}


@router.get("/{cid}/stop")
def stop_get(cid: int):
    return stop_plan(cid)


def _clean_stop(b):
    reason = b.get("reason") if b.get("reason") in REASONS else "andet"
    return {"reason": reason, "note": str(b.get("note") or "").strip()[:300], "unpaid": "annuller" if b.get("unpaid") == "annuller" else "behold",
            "farvel": bool(b.get("farvel", True))}


def execute_stop(cid, opts):
    """Udfør stoppet. Plex-delingen fjernes først – fejler det, ændres intet andet (så kan du prøve igen)."""
    c = _customer(cid)
    removed, missing = [], []
    for a in _plex_accounts(cid):
        if not plex_ready():
            raise RuntimeError("PLEX_URL og PLEX_TOKEN mangler i fangarr.env – fjern delingen i hånden")
        hit = share_for(a["plex_user_id"], a["names"])
        if len(hit) > 1:
            raise RuntimeError(f"{a['name']}: {len(hit)} delinger passer – Fangarr fjerner ingen for en sikkerheds skyld. Fjern den rigtige i hånden.")
        if not hit:
            missing.append(a["name"])
            continue
        unshare(hit[0]["id"])
        removed.append(a["name"])
    t = iso()
    con = D["db"]()
    try:
        with con:
            n_skip = con.execute("UPDATE k_charges SET skipped=1 WHERE customer_id=? AND paid_at IS NULL AND requested_at IS NULL AND skipped=0", (cid,)).rowcount
            n_unp = 0
            if opts["unpaid"] == "annuller":
                n_unp = con.execute("UPDATE k_charges SET skipped=1 WHERE customer_id=? AND paid_at IS NULL AND requested_at IS NOT NULL AND skipped=0", (cid,)).rowcount
            n_iptv = con.execute("UPDATE k_iptv SET renew=0 WHERE customer_id=? AND renew=1", (cid,)).rowcount
            con.execute("UPDATE k_customers SET status='stoppet', stop_date=NULL, stop_plan='', stopped_at=?, stop_reason=?, updated=? WHERE id=?",
                        (t, opts["reason"], t, cid))
    finally:
        con.close()
    bits = []
    if removed:
        bits.append("Plex-deling fjernet (" + ", ".join(removed) + ")")
    if missing:
        bits.append("ingen deling fundet for " + ", ".join(missing))
    if n_skip:
        bits.append(f"{n_skip} opkrævning{'er' if n_skip != 1 else ''} sprunget over")
    if n_unp:
        bits.append(f"{n_unp} anmodet{'e' if n_unp != 1 else ''} annulleret")
    if n_iptv:
        bits.append(f"{n_iptv} IPTV-linje{'r' if n_iptv != 1 else ''} fornyes ikke")
    summary = ", ".join(bits) or "status sat til Stoppet"
    beskeder.event(cid, "kunde", f"Stoppet – {REASONS[opts['reason']]}" + (f" ({opts['note']})" if opts["note"] else "") + f". {summary}.")
    if opts["farvel"]:
        ensure_templates()
        _queue_one(cid, "farvel", "Farvel")
    if D.get("oensker_kick"):
        D["oensker_kick"]()
    D["log"].info("Kunde nr. %s stoppet: %s", cid, summary)
    return {"summary": summary, "removed": removed, "missing": missing}


@router.post("/{cid}/stop")
async def stop_post(cid: int, req: Request):
    b = await req.json()
    if not b.get("confirm"):
        raise HTTPException(400, "bekræft først")
    opts = _clean_stop(b)
    when = str(b.get("date") or "").strip()
    if when and when > today().isoformat():
        try:
            datetime.date.fromisoformat(when)
        except ValueError:
            raise HTTPException(400, "ugyldig dato")
        run("UPDATE k_customers SET stop_date=?, stop_plan=?, updated=? WHERE id=?", (when, json.dumps(opts, ensure_ascii=False), iso(), cid))
        beskeder.event(cid, "kunde", f"Stop planlagt til {when} – {REASONS[opts['reason']]}")
        return {"message": f"Stoppet er planlagt til {when}. Indtil da kører alt som før.", "plan": stop_plan(cid)}
    try:
        res = execute_stop(cid, opts)
    except RuntimeError as e:
        raise HTTPException(400, f"{e}. Intet er ændret.")
    return {"message": "Kunden er stoppet: " + res["summary"], "plan": stop_plan(cid)}


@router.delete("/{cid}/stop")
def stop_cancel(cid: int):
    c = _customer(cid)
    if c["stop_date"]:
        run("UPDATE k_customers SET stop_date=NULL, stop_plan='', updated=? WHERE id=?", (iso(), cid))
        beskeder.event(cid, "kunde", f"Planlagt stop ({c['stop_date']}) annulleret")
    return stop_plan(cid)


def due_stops():
    return rows("SELECT * FROM k_customers WHERE stop_date IS NOT NULL AND stop_date<=? AND status!='stoppet'", (today().isoformat(),))


@router.post("/{cid}/genaabn")
async def reopen(cid: int, req: Request):
    b = await req.json()
    c = _customer(cid)
    if c["status"] != "stoppet":
        raise HTTPException(400, "kunden er ikke stoppet")
    try:
        start = datetime.date.fromisoformat(str(b.get("date") or today().isoformat()))
    except ValueError:
        raise HTTPException(400, "ugyldig dato")
    shared, errs = [], []
    for a in _plex_accounts(cid):
        try:
            if share_for(a["plex_user_id"], a["names"]):
                shared.append(a["name"] + " (var allerede delt)")
                continue
            ident = next((n for n in a["names"] if n), "")
            if not ident:
                errs.append(f"{a['name']}: kender hverken brugernavn eller e-mail")
                continue
            share(ident)
            shared.append(a["name"])
        except RuntimeError as e:
            errs.append(f"{a['name']}: {e}")
    if errs and not shared:
        raise HTTPException(400, "Plex-delingen kunne ikke laves: " + "; ".join(errs) + ". Intet er ændret.")
    run("UPDATE k_customers SET status='aktiv', stopped_at=NULL, stop_reason='', stop_date=NULL, stop_plan='', updated=? WHERE id=?", (iso(), cid))
    _start_billing(cid, start)
    chid = _first_charge(cid) if start <= today() else None
    if b.get("iptv"):
        run("UPDATE k_iptv SET renew=1 WHERE customer_id=?", (cid,))
    msg = "Genåbnet: " + (", ".join(shared) + " delt igen" if shared else "ingen Plex-konto") + (f" – fejl: {'; '.join(errs)}" if errs else "") + \
          (f" · opkrævning lavet" if chid else f" · opkrævning fra {start.isoformat()}")
    beskeder.event(cid, "kunde", msg)
    if D.get("oensker_kick"):
        D["oensker_kick"]()
    return {"message": msg, "plan": stop_plan(cid)}


# ---------------------------------------------------------------- indstillinger, baggrund og overblik

@router.get("/state")
def state():
    s = settings()
    return {"settings": s, "referral_active": referral_active(s), "plex_ready": plex_ready(), "reasons": REASONS,
            "referrers": [{"id": c["id"], "name": c["name"]} for c in rows("SELECT id, name FROM k_customers WHERE kind='kunde' AND status='aktiv' ORDER BY name COLLATE NOCASE")]}


@router.put("/settings")
async def settings_put(req: Request):
    b = await req.json()
    s = settings()
    if "referral_on" in b:
        s["referral_on"] = bool(b["referral_on"])
    if "referral_until" in b:
        try:
            s["referral_until"] = datetime.date.fromisoformat(str(b["referral_until"])).isoformat()
        except ValueError:
            raise HTTPException(400, "skriv datoen som åååå-mm-dd")
    if "mail_domain" in b:
        v = str(b["mail_domain"] or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", v):
            raise HTTPException(400, "skriv domænet, fx stream365.vip")
        s["mail_domain"] = v
    if "freq" in b and b["freq"] in kunder.FREQ:
        s["freq"] = b["freq"]
    for k in ("trial_hour", "stop_hour"):
        if k in b:
            s[k] = max(0, min(int(_money(b[k])), 23))
    D["kv_set"](SETTINGS_KEY, s)
    return state()


def tick():
    """Kaldes hvert minut: henvisningsrabatter, planlagte stop (fra kl. 3) og prøveperioder, der udløber (besked på dagen)."""
    rewards()
    s = settings()
    h = now().hour
    if h >= int(s["stop_hour"]):
        for c in due_stops():
            try:
                opts = _clean_stop(json.loads(c["stop_plan"] or "{}"))
                res = execute_stop(c["id"], opts)
                D["telegram_rows"](f"🛑 {c['name']} er stoppet som planlagt: {res['summary']}.")
            except Exception as e:
                run("UPDATE k_customers SET stop_date=? WHERE id=?", ((today() + datetime.timedelta(days=1)).isoformat(), c["id"]))
                D["telegram_rows"](f"🚨 Planlagt stop af {c['name']} fejlede: {str(e)[:200]}. Fangarr prøver igen i morgen – eller stop kunden i hånden.")
    if h >= int(s["trial_hour"]):
        sent = D["kv_get"](TRIAL_KEY, {}) or {}
        for c in trial_due():
            if sent.get(str(c["id"])) == c["trial_end"]:
                continue
            sent[str(c["id"])] = c["trial_end"]
            D["kv_set"](TRIAL_KEY, sent)
            D["telegram_rows"](f"🧪 Prøveperioden for {c['name']} udløber i dag. Adgangen fortsætter, indtil du vælger.",
                               [[("Fortsæt som kunde", "trial_go", {"id": c["id"]}), ("Stop", "trial_stop", {"id": c["id"]}),
                                 ("+3 dage", "trial_more", {"id": c["id"]})]])


def brief():
    try:
        return {"trial": [{"id": c["id"], "name": c["name"], "trial_end": c["trial_end"]} for c in trial_due()],
                "stops": [{"id": c["id"], "name": c["name"], "stop_date": c["stop_date"]} for c in
                          rows("SELECT id, name, stop_date FROM k_customers WHERE stop_date IS NOT NULL AND status!='stoppet' ORDER BY stop_date")]}
    except Exception:
        return {"trial": [], "stops": []}
