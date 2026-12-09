"""Buddy trin S3 (3.41.0): gennemgangen "Hvad har du selv set?".

Profilen får vist de titler, der er afspillet på kontoen, uden at vi ved af hvem ("Set på kontoen"), 20 plakater ad gangen,
og trykker på dem, den selv har set. Besluttet af Jesper 9. dec. efter Gemini og ChatGPT:
- Rækkefølge: det, Buddy helst ville foreslå profilen, først (størst virkning på buddene); nyeste afspilning ved lighed –
  og nyeste afspilning først for profiler uden smag.
- To knapper: "Resten har jeg ikke set" (de valgte bliver Set af mig, resten Ikke set) og "Spring over" (ændrer intet).
- Titel og årstal står under plakaten. Intet gemmes, hvis siden bare forlades. Det seneste hold kan fortrydes.
- Svarene skrives kun i set-registeret (b_set: "set" / "ikke_set" med kilden "gennemgang") – de giver ALDRIG smagspoint.
- Kun titler, der ligger i Plex og kan vises med en læselig titel, er med: resten kan Buddy alligevel ikke foreslå.
- "Hele familien" og konti med kun én profil har intet at gå igennem (dér er hele kontoens historik allerede profilens).
"""

import datetime

from . import forside, guide, mere, motor, profil, selvset, setreg

D = {}
ANTAL, MAX_SVAR = 20, 40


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
            return con.execute(sql, args).rowcount
    finally:
        con.close()


def _nu():
    return (D.get("nu") or datetime.datetime.now)()


def init():
    if "kilde" not in {r["name"] for r in _rows("PRAGMA table_info(b_set)")}:
        _run("ALTER TABLE b_set ADD COLUMN kilde TEXT")        # hvor svaret kom fra ("gennemgang") – så et hold kan fortrydes


def _kandidater(uid, pid):
    """[((kind, tmdb), sidst afspillet)] – set på kontoen, ukendt af hvem, og i Plex. Bedste match for profilen først, ellers nyeste først."""
    T = motor.titler()
    kand = [(k, str(v["at"] or "")) for k, v in setreg.tilstande(uid, pid).items() if v["t"] == "konto" and k in T]
    alle = {}
    try:
        q = selvset.spoergsmaal(uid, pid)
        _, alle = forside._smag(pid, selvset.svar_for(pid), set(q["fravalg"]), q["form"] or "begge")
    except Exception:
        alle = {}
    kand.sort(key=lambda x: x[1], reverse=True)                                      # nyeste afspilning først …
    if alle:
        kand.sort(key=lambda x: -round((alle.get(x[0]) or (0,))[0] or 0))            # … men det, Buddy helst ville foreslå, allerførst
    return kand


def antal(uid, pid):
    """Hvor mange titler profilen kan gå igennem – til linjen under de tre bud."""
    try:
        uid, pid = int(uid), int(pid)
        if not pid or not profil.findes(uid, pid):
            return 0
        T = motor.titler()
        return sum(1 for k, v in setreg.tilstande(uid, pid).items() if v["t"] == "konto" and k in T)
    except Exception:
        return 0


def _side(uid, pid, spring=()):
    spring = set(spring)
    kand = [x for x in _kandidater(uid, pid) if x[0] not in spring]
    ud = []
    i = 0
    while len(ud) < ANTAL and i < len(kand):                   # titler uden læselig titel springes over, og de næste rykker op
        hold = kand[i:i + ANTAL]
        i += ANTAL
        L = forside._laeselige([k for k, _ in hold])
        P = mere._plakater([k for k, _ in hold if k in L])
        for k, sidst in hold:
            if k in L and len(ud) < ANTAL:
                ud.append({"type": k[0], "id": k[1], "title": L[k][0], "year": str(L[k][1] or ""), "poster": P.get(k, ""), "set": sidst[:10]})
    return {"on": True, "titler": ud, "i_alt": len(kand), "rest": max(0, len(kand) - len(ud))}


def _noegler(v):
    ud = []
    for x in (v if isinstance(v, list) else [])[:MAX_SVAR * 5]:
        try:
            k, m = (x.get("type"), int(x.get("id"))) if isinstance(x, dict) else (str(x).split(":")[0], int(str(x).split(":")[1]))
        except (AttributeError, IndexError, TypeError, ValueError):
            continue
        if k in ("movie", "tv") and (k, m) not in ud:
            ud.append((k, m))
    return ud


def for_guiden(uid, pid, hvad="", sete=None, ikke=None, spring=None, at=""):
    """hvad: "" (næste hold) · "svar" (gem holdet: sete = Set af mig, ikke = Ikke set) · "fortryd" (det hold, der blev gemt med tidsstemplet at).
    Konti uden Buddy får {"on": False}. En profil, der ikke er kontoens – eller "Hele familien" – får et tomt hold."""
    if not guide.er_til(uid):
        return {"on": False}
    try:
        uid, pid = int(uid), int(pid)
    except (TypeError, ValueError):
        return {"on": True, "titler": [], "i_alt": 0, "rest": 0}
    if not pid or not profil.findes(uid, pid):
        return {"on": True, "titler": [], "i_alt": 0, "rest": 0}
    spring = _noegler(spring)
    if hvad == "svar" and selvset._rate_ok(uid):
        maa = {k for k, _ in _kandidater(uid, pid)}            # kun titler, der står som "Set på kontoen" for profilen lige nu, kan besvares
        sete = [k for k in _noegler(sete) if k in maa][:MAX_SVAR]
        ikke = [k for k in _noegler(ikke) if k in maa and k not in sete][:MAX_SVAR]
        stempel = _nu().isoformat(timespec="microseconds")
        for svar, hold in (("set", sete), ("ikke_set", ikke)):
            for k in hold:
                _run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, set_dato, at, kilde) VALUES (?,?,?,?,?,NULL,?,'gennemgang') "
                     "ON CONFLICT(pid, kind, tmdb) DO UPDATE SET svar=excluded.svar, at=excluded.at, kilde='gennemgang'", (pid, uid, k[0], k[1], svar, stempel))
        ud = _side(uid, pid, spring)
        ud["gemt"] = {"at": stempel, "sete": len(sete), "ikke": len(ikke)}
        return ud
    if hvad == "fortryd" and at and selvset._rate_ok(uid):
        n = _run("DELETE FROM b_set WHERE pid=? AND uid=? AND kilde='gennemgang' AND at=? AND svar IN ('set', 'ikke_set')", (pid, uid, str(at)[:40]))
        ud = _side(uid, pid, spring)
        ud["fortrudt"] = n
        return ud
    return _side(uid, pid, spring)


def tal(uid, pid):
    """Til Fangarr: hvor mange svar profilen har givet i gennemgangen."""
    r = {x["svar"]: x["n"] for x in _rows("SELECT svar, COUNT(*) n FROM b_set WHERE pid=? AND uid=? AND kilde='gennemgang' GROUP BY svar", (int(pid), int(uid)))}
    return {"sete": r.get("set", 0), "ikke": r.get("ikke_set", 0), "tilbage": antal(uid, pid)}
