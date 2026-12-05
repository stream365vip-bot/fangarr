"""Buddy – trin C1b (Fangarr 3.26.0): "Hvad har du selv set?".

Regler (Jesper, 5. dec. 2026 – claude/buddy-trin-c-byggeplan.md):
- Tautulli kender kun kontoen, ikke personen. En titel bliver først til en profils egen historik, når profilen selv siger det.
  Fra 3.27.0 svarer profilen med ét tryk: "Elsker den", "Kan lide den" og "Ikke for mig" er BEKRÆFTET set – og siger samtidig, hvad
  profilen syntes. "Har ikke set den" og "Ved ikke" er ikke bekræftet – og alt andet på kontoen er ukendt.
  Ukendt påvirker aldrig en personlig profil. Et svar gælder kun for den profil, der svarer.
- Højst ANTAL titler ad gangen: kun titler, der er set færdige (film mindst 85 %, serier mindst 2 afsnit), højst én pr. filmserie,
  en blanding af film og serier, nyere først, men med et par ældre.
- Trinnet kan forlades når som helst. Er det ikke gjort færdigt, eller er der set noget nyt på kontoen siden, viser guiden et lille kort.
- "Hele familien" (profil 0) bliver ikke spurgt.
- Svarene bruges ikke til forslag endnu (det kommer i C1d og C1e) – de gemmes kun.
"""
import datetime
import threading
import time

from . import guide, mere, motor, profil

D = {}
ANTAL = 15                           # Jesper 5. dec. kl. 17:21 (Gemini og ChatGPT anbefalede 10, Jesper ville have 20)
NYE_ANTAL = 10                       # så mange af de ANTAL tages fra de nyeste …
AELDRE_DAGE = 90                     # … og resten fra titler, der er set for mere end så mange dage siden (hvis der er nogen)
SAMME_SLAGS_MAX = 7                  # blandt de nyeste: højst så mange film eller så mange serier
# 3.27.0: ét tryk giver både "har set" og smag (Gemini). De tre første betyder, at profilen selv har set titlen.
SMAG = ("elsker", "kan_lide", "ikke_for_mig")
SVAR = SMAG + ("ikke_set", "ved_ikke", "mig", "sammen", "ikke")          # de tre sidste er svar fra 3.26.0 (set uden bedømmelse / ikke mig)
BEKRAEFTET = SMAG + ("mig", "sammen")
HUSK = 600                           # sekunder – kontoens historik hentes højst så tit hos Tautulli
_H, _L = {}, threading.Lock()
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
    return (D.get("nu") or datetime.datetime.now)()


def init():
    _run("CREATE TABLE IF NOT EXISTS b_set (pid INTEGER NOT NULL, uid INTEGER NOT NULL, kind TEXT NOT NULL, tmdb INTEGER NOT NULL, svar TEXT NOT NULL,"
         " set_dato TEXT, at TEXT NOT NULL, PRIMARY KEY (pid, kind, tmdb))")
    cols = {r["name"] for r in _rows("PRAGMA table_info(b_profile)")}
    if cols and "set_at" not in cols:
        _run("ALTER TABLE b_profile ADD COLUMN set_at TEXT")                 # hvornår profilen sidst forlod "Hvad har du selv set?"
        _run("ALTER TABLE b_profile ADD COLUMN set_faerdig INTEGER DEFAULT 0")    # 1 = den kom hele vejen igennem de titler, den blev vist


def faerdige(uid):
    """{(kind, tmdb): dato} for de titler, kontoen har set færdige (film: mindst én afspilning på 85 %; serie: mindst 2 afsnit på 85 %).
    Datoen er den seneste afspilning. Huskes i HUSK sekunder. Svarer Tautulli ikke, kastes fejlen videre."""
    uid = int(uid)
    with _L:
        hit = _H.get(uid)
        if hit and time.time() - hit[0] < HUSK:
            return hit[1]
    ud = {}
    for (kind, tmdb), spil in guide._historik(uid).items():
        if kind == "movie":
            ok = any(x[1] >= guide.FAERDIG_PCT for x in spil)
        else:
            ok = len({x[2] for x in spil if x[1] >= guide.FAERDIG_PCT}) >= guide.I_GANG_AFSNIT
        if ok:
            ud[(kind, tmdb)] = max(x[0] for x in spil)
    with _L:
        _H[uid] = (time.time(), ud)
    return ud


def svar_for(pid):
    return {(r["kind"], r["tmdb"]): r["svar"] for r in _rows("SELECT kind, tmdb, svar FROM b_set WHERE pid=?", (int(pid),))}


def bekraeftet(pid):
    """Profilens egen, bekræftede historik: {(kind, tmdb)}. Det er den, C1d og C1e må bruge."""
    return {k for k, v in svar_for(pid).items() if v in BEKRAEFTET}


def smag(pid):
    """Hvad profilen syntes om det, den har set: {(kind, tmdb): "elsker" | "kan_lide" | "ikke_for_mig"}. Bruges i C1d."""
    return {k: v for k, v in svar_for(pid).items() if v in SMAG}


def _stand(uid, pid):
    r = _rows("SELECT set_at, set_faerdig FROM b_profile WHERE id=? AND plex_user_id=? AND status='aktiv'", (int(pid), int(uid)))
    return (r[0]["set_at"], bool(r[0]["set_faerdig"])) if r else (None, False)


def udvalg(uid, pid, alle=False):
    """De titler, profilen skal spørges om nu – højst ANTAL, i den rækkefølge de vises: [{type, id, title, year, set}].
    Har profilen været hele vejen igennem før, er det kun det, der er set på kontoen siden – medmindre den selv beder om flere (alle=True)."""
    F = faerdige(uid)
    har = svar_for(pid)
    set_at, faerdig = _stand(uid, pid)
    T = motor.titler()
    pulje = []
    for (kind, tmdb), dato in F.items():
        if (kind, tmdb) in har or (not alle and faerdig and set_at and dato <= set_at):
            continue
        fakta = mere._fakta([(kind, tmdb)]).get((kind, tmdb))
        if not fakta:
            continue                                                         # ligger ikke i Plex længere, eller er ikke i kataloget
        titel = mere.laeselig(fakta[0], fakta[2])
        if titel:
            pulje.append({"type": kind, "id": tmdb, "title": titel, "year": fakta[1] or "", "set": dato[:10], "_samling": (T.get((kind, tmdb)) or {}).get("samling")})
    pulje.sort(key=lambda x: (x["set"], x["id"]), reverse=True)
    graense = (_nu() - datetime.timedelta(days=AELDRE_DAGE)).date().isoformat()
    valgt, samlinger, slags = [], set(), {"movie": 0, "tv": 0}

    def tag(x, loft=True):
        if x in valgt or (x["_samling"] and x["_samling"] in samlinger):
            return
        if loft and slags[x["type"]] >= SAMME_SLAGS_MAX:
            return
        valgt.append(x)
        slags[x["type"]] += 1
        if x["_samling"]:
            samlinger.add(x["_samling"])
    for x in pulje:                                                          # de nyeste – en blanding af film og serier
        if len(valgt) >= NYE_ANTAL:
            break
        tag(x)
    for x in pulje:                                                          # et par ældre
        if len(valgt) >= ANTAL:
            break
        if x["set"] < graense:
            tag(x, loft=False)
    for x in pulje:                                                          # fyld op, hvis der mangler
        if len(valgt) >= ANTAL:
            break
        tag(x, loft=False)
    valgt.sort(key=lambda x: (x["set"], x["id"]), reverse=True)
    return [{k: v for k, v in x.items() if not k.startswith("_")} for x in valgt]


def _rate_ok(uid, n=120, secs=600):
    now = time.time()
    with _rate_lock:
        ts = [t for t in _rate.get(uid, []) if now - t < secs]
        ok = len(ts) < n
        if ok:
            ts.append(now)
        _rate[uid] = ts
        return ok


def gem_svar(uid, pid, kind, tmdb, svar):
    """Gem profilens svar for én titel. Kun titler, kontoen faktisk har set færdige, kan besvares. Returnerer True, hvis det blev gemt."""
    try:
        uid, pid, tmdb = int(uid), int(pid), int(tmdb)
    except (TypeError, ValueError):
        return False
    if svar not in SVAR or kind not in ("movie", "tv") or pid == 0 or not profil.findes(uid, pid) or not _rate_ok(uid):
        return False
    try:
        dato = faerdige(uid).get((kind, tmdb))
    except Exception:
        return False
    if not dato:
        return False
    _run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, set_dato, at) VALUES (?,?,?,?,?,?,?) "
         "ON CONFLICT(pid, kind, tmdb) DO UPDATE SET svar=excluded.svar, set_dato=excluded.set_dato, at=excluded.at",
         (pid, uid, kind, tmdb, svar, dato, _nu().isoformat(timespec="seconds")))
    return True


def slut(uid, pid, faerdig):
    """Profilen forlod trinnet. faerdig=True: den kom igennem alle de viste titler."""
    if int(pid) == 0 or not profil.findes(uid, pid):
        return False
    _run("UPDATE b_profile SET set_at=?, set_faerdig=? WHERE id=? AND plex_user_id=?", (_nu().isoformat(timespec="seconds"), 1 if faerdig else 0, int(pid), int(uid)))
    return True


def for_guiden(uid, pid, hvad="", kind=None, tmdb=None, svar=None, faerdig=False):
    """Svaret til guiden. hvad: "" (hvad skal profilen spørges om?), "flere" (profilen vil selv bekræfte flere), "svar" eller "slut".
    vis = åbn trinnet nu (profilen har aldrig været der) · kort = vis det lille kort på forsiden (ikke færdig, eller noget nyt er set)."""
    if not guide.er_til(uid):
        return {"on": False}
    tom = {"on": True, "vis": False, "kort": False, "titler": [], "bekraeftet": 0, "faerdig": False, "rest": 0}
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return tom
    if pid == 0 or not profil.findes(uid, pid):
        return tom
    if hvad == "svar":
        return {"on": True, "ok": gem_svar(uid, pid, kind, tmdb, svar), "bekraeftet": len(bekraeftet(pid))}
    if hvad == "slut":
        return {"on": True, "ok": slut(uid, pid, bool(faerdig)), "bekraeftet": len(bekraeftet(pid))}
    try:
        titler = udvalg(uid, pid, alle=hvad == "flere")
        rest = max(0, len([k for k in faerdige(uid) if k not in svar_for(pid)]) - len(titler))
    except Exception as e:                                       # Tautulli svarer ikke: guiden skal bare lade være med at spørge
        D["log"].warning("Buddy: Hvad har du selv set? kunne ikke hente historikken (%s)", e.__class__.__name__)
        return tom
    P = mere._plakater([(x["type"], x["id"]) for x in titler])
    for x in titler:
        x["poster"] = P.get((x["type"], x["id"]), "")
    set_at, faerdig_foer = _stand(uid, pid)
    return {"on": True, "vis": bool(titler) and not set_at, "kort": bool(titler) and bool(set_at) and hvad != "flere", "titler": titler, "bekraeftet": len(bekraeftet(pid)),
            "faerdig": faerdig_foer, "rest": rest}


def ryd_profil(pid):
    _run("DELETE FROM b_set WHERE pid=?", (int(pid),))


def ryd_konto(uid):
    _run("DELETE FROM b_set WHERE uid=?", (int(uid),))
    with _L:
        _H.pop(int(uid), None)


def tal():
    """{pid: {"set": antal bekræftede, "elsker": n, "kan_lide": n, "ikke_for_mig": n}} – til Fangarr."""
    ud = {}
    for r in _rows("SELECT pid, svar, COUNT(*) n FROM b_set GROUP BY pid, svar"):
        t = ud.setdefault(r["pid"], {"set": 0, "elsker": 0, "kan_lide": 0, "ikke_for_mig": 0})
        if r["svar"] in BEKRAEFTET:
            t["set"] += r["n"]
        if r["svar"] in SMAG:
            t[r["svar"]] += r["n"]
    return ud
