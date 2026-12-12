"""Buddy – 3.60.0: hvad en profil må, admin-koden og ønsker til godkendelse (Jesper 12. dec. 2026).

Regler:
- Admin (kontoens første profil, `master`) må altid det hele. Andre profiler har tre ting, admin vælger:
  `maa_bruge` (0 = må ikke ønske, 1 = må ønske, 2 = må ønske, når admin har godkendt), `maa_koebe` (må købe point) og `loft` (point pr. måned).
- Admin-koden er fire cifre og gælder hele kontoen. Den gemmes kun som hash (PBKDF2 med salt). Fem forkerte forsøg låser i 15 minutter.
- Når koden er sat, kræver alt, der hører admin til, et bevis på, at koden er tastet: admin-profilen selv, "Hele familien",
  et kald uden profil, og at oprette, rette eller slette profiler. Beviset er en underskrevet tekst, som guiden husker på den enhed,
  hvor koden blev tastet – men kun så længe admin-profilen er valgt dér (3.60.1: guiden glemmer beviset, når der skiftes til en anden profil,
  så koden kræves, hver gang nogen skifter til admin). Skiftes koden, gælder gamle beviser ikke mere.
- 3.60.1: admin kan også sætte en kode på hver af de andre profiler. Den virker på samme måde: profilen kan kun vælges – og kun ønske og købe –
  når dens kode er tastet på enheden. Glemmes den, vælger admin en ny under Ret profiler.
- En profil kan kun få begrænsninger, når kontoen har en kode – ellers kunne enhver bare vælge admin-profilen.
- Uden Buddy på kontoen, eller uden profiler, gælder ingen af reglerne: kontoen må det samme som før.
- Hvilken profil der er valgt, huskes i kundens browser. Derfor håndhæves alt her, ved hvert ønske og hvert køb.
"""
import datetime
import hashlib
import hmac
import json
import secrets
import time

from . import guide, profil

D = {}
BEVIS_DAGE = 30
FORSOEG, LAAS_MIN = 5, 15
FARVER = ("#58D9AE", "#F2B84B", "#F7D58A", "#F7C35F", "#6FB7FF", "#FF8A80", "#C7A6FF", "#8EE3F5")
FULD = {"master": True, "oensk": 1, "koeb": True, "loft": None, "brugt": 0, "pid": None, "laast": False}


def _rows(sql, args=()):
    con = D["db"]()
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()


def _run(sql, args=()):
    con = D["db"]()
    try:
        with con:
            return con.execute(sql, args).lastrowid
    finally:
        con.close()


def _now():
    return (D.get("nu") or datetime.datetime.now)()


def _iso():
    return _now().isoformat(timespec="seconds")


def _uid(uid):
    try:
        return int(uid)
    except (TypeError, ValueError):
        return 0


def init():
    _run("CREATE TABLE IF NOT EXISTS b_pin (uid INTEGER PRIMARY KEY, salt TEXT, hash TEXT, sat TEXT, fejl INTEGER DEFAULT 0, laast_til TEXT)")
    _run("CREATE TABLE IF NOT EXISTS b_kv (k TEXT PRIMARY KEY, v TEXT)")
    _run("CREATE TABLE IF NOT EXISTS b_godk (id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, pid INTEGER, type TEXT, tmdb INTEGER, seasons TEXT, title TEXT,"
         " points INTEGER, created TEXT, status TEXT DEFAULT 'venter', afgjort TEXT, request_id INTEGER)")
    _run("CREATE INDEX IF NOT EXISTS b_godk_u ON b_godk (uid, status)")
    cols = {r["name"] for r in _rows("PRAGMA table_info(b_profile)")}
    if cols and "farve" not in cols:
        _run("ALTER TABLE b_profile ADD COLUMN farve TEXT")
    for col in ("pin_salt TEXT", "pin_hash TEXT", "pin_fejl INTEGER DEFAULT 0", "pin_laast TEXT"):      # 3.60.1: kode på en almindelig profil
        if cols and col.split()[0] not in cols:
            _run(f"ALTER TABLE b_profile ADD COLUMN {col}")
    if cols and "ret_v" not in cols:
        # profiler fra før 3.60.0 kunne det hele – det skal de blive ved med, til admin vælger noget andet
        _run("ALTER TABLE b_profile ADD COLUMN ret_v INTEGER DEFAULT 1")
        _run("UPDATE b_profile SET maa_bruge=1, maa_koebe=1")
    try:
        if "profil" not in {r["name"] for r in _rows("PRAGMA table_info(p_ledger)")}:
            _run("ALTER TABLE p_ledger ADD COLUMN profil INTEGER")
    except Exception:      # pointtabellen findes ikke endnu (oprettes af point.init) – kolonnen kommer ved næste opstart
        pass


# ---------------------------------------------------------------- admin-koden

def _hemmelighed():
    r = _rows("SELECT v FROM b_kv WHERE k='bevis'")
    if r:
        return r[0]["v"]
    v = secrets.token_hex(32)
    _run("INSERT OR IGNORE INTO b_kv (k, v) VALUES ('bevis', ?)", (v,))
    return _rows("SELECT v FROM b_kv WHERE k='bevis'")[0]["v"]


def _pin(uid):
    r = _rows("SELECT * FROM b_pin WHERE uid=?", (_uid(uid),))
    return r[0] if r and r[0]["hash"] else None


def har_kode(uid):
    return _pin(uid) is not None


def _hash(kode, salt):
    return hashlib.pbkdf2_hmac("sha256", str(kode).encode(), bytes.fromhex(salt), 200_000).hex()


def _underskrift(uid, udloeb, salt):
    return hmac.new(_hemmelighed().encode(), f"{_uid(uid)}:{udloeb}:{salt}".encode(), hashlib.sha256).hexdigest()[:40]


def bevis(uid):
    """Beviset på, at koden er tastet på denne enhed. Bundet til kontoen og til den kode, der gælder nu."""
    p = _pin(uid)
    if not p:
        return ""
    udloeb = int(time.time()) + BEVIS_DAGE * 86400
    return f"{udloeb}.{_underskrift(uid, udloeb, p['salt'])}"


def bevis_ok(uid, tekst):
    p = _pin(uid)
    if not p or not isinstance(tekst, str) or "." not in tekst or len(tekst) > 80:
        return False
    udloeb, _, sig = tekst.partition(".")
    if not udloeb.isdigit() or int(udloeb) < time.time():
        return False
    return hmac.compare_digest(sig, _underskrift(uid, int(udloeb), p["salt"]))


def er_admin(uid, tekst):
    """True, når kontoen ikke har nogen kode, eller koden er tastet på denne enhed."""
    return not har_kode(uid) or bevis_ok(uid, tekst)


def _gyldig_kode(kode):
    return isinstance(kode, str) and len(kode) == 4 and kode.isdigit()


def saet_kode(uid, ny, tekst=None):
    """Vælg eller skift koden. Findes der en kode, skal den være tastet på enheden først."""
    uid = _uid(uid)
    if not _gyldig_kode(ny):
        return {"fejl": "Koden skal være fire tal."}
    if har_kode(uid) and not bevis_ok(uid, tekst):
        return {"fejl": "Skriv den nuværende kode først.", "laast": True}
    salt = secrets.token_hex(16)
    _run("INSERT OR REPLACE INTO b_pin (uid, salt, hash, sat, fejl, laast_til) VALUES (?,?,?,?,0,NULL)", (uid, salt, _hash(ny, salt), _iso()))
    return {"adm": bevis(uid)}


def tjek_kode(uid, kode):
    uid = _uid(uid)
    p = _pin(uid)
    if not p:
        return {"fejl": "Der er ikke valgt en kode."}
    if p["laast_til"] and p["laast_til"] > _iso():
        return {"fejl": "For mange forkerte forsøg. Prøv igen om et kvarter.", "laast": True}
    if _gyldig_kode(kode) and hmac.compare_digest(_hash(kode, p["salt"]), p["hash"]):
        _run("UPDATE b_pin SET fejl=0, laast_til=NULL WHERE uid=?", (uid,))
        return {"adm": bevis(uid)}
    fejl = (p["fejl"] or 0) + 1
    if fejl >= FORSOEG:
        _run("UPDATE b_pin SET fejl=0, laast_til=? WHERE uid=?", ((_now() + datetime.timedelta(minutes=LAAS_MIN)).isoformat(timespec="seconds"), uid))
        return {"fejl": "For mange forkerte forsøg. Prøv igen om et kvarter.", "laast": True}
    _run("UPDATE b_pin SET fejl=? WHERE uid=?", (fejl, uid))
    return {"fejl": "Koden passer ikke. Prøv igen.", "laast": True}


# ---------------------------------------------------------------- 3.60.1: kode på en almindelig profil

def _prof(uid, pid):
    try:
        r = _rows("SELECT id, master, pin_salt, pin_hash, pin_fejl, pin_laast FROM b_profile WHERE id=? AND plex_user_id=? AND status='aktiv'", (int(pid), _uid(uid)))
    except (TypeError, ValueError):
        return None
    return r[0] if r else None


def _p_underskrift(uid, pid, udloeb, salt):
    return hmac.new(_hemmelighed().encode(), f"p:{_uid(uid)}:{int(pid)}:{udloeb}:{salt}".encode(), hashlib.sha256).hexdigest()[:40]


def pbevis(uid, pid):
    p = _prof(uid, pid)
    if not p or not p["pin_hash"]:
        return ""
    udloeb = int(time.time()) + BEVIS_DAGE * 86400
    return f"{udloeb}.{_p_underskrift(uid, pid, udloeb, p['pin_salt'])}"


def pbevis_ok(uid, pid, tekst):
    p = _prof(uid, pid)
    if not p or not p["pin_hash"] or not isinstance(tekst, str) or "." not in tekst or len(tekst) > 80:
        return False
    udloeb, _, sig = tekst.partition(".")
    if not udloeb.isdigit() or int(udloeb) < time.time():
        return False
    return hmac.compare_digest(sig, _p_underskrift(uid, pid, int(udloeb), p["pin_salt"]))


def saet_profilkode(uid, pid, ny):
    """Admin vælger, skifter eller fjerner (ny = "") koden på en profil. Kaldes kun, når er_admin() er sand."""
    p = _prof(uid, pid)
    if not p or p["master"]:
        return {"fejl": "Profilen findes ikke." if not p else "Admin-profilen bruger admin-koden."}
    if ny in (None, ""):
        _run("UPDATE b_profile SET pin_salt=NULL, pin_hash=NULL, pin_fejl=0, pin_laast=NULL WHERE id=?", (p["id"],))
        return {"id": p["id"]}
    if not _gyldig_kode(ny):
        return {"fejl": "Koden skal være fire tal."}
    salt = secrets.token_hex(16)
    _run("UPDATE b_profile SET pin_salt=?, pin_hash=?, pin_fejl=0, pin_laast=NULL WHERE id=?", (salt, _hash(ny, salt), p["id"]))
    return {"id": p["id"]}


def tjek_profilkode(uid, pid, kode):
    p = _prof(uid, pid)
    if not p or not p["pin_hash"]:
        return {"fejl": "Profilen har ingen kode."}
    if p["pin_laast"] and p["pin_laast"] > _iso():
        return {"fejl": "For mange forkerte forsøg. Prøv igen om et kvarter.", "laast": True}
    if _gyldig_kode(kode) and hmac.compare_digest(_hash(kode, p["pin_salt"]), p["pin_hash"]):
        _run("UPDATE b_profile SET pin_fejl=0, pin_laast=NULL WHERE id=?", (p["id"],))
        return {"pbevis": pbevis(uid, pid), "pid": p["id"]}
    fejl = (p["pin_fejl"] or 0) + 1
    if fejl >= FORSOEG:
        _run("UPDATE b_profile SET pin_fejl=0, pin_laast=? WHERE id=?", ((_now() + datetime.timedelta(minutes=LAAS_MIN)).isoformat(timespec="seconds"), p["id"]))
        return {"fejl": "For mange forkerte forsøg. Prøv igen om et kvarter.", "laast": True}
    _run("UPDATE b_profile SET pin_fejl=? WHERE id=?", (fejl, p["id"]))
    return {"fejl": "Koden passer ikke. Prøv igen.", "laast": True}


def nulstil_kode(uid):
    """Fangarr (bag Authelia): kunden har glemt koden. Alle beviser bliver ugyldige; rettighederne bliver stående."""
    _run("DELETE FROM b_pin WHERE uid=?", (_uid(uid),))


def konti_med_kode():
    return [r["uid"] for r in _rows("SELECT uid FROM b_pin WHERE hash IS NOT NULL")]


def venter_alle():
    return {str(r["uid"]): r["n"] for r in _rows("SELECT uid, COUNT(*) n FROM b_godk WHERE status='venter' GROUP BY uid")}


def ryd_konto(uid):
    """Testværktøjet "start forfra" og en konto uden profiler: koden og ventende ønsker forsvinder med profilerne."""
    _run("DELETE FROM b_pin WHERE uid=?", (_uid(uid),))
    _run("DELETE FROM b_godk WHERE uid=?", (_uid(uid),))


def ryd_profil(pid):
    _run("UPDATE b_godk SET status='fortrudt', afgjort=? WHERE pid=? AND status='venter'", (_iso(), int(pid)))


# ---------------------------------------------------------------- hvad profilen må

def _profiler(uid):
    return _rows("SELECT id, navn, master, maa_bruge, maa_koebe, loft, farve, pin_hash FROM b_profile WHERE plex_user_id=? AND status='aktiv' ORDER BY id", (_uid(uid),))


def brugt(pid):
    """Point, profilen har brugt på ønsker i denne kalendermåned (fortrudte tæller ikke)."""
    if not pid:
        return 0
    start = _now().replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat(timespec="seconds")
    try:
        r = _rows("SELECT COALESCE(SUM(-delta),0) n FROM p_ledger WHERE profil=? AND kind='brug' AND undone=0 AND created>=?", (int(pid), start))
    except Exception:
        return 0
    return max(0, int(r[0]["n"] or 0))


def for_profil(r):
    """Det, guiden må vide om en profils rettigheder."""
    if r["master"]:
        return {"oensk": 1, "koeb": True, "loft": None}
    return {"oensk": int(r["maa_bruge"] or 0), "koeb": bool(r["maa_koebe"]), "loft": r["loft"]}


def maa(uid, pid, tekst=None):
    """Hvad må den, der spørger? Bruges ved hvert ønske og hvert køb."""
    if not guide.er_til(uid):
        return dict(FULD)
    alle = _profiler(uid)
    if not alle:
        return dict(FULD)
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        pid = None
    p = next((r for r in alle if r["id"] == pid), None)
    if p is None or p["master"]:           # admin, "Hele familien" (0) eller et kald uden profil: det er admins rettigheder
        if har_kode(uid) and not bevis_ok(uid, tekst):
            return {"master": False, "oensk": 0, "koeb": False, "loft": None, "brugt": 0, "pid": pid, "laast": True}
        return dict(FULD, pid=p["id"] if p else None)
    if p["pin_hash"] and not pbevis_ok(uid, p["id"], tekst):          # 3.60.1: profilen har sin egen kode, og den er ikke tastet på enheden
        return {"master": False, "oensk": 0, "koeb": False, "loft": None, "brugt": 0, "pid": p["id"], "laast": True, "pkode": True}
    return {"master": False, "oensk": int(p["maa_bruge"] or 0), "koeb": bool(p["maa_koebe"]), "loft": p["loft"], "brugt": brugt(p["id"]),
            "pid": p["id"], "navn": p["navn"], "laast": False}


def saet(uid, pid, oensk, koeb, loft, farve=None):
    """Admin retter en profils rettigheder. Kaldes kun, når er_admin() er sand."""
    uid = _uid(uid)
    p = next((r for r in _profiler(uid) if r["id"] == pid), None)
    if p is None:
        return {"fejl": "Profilen findes ikke."}
    if farve is not None and farve in FARVER:
        _run("UPDATE b_profile SET farve=? WHERE id=?", (farve, pid))
    if p["master"]:
        return {"id": pid}                 # admin må altid det hele
    try:
        oensk = int(oensk or 0)
        loft = None if loft in (None, "", 0, "0") else int(loft)
    except (TypeError, ValueError):
        return {"fejl": "Loftet skal være et tal."}
    if oensk not in (0, 1, 2) or (loft is not None and not 1 <= loft <= 100_000):
        return {"fejl": "Vælg, hvad profilen må."}
    koeb = bool(koeb) and oensk != 0       # kan man ikke ønske, er der ikke noget at købe point til
    if (oensk != 1 or not koeb or loft is not None) and not har_kode(uid):
        return {"fejl": "Vælg først en admin-kode, så begrænsningen ikke kan omgås.", "kraever_kode": True}
    _run("UPDATE b_profile SET maa_bruge=?, maa_koebe=?, loft=?, rettet=? WHERE id=? AND plex_user_id=?", (oensk, 1 if koeb else 0, loft, _iso(), pid, uid))
    return {"id": pid}


def maerk_oenske(request_id, pid):
    """Pointene for ønsket bogføres på profilen, så loftet kan regnes."""
    if not pid or not request_id:
        return
    try:
        _run("UPDATE p_ledger SET profil=? WHERE request_id=? AND kind IN ('brug','enkeltkoeb') AND profil IS NULL", (int(pid), request_id))
    except Exception:
        pass


def maerk_koeb(customer_id, pid, antal=1):
    if not pid:
        return
    try:
        _run("UPDATE p_ledger SET profil=? WHERE id IN (SELECT id FROM p_ledger WHERE customer_id=? AND kind='koeb' AND profil IS NULL ORDER BY id DESC LIMIT ?)",
             (int(pid), customer_id, int(antal)))
    except Exception:
        pass


# ---------------------------------------------------------------- ønsker til godkendelse

def venter_antal(uid):
    return _rows("SELECT COUNT(*) n FROM b_godk WHERE uid=? AND status='venter'", (_uid(uid),))[0]["n"]


def venter_paa(uid, typ, tmdb):
    return bool(_rows("SELECT 1 x FROM b_godk WHERE uid=? AND type=? AND tmdb=? AND status='venter'", (_uid(uid), typ, int(tmdb))))


def anmod(uid, pid, typ, tmdb, seasons, title, points):
    return _run("INSERT INTO b_godk (uid, pid, type, tmdb, seasons, title, points, created) VALUES (?,?,?,?,?,?,?,?)",
                (_uid(uid), int(pid), typ, int(tmdb), json.dumps(seasons or []), str(title)[:200], points, _iso()))


def hent(uid, gid):
    r = _rows("SELECT * FROM b_godk WHERE id=? AND uid=?", (int(gid), _uid(uid)))
    if not r:
        return None
    r[0]["seasons"] = json.loads(r[0]["seasons"] or "[]")
    return r[0]


def afgoer(gid, status, request_id=None):
    _run("UPDATE b_godk SET status=?, afgjort=?, request_id=? WHERE id=? AND status='venter'", (status, _iso(), request_id, int(gid)))


def _navne(uid):
    return {r["id"]: r["navn"] for r in _rows("SELECT id, navn FROM b_profile WHERE plex_user_id=?", (_uid(uid),))}


def _ud(r, navne):
    return {"id": r["id"], "pid": r["pid"], "navn": navne.get(r["pid"]) or "En profil", "type": r["type"], "tmdb": r["tmdb"], "title": r["title"],
            "points": r["points"], "at": r["created"], "status": r["status"]}


def liste(uid, pid=None, admin=False):
    """Admin ser alt, der venter, og det seneste fra profilerne. En anden profil ser kun sine egne ventende ønsker."""
    uid = _uid(uid)
    navne = _navne(uid)
    if not admin:
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            return {"venter": [], "seneste": []}
        return {"venter": [_ud(r, navne) for r in _rows("SELECT * FROM b_godk WHERE uid=? AND pid=? AND status='venter' ORDER BY id DESC LIMIT 20", (uid, pid))], "seneste": []}
    ud = {"venter": [_ud(r, navne) for r in _rows("SELECT * FROM b_godk WHERE uid=? AND status='venter' ORDER BY id LIMIT 40", (uid,))], "seneste": []}
    try:
        graense = (_now() - datetime.timedelta(days=30)).isoformat(timespec="seconds")
        for r in _rows("SELECT profil, delta, kind, text, amount, created FROM p_ledger WHERE plex_user_id=? AND profil IS NOT NULL AND undone=0 AND created>=?"
                       " AND kind IN ('brug','koeb','enkeltkoeb') ORDER BY id DESC LIMIT 20", (uid, graense)):
            ud["seneste"].append({"navn": navne.get(r["profil"]) or "En profil", "hvad": "købte point" if r["kind"] == "koeb" else "ønskede", "tekst": r["text"] or "",
                                  "points": abs(int(r["delta"] or 0)), "kr": float(r["amount"] or 0), "at": r["created"]})
    except Exception:
        pass
    return ud
