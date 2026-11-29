"""Fra guiden – henvisninger, fejl og ønsker til abonnementet fra Min konto (Fangarr 2.7.0).

Kunden sender tre slags beskeder fra Min konto i guiden (guide.stream365.vip):
- **Henvis en ven:** vennens navn, hvor vi kan kontakte vedkommende (Facebook/Messenger-link, telefon til SMS eller
  Telegram) og en besked. Kunden skal sætte flueben i "Min ven ved, at I skriver". Kontakten gemmes som et link,
  så Jesper kan trykke på det: Facebook-linket som det er, telefon som et sms:-link (åbner en SMS – ringer ikke op),
  Telegram som t.me-link.
- **Meld en fejl:** hvad der driller (Plex, IPTV, Seerr, en bestemt titel, andet), hvilken enhed og en beskrivelse.
  Knappen Fejlsøg åbner Fangarrs fejlsøgning af kunden med titlen udfyldt.
- **Ønske til abonnementet:** stop IPTV, tilføj IPTV, sæt på pause, skift hvor tit kunden betaler, eller andet.
  Der ændres intet af sig selv – Jesper retter kundekortet og markerer ønsket Udført eller Afvist.

Alt lander under Kunder › Fra guiden og på kundens tidslinje. Nye beskeder står under Kræver din handling og giver én
besked i Stream365 Drift med kundens navn og hvad det drejer sig om – aldrig telefonnumre, links eller kundens tekst.
Kunden ser status (og Jespers korte svar) i Min konto.

Guiden kalder /api/konto/send/<ven|fejl|aendring> inde i Docker-netværket med NYT_TOKEN (samme som "Få flere ønsker").
Højst 5 af hver slags pr. kunde pr. døgn.
"""
import datetime
import json
import re

from fastapi import APIRouter, HTTPException, Request

from . import beskeder, kob, kunder, nykunde

router = APIRouter(prefix="/api/konto")      # til guiden (med nøglen)
admin = APIRouter(prefix="/api/fraguiden")   # til Fangarr (bag Authelia)
D = {}   # udfyldes af main.py: telegram, log
PER_DAY = 5
SHOW_DAYS = 120          # så længe vises kundens egne beskeder i Min konto

KINDS = {"ven": "Henvisning", "fejl": "Fejl", "aendring": "Ønske til abonnementet"}
STATUS = {   # status: (tekst i Fangarr, tekst til kunden)
    "ven": {"ny": ("Ny", "Sendt"), "kontaktet": ("Kontaktet", "Vi har skrevet"), "kunde": ("Blev kunde", "Blev kunde ✓"),
            "nej": ("Blev ikke kunde", "Blev ikke kunde")},
    "fejl": {"ny": ("Ny", "Modtaget"), "loest": ("Løst", "Løst ✓")},
    "aendring": {"ny": ("Ny", "Modtaget"), "udfoert": ("Udført", "Udført ✓"), "afvist": ("Afvist", "Ikke muligt")},
}
METHODS = {"fb": "Facebook", "sms": "SMS", "tg": "Telegram"}
FEJL_WHAT = {"plex": "Plex", "iptv": "IPTV", "seerr": "Ønsker i guiden", "titel": "En bestemt film eller serie", "andet": "Andet"}
FEJL_DEVICE = {"tv": "Tv", "mobil": "Mobil eller tablet", "computer": "Computer", "andet": "Andet"}
AENDR = {"stop_iptv": "Stop IPTV", "add_iptv": "Tilføj IPTV", "pause": "Sæt abonnementet på pause",
         "freq": "Skift hvor tit jeg betaler", "andet": "Andet"}

FB_RE = re.compile(r"^(?:https?://)?(?:(?:www|m|web|mbasic)\.)?(facebook\.com|fb\.com|m\.me|messenger\.com)/(\S+)$", re.I)
TG_RE = re.compile(r"^(?:@|(?:https?://)?(?:t\.me|telegram\.me)/)?([A-Za-z][A-Za-z0-9_]{4,31})$")


def setup(**deps):
    D.update(deps)


def init():
    kunder.run("CREATE TABLE IF NOT EXISTS g_msg (id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT, kind TEXT, customer_id INTEGER,"
               " plex_user_id INTEGER, data TEXT, status TEXT DEFAULT 'ny', handled_at TEXT, reply TEXT DEFAULT '', new_cid INTEGER)")


def _now():
    return kunder.now()


# ---------------------------------------------------------------- kontaktlinks

def contact(method, value):
    """(link, visning) – eller ValueError med en tekst til kunden."""
    v = str(value or "").strip()
    if method == "fb":
        m = FB_RE.match(v)
        if not m:
            raise ValueError("Indsæt linket til din vens Facebook- eller Messenger-profil (det starter med facebook.com/ eller m.me/).")
        host, rest = m.group(1).lower(), m.group(2)
        return f"https://{'www.facebook.com' if host in ('facebook.com', 'fb.com') else host}/{rest}", f"{host}/{rest}"
    if method == "sms":
        d = re.sub(r"[\s\-().]", "", v)
        if d.startswith("0045"):
            d = "+45" + d[4:]
        if re.fullmatch(r"\d{8}", d):
            d = "+45" + d
        if not re.fullmatch(r"\+\d{8,15}", d):
            raise ValueError("Skriv et telefonnummer, fx 12 34 56 78 eller +46 70 123 45 67.")
        show = d[3:] if d.startswith("+45") else d
        if d.startswith("+45"):
            show = " ".join(show[i:i + 2] for i in range(0, 8, 2))
        return f"sms:{d}", show
    if method == "tg":
        m = TG_RE.match(v)
        if not m:
            raise ValueError("Skriv din vens brugernavn på Telegram, fx @brugernavn (mindst 5 tegn).")
        return f"https://t.me/{m.group(1)}", "@" + m.group(1)
    raise ValueError("Vælg, hvordan vi kan kontakte din ven.")


# ---------------------------------------------------------------- fra guiden (med nøglen)

def _text(v, n):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def _count_today(cid, kind):
    since = kunder.iso(_now() - datetime.timedelta(days=1))
    return kunder.one("SELECT COUNT(*) n FROM g_msg WHERE customer_id=? AND kind=? AND created>?", (cid, kind, since))["n"]


def _has_iptv(cid):
    return bool(kunder.one("SELECT 1 x FROM k_services WHERE customer_id=? AND service='iptv' AND active=1", (cid,)))


def _build(kind, c, b):
    """Kundens felter → (data, kort tekst til Telegram og tidslinjen). ValueError ved fejl i felterne."""
    if kind == "ven":
        if not nykunde.referral_active():
            raise ValueError("Henvisning er ikke åben lige nu. Skriv til os i stedet.")
        name = _text(b.get("name"), 60)
        if len(name) < 2:
            raise ValueError("Skriv din vens navn.")
        if b.get("consent") is not True:
            raise ValueError("Sæt flueben ved \"Min ven ved, at I skriver\", før du sender.")
        method = b.get("method")
        link, show = contact(method, b.get("value"))
        return {"name": name, "method": method, "link": link, "show": show, "note": _text(b.get("note"), 300)}, f"henviste {name}"
    if kind == "fejl":
        what, dev = b.get("what"), b.get("device")
        if what not in FEJL_WHAT:
            raise ValueError("Vælg, hvad der driller.")
        if dev not in FEJL_DEVICE:
            raise ValueError("Vælg, hvad du ser på.")
        title, text = _text(b.get("title"), 100), _text(b.get("text"), 500)
        if what == "titel" and not title:
            raise ValueError("Skriv titlen på filmen eller serien.")
        if len(text) < 5:
            raise ValueError("Beskriv kort, hvad der sker.")
        return {"what": what, "device": dev, "title": title, "text": text}, f"meldte en fejl: {FEJL_WHAT[what]} på {FEJL_DEVICE[dev].lower()}"
    if kind == "aendring":
        ch = b.get("choice")
        if ch not in AENDR:
            raise ValueError("Vælg, hvad du ønsker.")
        if ch == "stop_iptv" and not _has_iptv(c["id"]):
            raise ValueError("Du har ikke IPTV.")
        if ch == "add_iptv" and _has_iptv(c["id"]):
            raise ValueError("Du har allerede IPTV.")
        freq = b.get("freq") if ch == "freq" else None
        if ch == "freq" and (freq not in kunder.FREQ or freq == c["freq"]):
            raise ValueError("Vælg, hvor tit du vil betale.")
        text = _text(b.get("text"), 300)
        if ch == "andet" and len(text) < 5:
            raise ValueError("Skriv, hvad du ønsker.")
        if kunder.one("SELECT 1 x FROM g_msg WHERE customer_id=? AND kind='aendring' AND status='ny' AND json_extract(data,'$.choice')=?", (c["id"], ch)) and ch != "andet":
            raise ValueError("Vi har allerede dit ønske og vender tilbage.")
        label = AENDR[ch] + (f": {kunder.FREQ_DA[freq].lower()}" if freq else "")
        return {"choice": ch, "freq": freq, "text": text, "label": label}, f"ønskede: {label}"
    raise ValueError("Ugyldig forespørgsel.")


@router.post("/send/{kind}")
async def send(kind: str, req: Request):
    kob._check(req)
    if kind not in KINDS:
        raise HTTPException(404, "Not Found")
    b = await req.json()
    c, acc = kob._who(b.get("uid"))
    if not c or not acc:
        raise HTTPException(404, "Vi kan ikke finde din konto. Skriv til os.")
    if not kob._rate_ok(f"send:{acc['plex_user_id']}", n=6, secs=600) or _count_today(c["id"], kind) >= PER_DAY:
        raise HTTPException(429, "Du har sendt mange på kort tid. Prøv igen i morgen, eller skriv til os.")
    try:
        data, short = _build(kind, c, b)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    mid = kunder.run("INSERT INTO g_msg (created, kind, customer_id, plex_user_id, data, status) VALUES (?,?,?,?,?, 'ny')",
                     (kunder.iso(_now()), kind, c["id"], acc["plex_user_id"], json.dumps(data, ensure_ascii=False)))
    beskeder.event(c["id"], "guide", f"Fra guiden: {short}" + (f" – \"{data.get('text') or data.get('note')}\"" if data.get("text") or data.get("note") else ""))
    icon = {"ven": "🤝", "fejl": "🛠", "aendring": "📝"}[kind]
    tg = {"ven": f"{icon} Ny henvisning fra {c['name']}: {data.get('name', '')}",
          "fejl": f"{icon} Fejl fra guiden: {c['name']} – {FEJL_WHAT.get(data.get('what'), '')} ({FEJL_DEVICE.get(data.get('device'), '').lower()})",
          "aendring": f"{icon} Ønske fra guiden: {c['name']} – {data.get('label', '')}"}[kind]
    if D.get("telegram"):
        try:
            D["telegram"](tg + "\nSe Fangarr › Kunder › Fra guiden.")
        except Exception:
            pass
    if D.get("log"):
        D["log"].info("Fra guiden: %s – %s (nr. %s)", c["name"], KINDS[kind], mid)
    return {"ok": True, "id": mid, "items": mine(c["id"])}


def mine(cid):
    """Kundens egne beskeder til Min konto (uden links og telefonnumre)."""
    since = kunder.iso(_now() - datetime.timedelta(days=SHOW_DAYS))
    out = {"ven": [], "fejl": [], "aendring": []}
    for r in kunder.rows("SELECT * FROM g_msg WHERE customer_id=? AND (status='ny' OR created>?) ORDER BY id DESC LIMIT 30", (cid, since)):
        d = json.loads(r["data"] or "{}")
        st = STATUS[r["kind"]].get(r["status"], ("", r["status"]))[1]
        title = {"ven": d.get("name", ""), "fejl": d.get("title") or FEJL_WHAT.get(d.get("what"), ""), "aendring": d.get("label", "")}[r["kind"]]
        out[r["kind"]].append({"title": title, "date": r["created"][:10], "status": st,
                               "done": r["status"] != "ny", "reply": r["reply"] or ""})
    for k in out:
        out[k] = out[k][:5]
    return out


def options(c):
    """Valg til Min konto."""
    has = _has_iptv(c["id"])
    return {"referral": nykunde.referral_active(),
            "fejl_what": [[k, v] for k, v in FEJL_WHAT.items() if k != "iptv" or has],
            "fejl_device": [[k, v] for k, v in FEJL_DEVICE.items()],
            "aendring": [[k, v] for k, v in AENDR.items() if not ((k == "stop_iptv" and not has) or (k == "add_iptv" and has))],
            "freq": [[k, v] for k, v in kunder.FREQ_DA.items() if k != c["freq"]],
            "methods": [[k, v] for k, v in METHODS.items()]}


# ---------------------------------------------------------------- i Fangarr

def _item(r):
    d = json.loads(r["data"] or "{}")
    st = STATUS.get(r["kind"], {})
    return {"id": r["id"], "kind": r["kind"], "kind_da": KINDS.get(r["kind"], r["kind"]), "created": r["created"],
            "customer_id": r["customer_id"], "customer": r.get("cname") or "(slettet kunde)", "status": r["status"],
            "status_da": st.get(r["status"], (r["status"],))[0], "statuses": [[k, v[0]] for k, v in st.items()],
            "handled_at": r["handled_at"], "reply": r["reply"] or "", "new_cid": r["new_cid"], "data": d,
            "method_da": METHODS.get(d.get("method"), ""), "what_da": FEJL_WHAT.get(d.get("what"), ""),
            "device_da": FEJL_DEVICE.get(d.get("device"), "")}


@admin.get("")
def list_items(vis: str = "aabne", kind: str = ""):
    sql = "SELECT g.*, c.name cname FROM g_msg g LEFT JOIN k_customers c ON c.id=g.customer_id"
    where, args = [], []
    if vis == "aabne":
        where.append("g.status='ny'")
    if kind in KINDS:
        where.append("g.kind=?")
        args.append(kind)
    sql += (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY g.status='ny' DESC, g.id DESC LIMIT 300"
    items = [_item(r) for r in kunder.rows(sql, tuple(args))]
    counts = {k: kunder.one("SELECT COUNT(*) n FROM g_msg WHERE status='ny' AND kind=?", (k,))["n"] for k in KINDS}
    return {"items": items, "new": counts, "referral": nykunde.referral_active()}


@admin.post("/{mid}")
async def update(mid: int, req: Request):
    b = await req.json()
    r = kunder.one("SELECT g.*, c.name cname FROM g_msg g LEFT JOIN k_customers c ON c.id=g.customer_id WHERE g.id=?", (mid,))
    if not r:
        raise HTTPException(404, "findes ikke")
    status = b.get("status", r["status"])
    if status not in STATUS[r["kind"]]:
        raise HTTPException(400, "ugyldig status")
    reply = _text(b.get("reply", r["reply"]), 300)
    new_cid = b.get("new_cid", r["new_cid"])
    kunder.run("UPDATE g_msg SET status=?, reply=?, new_cid=?, handled_at=? WHERE id=?",
               (status, reply, new_cid, None if status == "ny" else kunder.iso(_now()), mid))
    if status != r["status"]:
        d = json.loads(r["data"] or "{}")
        what = {"ven": f"henvisningen af {d.get('name', '')}", "fejl": "fejlen", "aendring": f"ønsket \"{d.get('label', '')}\""}[r["kind"]]
        beskeder.event(r["customer_id"], "guide", f"Fra guiden: {what} markeret {STATUS[r['kind']][status][0].lower()}" + (f" – svar: \"{reply}\"" if reply else ""))
    return _item(kunder.one("SELECT g.*, c.name cname FROM g_msg g LEFT JOIN k_customers c ON c.id=g.customer_id WHERE g.id=?", (mid,)))


def brief():
    try:
        return {k: kunder.one("SELECT COUNT(*) n FROM g_msg WHERE status='ny' AND kind=?", (k,))["n"] for k in KINDS}
    except Exception:
        return {}
