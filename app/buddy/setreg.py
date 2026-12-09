"""Buddy – set-registeret, trin S1 (Fangarr 3.38.0): hvad en profil har set. Planen står i claude/buddy-set-register.md (Jesper, Gemini og ChatGPT 6. dec. 2026).

Princippet: "har profilen set titlen?" (historik – bruges kun til at springe over) holdes helt adskilt fra "kan profilen lide titlen?" (smag).
Set-registeret giver ALDRIG smagspoint. Buddy indrømmer hellere, at den ikke ved det, end den gætter, hvem der sad i sofaen.

Fire tilstande pr. titel pr. profil:
  mig    · Set af mig      – profilen har bedømt eller bekræftet titlen, eller kontoen har kun én profil
  ikke   · Ikke set        – profilen har aktivt sagt det (og kontoen har ikke afspillet titlen siden)
  konto  · Set på kontoen  – afspillet på kontoen, ukendt af hvem
  (intet) · Ukendt

Regler:
- Kilde og tidspunkt følger med hver tilstand, så fejl kan findes og rettes.
- Profilens eget svar går forud for det automatiske – men efter tid: et "Ikke set" gælder kun, til kontoen afspiller titlen igen.
- En afspilning tæller først, når en film er afspillet mindst 50 % eller i 45 minutter, eller en serie har 2 afsnit på mindst 50 %.
  (3.39.0, Jesper 9. dec. efter Gemini og ChatGPT: 45 minutter gælder nu film – en lang film skal ikke kræve halvanden time – og ikke længere serier,
  hvor ét langt afsnit ellers spærrede hele serien for husstanden.)
- Konti med én profil: kontoens historik er profilens. Med flere profiler er den "Set på kontoen".
- I trin S1 bruges registeret kun af de tre bud (bud.py). Hylderne er uændrede, og intet vises for kunderne.
- Der er konti med historik fra kontodeling (Jesper 6. dec.): derfor bruges kontoens historik kun til at springe over – aldrig til at foreslå noget.
"""
import datetime
import threading

from . import guide, profil

D = {}
FILM_PCT, FILM_MIN, AFSNIT_PCT, SERIE_AFSNIT = 50, 45, 50, 2
SIDE, SIDER_MAX = 1000, 25               # Tautulli spørges 1.000 afspilninger ad gangen, højst 25.000 pr. konto
GAMMEL_TIMER = 20                        # kontoens historik hentes igen, når den er ældre end det
SET_SVAR = {"elsker": "bedømt", "kan_lide": "bedømt", "ikke_for_mig": "bedømt", "mig": "bekræftet", "sammen": "bekræftet", "set": "har set den"}
IKKE_SVAR = ("ikke_set", "ikke")
NAVN = {"mig": "Set af mig", "ikke": "Ikke set", "konto": "Set på kontoen"}
_L = threading.Lock()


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
            con.execute(sql, args)
    finally:
        con.close()


def init():
    _run("CREATE TABLE IF NOT EXISTS b_afspillet (uid INTEGER, kind TEXT, tmdb INTEGER, sidst TEXT, foerst TEXT, pct INTEGER, afsnit INTEGER, minutter INTEGER,"
         " PRIMARY KEY (uid, kind, tmdb))")
    _run("CREATE TABLE IF NOT EXISTS b_afspillet_konto (uid INTEGER PRIMARY KEY, at TEXT, afspilninger INTEGER, titler INTEGER, fra TEXT, fejl TEXT)")


def _nu():
    return (D.get("nu") or datetime.datetime.now)()


def hent(uid):
    """Henter HELE kontoens afspilningshistorik hos Tautulli og gemmer én linje pr. titel. Returnerer status-linjen. Rører ikke Tautulli."""
    uid = int(uid)
    T, n, fra, fejl = {}, 0, "", ""
    with _L:
        try:
            for side in range(SIDER_MAX):
                d = D["tautulli"]("get_history", user_id=uid, length=SIDE, start=side * SIDE, order_column="date", order_dir="desc") or {}
                data = d.get("data") or []
                for r in data:
                    mt = r.get("media_type")
                    if mt == "movie":
                        kind, rk, title = "movie", r.get("rating_key"), r.get("full_title") or r.get("title")
                    elif mt == "episode":
                        kind, rk, title = "tv", r.get("grandparent_rating_key"), r.get("grandparent_title")
                    else:
                        continue
                    n += 1
                    try:
                        dag = datetime.datetime.fromtimestamp(int(r.get("date") or 0)).isoformat(timespec="seconds")
                    except (TypeError, ValueError, OSError):
                        continue
                    fra = min(fra or dag, dag)
                    tmdb = D["rk_tmdb"](rk, kind, title)
                    if not tmdb:
                        continue
                    t = T.setdefault((kind, int(tmdb)), {"sidst": dag, "foerst": dag, "pct": 0, "afsnit": set(), "sek": 0})
                    pct = int(r.get("percent_complete") or 0)
                    t["sidst"], t["foerst"], t["pct"] = max(t["sidst"], dag), min(t["foerst"], dag), max(t["pct"], pct)
                    t["sek"] += int(r.get("play_duration") or r.get("duration") or 0)
                    if kind == "tv" and pct >= AFSNIT_PCT:
                        t["afsnit"].add(str(r.get("rating_key") or ""))
                if len(data) < SIDE:
                    break
        except Exception as e:
            fejl = e.__class__.__name__
        nu = _nu().isoformat(timespec="seconds")
        if not fejl:
            _run("DELETE FROM b_afspillet WHERE uid=?", (uid,))
            for (kind, tmdb), t in T.items():
                _run("INSERT INTO b_afspillet (uid, kind, tmdb, sidst, foerst, pct, afsnit, minutter) VALUES (?,?,?,?,?,?,?,?)",
                     (uid, kind, tmdb, t["sidst"], t["foerst"], t["pct"], len(t["afsnit"]), t["sek"] // 60))
            _run("INSERT OR REPLACE INTO b_afspillet_konto (uid, at, afspilninger, titler, fra, fejl) VALUES (?,?,?,?,?,'')", (uid, nu, n, len(T), fra))
        else:
            gl = _rows("SELECT * FROM b_afspillet_konto WHERE uid=?", (uid,))
            _run("INSERT OR REPLACE INTO b_afspillet_konto (uid, at, afspilninger, titler, fra, fejl) VALUES (?,?,?,?,?,?)",
                 (uid, gl[0]["at"] if gl else "", gl[0]["afspilninger"] if gl else 0, gl[0]["titler"] if gl else 0, gl[0]["fra"] if gl else "", fejl))
    return status(uid)


def status(uid):
    r = _rows("SELECT * FROM b_afspillet_konto WHERE uid=?", (int(uid),))
    return dict(r[0]) if r else {"uid": int(uid), "at": "", "afspilninger": 0, "titler": 0, "fra": "", "fejl": ""}


def frisk(uid):
    """Sørger for, at kontoens historik er hentet inden for de seneste GAMMEL_TIMER timer. Fejler Tautulli, bruges det, der ligger."""
    s = status(uid)
    try:
        gammel = not s["at"] or (_nu() - datetime.datetime.fromisoformat(s["at"])).total_seconds() > GAMMEL_TIMER * 3600
    except ValueError:
        gammel = True
    if gammel and (D.get("tautulli_enabled") or (lambda: True))():
        s = hent(uid)
    return s


def taeller(r):
    """Tæller afspilningen som set? Film: mindst 50 % eller 45 minutter. Serie: 2 afsnit på mindst 50 %."""
    if r["kind"] == "movie":
        return (r["pct"] or 0) >= FILM_PCT or (r["minutter"] or 0) >= FILM_MIN
    return (r["afsnit"] or 0) >= SERIE_AFSNIT


def tilstande(uid, pid):
    """{(kind, tmdb): {"t": "mig" | "ikke" | "konto", "kilde": tekst, "at": tidspunkt}} for en profil. "Hele familien" (pid 0): kontoens historik som "konto"."""
    uid, pid = int(uid), int(pid)
    ud = {}
    alene = pid and len(profil.liste(uid)) == 1
    for r in _rows("SELECT kind, tmdb, sidst, pct, afsnit, minutter FROM b_afspillet WHERE uid=?", (uid,)):
        if taeller(r):
            ud[(r["kind"], r["tmdb"])] = {"t": "mig" if alene else "konto", "kilde": "eneste profil" if alene else "kontoens historik", "at": r["sidst"]}
    if pid:
        for r in _rows("SELECT kind, tmdb, svar, at FROM b_set WHERE pid=? AND uid=?", (pid, uid)):
            k = (r["kind"], r["tmdb"])
            if r["svar"] in SET_SVAR:
                ud[k] = {"t": "mig", "kilde": SET_SVAR[r["svar"]], "at": r["at"]}
            elif r["svar"] in IKKE_SVAR:
                gl = ud.get(k)
                if gl and gl["at"] and str(gl["at"]) > str(r["at"] or ""):
                    ud[k] = {"t": "konto", "kilde": "afspillet efter Ikke set", "at": gl["at"]}      # nyere afspilning: svaret gælder ikke længere
                else:
                    ud[k] = {"t": "ikke", "kilde": "profilens svar", "at": r["at"]}
    return ud


def svar(pid, kind, tmdb):
    r = _rows("SELECT svar FROM b_set WHERE pid=? AND kind=? AND tmdb=?", (int(pid), kind, int(tmdb)))
    return r[0]["svar"] if r else ""


def marker(uid, pid, kind, tmdb):
    """3.39.0, "Har set den": profilen siger selv, at den har set titlen. Giver ALDRIG smagspoint – svaret "set" tæller kun i set-registeret.
    Returnerer det svar, der stod før ("" = intet), så trykket kan fortrydes – eller None, hvis det ikke kunne gemmes.
    Den, der kalder, har ansvaret for, at titlen er en, profilen faktisk har fået vist (et bud eller et titelkort i Plex)."""
    try:
        uid, pid, tmdb = int(uid), int(pid), int(tmdb)
    except (TypeError, ValueError):
        return None
    if kind not in ("movie", "tv") or pid == 0 or not profil.findes(uid, pid):
        return None
    foer = svar(pid, kind, tmdb)
    if foer in SET_SVAR and foer != "set":
        return foer                                              # allerede bedømt eller bekræftet: der er intet at ændre
    _run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, set_dato, at) VALUES (?,?,?,?,'set',NULL,?) "
         "ON CONFLICT(pid, kind, tmdb) DO UPDATE SET svar='set', at=excluded.at", (pid, uid, kind, tmdb, _nu().isoformat(timespec="seconds")))
    return foer


def fortryd(uid, pid, kind, tmdb, foer):
    """Læg profilens svar tilbage, som det var før "Har set den" (foer = "" sletter svaret). Også en bedømmelse, der er givet lige efter, forsvinder."""
    try:
        uid, pid, tmdb = int(uid), int(pid), int(tmdb)
    except (TypeError, ValueError):
        return False
    if pid == 0 or not profil.findes(uid, pid) or foer == "set":
        return False
    if foer:
        _run("UPDATE b_set SET svar=?, at=? WHERE pid=? AND uid=? AND kind=? AND tmdb=?", (foer, _nu().isoformat(timespec="seconds"), pid, uid, kind, tmdb))
    else:
        _run("DELETE FROM b_set WHERE pid=? AND uid=? AND kind=? AND tmdb=?", (pid, uid, kind, tmdb))
    return True


def tilstand(uid, pid, kind, tmdb):
    """Én titels tilstand for profilen: "mig" | "ikke" | "konto" | "" – til titelkortet."""
    try:
        return (tilstande(uid, pid).get((kind, int(tmdb))) or {}).get("t", "")
    except Exception:
        return ""


def spring_over(uid, pid):
    """De titler, de tre bud ikke må foreslå profilen: Set af mig og Set på kontoen."""
    return {k for k, v in tilstande(uid, pid).items() if v["t"] in ("mig", "konto")}


def oversigt(uid, pid):
    """Til Fangarr: tal pr. tilstand og kilde for en profil, og hvornår kontoens historik er hentet."""
    T = tilstande(uid, pid)
    tal, kilder = {"mig": 0, "ikke": 0, "konto": 0}, {}
    for v in T.values():
        tal[v["t"]] += 1
        kilder[v["kilde"]] = kilder.get(v["kilde"], 0) + 1
    return {"tal": tal, "navne": NAVN, "kilder": kilder, "konto": status(uid), "profiler": len(profil.liste(int(uid))),
            "regler": {"film_pct": FILM_PCT, "film_min": FILM_MIN, "serie_afsnit": SERIE_AFSNIT}}


def nat():
    """Natjob: kontoens historik hentes igen for alle konti med Buddy. Returnerer antal konti."""
    n = 0
    for uid in [u for u, k in (guide.indst().get("konti") or {}).items() if (k or {}).get("on")]:
        try:
            hent(uid)
            n += 1
        except Exception:
            pass
    return n
