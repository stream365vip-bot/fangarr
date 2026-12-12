"""Buddy – trin C1a (Fangarr 3.25.0): profiler og "Hvem ser?".

Regler (Jesper, 5. dec. 2026 – claude/buddy-trin-c-byggeplan.md):
- Profiler findes kun i guiden. Plex og Tautulli kender kun kontoen.
- Højst MAX personlige profiler pr. konto. Fællesprofilen "Hele familien" findes altid, tæller ikke med og gemmes ikke – den har nummer 0.
- Der kan kun oprettes voksne profiler (aldersgrænserne er ikke bygget).
- 3.60.0: admin vælger pr. profil, om den må ønske (nej / ja / ja, når admin har godkendt), om den må købe point, og et loft pr. måned.
  Admin-koden, rettighederne og godkendelserne ligger i ret.py. Har kontoen en kode, kan kun admin oprette, rette og slette profiler.
- Hvilken profil der er valgt, huskes i kundens browser – ikke her. Hvert kald, der nævner en profil, kontrolleres mod den konto,
  der er logget ind: en konto kan aldrig læse eller ændre en anden kontos profil ved at ændre et nummer.
- Kun konti, hvor Buddy er slået til, har profiler. Alle andre får {"on": False}, og intet gemmes.
"""
import datetime
import re
import threading
import time

from . import guide

D = {}
MAX = 5
NAVN_MAX = 20
FAELLES = {"id": 0, "navn": "Hele familien", "faelles": True}
HUSK_DAGE = 30                       # guiden spørger "Hvem ser?" igen efter så mange dage uden besøg
_rate, _rate_lock = {}, threading.Lock()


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


def _nu():
    return (D.get("nu") or datetime.datetime.now)().isoformat(timespec="seconds")


def init():
    """b_profile blev oprettet i etape 1, så datamodellen ikke skulle laves om. Her kommer kun det, C1a mangler."""
    cols = {r["name"] for r in _rows("PRAGMA table_info(b_profile)")}
    if cols and "rettet" not in cols:
        _run("ALTER TABLE b_profile ADD COLUMN rettet TEXT")


def _uid(uid):
    try:
        return int(uid)
    except (TypeError, ValueError):
        return 0


def rens_navn(navn):
    """Navnet, som det gemmes: bogstaver, tal, mellemrum og bindestreg, højst NAVN_MAX tegn. "" = kan ikke bruges."""
    n = re.sub(r"\s+", " ", str(navn or "")).strip()
    n = "".join(ch for ch in n if ch.isalnum() or ch in " -'.")[:NAVN_MAX].strip(" -'.")
    return n


def liste(uid):
    from . import ret
    ud = []
    for r in ret._profiler(uid):
        ud.append({"id": r["id"], "navn": r["navn"], "master": bool(r["master"]), "farve": r["farve"] or "", **ret.for_profil(r), "kode": bool(r["pin_hash"])})
    return ud


def findes(uid, pid):
    """True, hvis profilen hører til kontoen (0 = Hele familien hører til alle konti med Buddy)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid == 0:
        return guide.er_til(uid)
    return bool(_rows("SELECT 1 x FROM b_profile WHERE id=? AND plex_user_id=? AND status='aktiv'", (pid, _uid(uid))))


def gyldig_pid(uid, pid):
    """Profilens nummer, hvis den hører til kontoen – ellers None (ukendt). Bruges af målingen."""
    try:
        return int(pid) if pid is not None and findes(uid, pid) else None
    except (TypeError, ValueError):
        return None


def _rate_ok(uid, n=30, secs=600):
    now = time.time()
    with _rate_lock:
        ts = [t for t in _rate.get(uid, []) if now - t < secs]
        ok = len(ts) < n
        if ok:
            ts.append(now)
        _rate[uid] = ts
        return ok


def _fejl(tekst):
    return {"fejl": tekst}


def opret(uid, navn, oensk=0, koeb=False, loft=None, farve=None):
    """Den første profil bliver admin. Alle senere får det, admin har valgt – som udgangspunkt må de hverken ønske eller købe."""
    from . import ret
    uid = _uid(uid)
    n = rens_navn(navn)
    if not n:
        return _fejl("Skriv et navn med bogstaver eller tal.")
    har = liste(uid)
    if len(har) >= MAX:
        return _fejl("Der kan højst være %d profiler på en konto." % MAX)
    if n.lower() in {p["navn"].lower() for p in har} | {FAELLES["navn"].lower()}:
        return _fejl("Der er allerede en profil med det navn.")
    if har:                                   # begrænsninger kræver en admin-kode – tjekkes, før profilen oprettes
        try:
            o, l = int(oensk or 0), (None if loft in (None, "", 0, "0") else int(loft))
        except (TypeError, ValueError):
            return _fejl("Loftet skal være et tal.")
        if (o != 1 or not koeb or l is not None) and not ret.har_kode(uid):
            return {"fejl": "Vælg først en admin-kode, så begrænsningen ikke kan omgås.", "kraever_kode": True}
    pid = _run("INSERT INTO b_profile (plex_user_id, navn, type, master, maa_bruge, maa_koebe, status, created) VALUES (?,?,'voksen',?,?,?,'aktiv',?)",
               (uid, n, 0 if har else 1, 0 if har else 1, 0 if har else 1, _nu()))
    if har:
        r = ret.saet(uid, pid, oensk, koeb, loft, farve)
        if r.get("fejl"):
            _run("DELETE FROM b_profile WHERE id=?", (pid,))
            return r
    elif farve:
        ret.saet(uid, pid, 1, True, None, farve)
    return {"id": pid}


def omdoeb(uid, pid, navn):
    uid = _uid(uid)
    if not findes(uid, pid) or int(pid) == 0:
        return _fejl("Profilen findes ikke.")
    n = rens_navn(navn)
    if not n:
        return _fejl("Skriv et navn med bogstaver eller tal.")
    if n.lower() in {p["navn"].lower() for p in liste(uid) if p["id"] != int(pid)} | {FAELLES["navn"].lower()}:
        return _fejl("Der er allerede en profil med det navn.")
    _run("UPDATE b_profile SET navn=?, rettet=? WHERE id=? AND plex_user_id=?", (n, _nu(), int(pid), uid))
    return {"id": int(pid)}


def slet(uid, pid):
    """Profilen fjernes fra kontoen. Er det masteren, bliver den ældste tilbageværende master."""
    uid = _uid(uid)
    if not findes(uid, pid) or int(pid) == 0:
        return _fejl("Profilen findes ikke.")
    _run("UPDATE b_profile SET status='slettet', master=0, rettet=? WHERE id=? AND plex_user_id=?", (_nu(), int(pid), uid))
    for ryd in D.get("ryd_profil") or ():                        # det, Buddy har lært om profilen, forsvinder med den (selvset m.fl.)
        ryd(int(pid))
    rest = liste(uid)
    if rest and not any(p["master"] for p in rest):
        _run("UPDATE b_profile SET master=1 WHERE id=?", (rest[0]["id"],))
    return {"id": int(pid)}


def for_guiden(uid, hvad="", navn=None, pid=None, b=None):
    """Svaret til guiden. hvad: "" (kun listen), "opret", "omdoeb", "slet", "ret" (rettigheder), "kode" (vælg/skift admin-koden) eller "laas" (tast koden).
    b er resten af det, guiden sendte: adm (beviset på, at koden er tastet), kode, ny, oensk, koeb, loft, farve."""
    from . import ret
    if not guide.er_til(uid):
        return {"on": False}
    b = b if isinstance(b, dict) else {}
    adm = b.get("adm")
    ud = {}
    if hvad in ("opret", "omdoeb", "slet", "ret", "kode", "laas", "pkode", "plaas"):
        if not _rate_ok(_uid(uid), n=40 if hvad in ("laas", "plaas") else 30):
            ud = _fejl("Vent lidt, og prøv igen.")
        elif hvad == "laas":
            ud = ret.tjek_kode(uid, b.get("kode"))
        elif hvad == "plaas":                                    # 3.60.1: tast koden til en almindelig profil
            ud = ret.tjek_profilkode(uid, pid, b.get("kode"))
        elif hvad == "kode":
            ud = ret.saet_kode(uid, b.get("ny"), adm)
        elif liste(uid) and not ret.er_admin(uid, adm):          # den allerførste profil kan altid oprettes
            ud = {"fejl": "Skriv admin-koden for at rette profiler.", "laast": True}
        elif hvad == "pkode":                                    # 3.60.1: admin vælger, skifter eller fjerner en profils kode
            ud = (ret.saet_profilkode(uid, pid, b.get("ny")) if ret.har_kode(uid) or not b.get("ny")
                  else {"fejl": "Vælg først en admin-kode. Ellers kan alle fjerne profilens kode igen.", "kraever_kode": True})
        elif hvad == "ret":
            try:
                ud = ret.saet(uid, int(pid), b.get("oensk"), b.get("koeb") is True, b.get("loft"), b.get("farve"))
            except (TypeError, ValueError):
                ud = _fejl("Profilen findes ikke.")
        else:
            alt = "oensk" not in b                             # guiden sender altid valget med; uden det må profilen det samme som før 3.60.0
            ud = (opret(uid, navn, 1 if alt else b.get("oensk"), True if alt else b.get("koeb") is True, b.get("loft"), b.get("farve")) if hvad == "opret"
                  else omdoeb(uid, pid, navn) if hvad == "omdoeb" else slet(uid, pid))
            if hvad == "slet" and not liste(uid):
                ret.ryd_konto(uid)                               # ingen profiler tilbage: koden giver ikke mening mere
    if ud.get("adm"):
        adm = ud["adm"]
    konto = guide.indst()["konti"].get(str(_uid(uid))) or {}
    kode = ret.har_kode(uid)
    return {"on": True, "test": guide.er_test(uid), "max": MAX, "navn_max": NAVN_MAX, "husk_dage": HUSK_DAGE, "faelles": dict(FAELLES),
            "profiler": liste(uid), "forfra": konto.get("forfra") or "", "kode": kode, "er_admin": bool(kode and ret.bevis_ok(uid, adm)),
            "venter": ret.venter_antal(uid), "farver": list(ret.FARVER), **ud}


# ---------------------------------------------------------------- Fangarr (bag Authelia)

def oversigt():
    """{uid: [profiler]} – til fanen I guiden."""
    from . import ret
    ud = {}
    for r in _rows("SELECT id, plex_user_id, navn, master, created, maa_bruge, maa_koebe, loft FROM b_profile WHERE status='aktiv' ORDER BY plex_user_id, id"):
        ud.setdefault(str(r["plex_user_id"]), []).append({"id": r["id"], "navn": r["navn"], "master": bool(r["master"]), "oprettet": r["created"] or "",
                                                        **ret.for_profil(r), "brugt": ret.brugt(r["id"]),
                                                        "smag": (D.get("set_tal") or (lambda: {}))().get(r["id"]) or {"set": 0, "elsker": 0, "kan_lide": 0, "ikke_for_mig": 0, "fravalg": [], "form": "", "laert": ""}})
    return ud


def start_forfra(uid):
    """Testværktøj: kontoens profiler slettes helt, og guiden spørger "Hvem ser?" igen i alle browsere. Returnerer antal slettede profiler."""
    uid = _uid(uid)
    n = len(_rows("SELECT 1 x FROM b_profile WHERE plex_user_id=?", (uid,)))
    _run("DELETE FROM b_profile WHERE plex_user_id=?", (uid,))
    for ryd in D.get("ryd_konto") or ():
        ryd(uid)
    s = guide.indst()
    if str(uid) in s["konti"]:
        s["konti"][str(uid)]["forfra"] = _nu()
        guide.gem_raa(s)
    return n
