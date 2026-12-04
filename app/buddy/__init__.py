"""Buddy – personlige anbefalinger i guiden (planlagt 4. dec. 2026). Etape 1a (3.16.0) og 1b (3.17.0): fundamentet.

Plan: claude/buddy-teknisk-plan.md (version 2.1), claude/buddy-etape-1-byggeplan.md og claude/buddy-katalog.md i projektet.

1a: tabellerne og de 60 punkter.
1b: titelkataloget – et natjob (kl. 2) henter titlerne fra Plex og fakta fra TMDB (gennem Seerr) og regner de punkter ud,
    Fangarr selv kan. Jobstyring: lås mod dobbeltkørsel, genforsøg, jobstatus og besked i Stream365 Drift efter to fejl i træk.
Der er INGEN AI endnu, og intet i guiden. Kunderne ser ingenting. Plex og TMDB læses kun.
- 1c: AI-mærkning, AI-log, lofter og modeltest.

Tabeller (alle begynder med b_):
  b_param    de 60 punkter – skrives fra katalog.py ved hver start (koden er sandheden)
  b_title    én række pr. film/serie: fakta fra TMDB, mærker, advarsler, kendskab, model og versioner (fyldes i 1b/1c)
  b_ai_log   hvert AI-kald: formål, model, tokens, pris, svartid, forsøg, fejl (fyldes i 1c)
  b_job_run  hver kørsel af et natjob: type, start, slut, status, antal, fejl (fyldes i 1b)
  b_profile  profiler pr. konto (fyldes i etape 2 – med fra starten, så datamodellen ikke skal laves om)
"""
import datetime
import json
import threading
import time

from fastapi import APIRouter, HTTPException, Request

from . import katalog, titler

admin = APIRouter(prefix="/api/buddy")      # Fangarr (bag Authelia)
D = {}
ETAPE = "1b"
JOB_TIME = 2                 # natjobbet starter i denne time (containerens tid = dansk tid)
PULS_DOED = 15 * 60          # en kørsel uden livstegn i så mange sekunder regnes som afbrudt
_lock = threading.Lock()
_stop = threading.Event()


def setup(**deps):
    D.update(deps)
    titler.D.update(deps)


def _run(sql, args=()):
    con = D["db"]()
    try:
        with con:
            return con.execute(sql, args).lastrowid
    finally:
        con.close()


def _rows(sql, args=()):
    con = D["db"]()
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()


def init():
    _run("CREATE TABLE IF NOT EXISTS b_param (key TEXT PRIMARY KEY, nr INTEGER, gruppe TEXT, navn TEXT, kilde TEXT, serie_ai INTEGER DEFAULT 0,"
         " rolle TEXT, regel TEXT, katalog_version INTEGER)")
    _run("CREATE TABLE IF NOT EXISTS b_title (kind TEXT NOT NULL, tmdb INTEGER NOT NULL, title TEXT, year INTEGER, plex_key TEXT,"
         " facts TEXT, facts_at TEXT, tmdb_marks TEXT, ai_marks TEXT, advarsler TEXT, kendskab REAL, beskrivelse TEXT,"
         " model TEXT, prompt_version INTEGER, katalog_version INTEGER, marked_at TEXT,"
         " status TEXT DEFAULT 'ny', fejl INTEGER DEFAULT 0, fejl_tekst TEXT, created TEXT, PRIMARY KEY (kind, tmdb))")
    _run("CREATE TABLE IF NOT EXISTS b_ai_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, formaal TEXT, udbyder TEXT, model TEXT,"
         " prompt_version INTEGER, titler INTEGER DEFAULT 0, tokens_ind INTEGER DEFAULT 0, tokens_ud INTEGER DEFAULT 0, pris_kr REAL DEFAULT 0,"
         " ms INTEGER DEFAULT 0, forsoeg INTEGER DEFAULT 1, fejl TEXT)")
    _run("CREATE INDEX IF NOT EXISTS b_ai_log_ts ON b_ai_log (ts)")
    _run("CREATE TABLE IF NOT EXISTS b_job_run (id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT, start TEXT, slut TEXT, puls TEXT,"
         " status TEXT, titler INTEGER DEFAULT 0, profiler INTEGER DEFAULT 0, fejl TEXT)")
    _run("CREATE TABLE IF NOT EXISTS b_profile (id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER, plex_user_id INTEGER, navn TEXT,"
         " type TEXT DEFAULT 'voksen', master INTEGER DEFAULT 0, maa_bruge INTEGER DEFAULT 0, maa_koebe INTEGER DEFAULT 0, loft INTEGER,"
         " status TEXT DEFAULT 'aktiv', created TEXT)")
    cols = {r["name"] for r in _rows("PRAGMA table_info(b_title)")}
    for col, typ in (("bibliotek", "TEXT"), ("i_plex", "INTEGER DEFAULT 1"), ("set_run", "INTEGER DEFAULT 0")):
        if col not in cols:
            _run(f"ALTER TABLE b_title ADD COLUMN {col} {typ}")
    _run("CREATE INDEX IF NOT EXISTS b_title_title ON b_title (title)")
    sync_katalog()
    if str(D["kv_get"]("buddy_katalog") or "") != str(katalog.KATALOG_VERSION):     # nyt katalog: regn TMDB-punkterne om med det samme
        n = regn_om()
        D["kv_set"]("buddy_katalog", str(katalog.KATALOG_VERSION))
        if D.get("log"):
            D["log"].info("Buddy: katalogversion %s – %s titler regnet om", katalog.KATALOG_VERSION, n)


def sync_katalog():
    """Læg kataloget fra koden i b_param: nye punkter kommer til, ændrede rettes, og punkter, der ikke findes mere, fjernes."""
    con = D["db"]()
    try:
        with con:
            keys = [p["key"] for p in katalog.PUNKTER]
            for p in katalog.PUNKTER:
                con.execute("INSERT OR REPLACE INTO b_param (key, nr, gruppe, navn, kilde, serie_ai, rolle, regel, katalog_version) VALUES (?,?,?,?,?,?,?,?,?)",
                            (p["key"], p["nr"], p["gruppe"], p["navn"], p["kilde"], 1 if p["serie_ai"] else 0, p["rolle"], p["regel"], katalog.KATALOG_VERSION))
            con.execute(f"DELETE FROM b_param WHERE key NOT IN ({','.join('?' * len(keys))})", keys)
    finally:
        con.close()
    return len(katalog.PUNKTER)


def punkter():
    return _rows("SELECT * FROM b_param ORDER BY nr")


# ---------------------------------------------------------------- indstillinger

def indst():
    try:
        v = json.loads(D["kv_get"]("buddy") or "{}")
    except (TypeError, ValueError):
        v = {}
    return {"job": v.get("job", True) is not False, "libs": v.get("libs") if isinstance(v.get("libs"), list) else None}


def gem_indst(b):
    cur = indst()
    if "job" in b:
        cur["job"] = bool(b["job"])
    if "libs" in b:
        cur["libs"] = [str(x) for x in b["libs"]] if isinstance(b["libs"], list) else None
    D["kv_set"]("buddy", json.dumps(cur))
    return cur


def _nu():
    return datetime.datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- jobstyring

def _job_start(typ):
    """Opret en kørsel – eller None, hvis en anden kører. En kørsel uden livstegn i 15 minutter regnes som afbrudt."""
    con = D["db"]()
    try:
        with con:
            con.execute("BEGIN IMMEDIATE")
            graense = (datetime.datetime.now() - datetime.timedelta(seconds=PULS_DOED)).isoformat(timespec="seconds")
            con.execute("UPDATE b_job_run SET status='afbrudt', slut=?, fejl='Ingen livstegn – Fangarr blev formentlig genstartet' "
                        "WHERE status='kører' AND COALESCE(puls, start) < ?", (_nu(), graense))
            if con.execute("SELECT 1 FROM b_job_run WHERE status='kører'").fetchone():
                return None
            return con.execute("INSERT INTO b_job_run (type, start, puls, status) VALUES (?,?,?,'kører')", (typ, _nu(), _nu())).lastrowid
    finally:
        con.close()


def _job_puls(rid, **cols):
    sets = ", ".join(f"{k}=?" for k in cols)
    _run(f"UPDATE b_job_run SET puls=?{', ' + sets if sets else ''} WHERE id=?", (_nu(), *cols.values(), rid))


def _job_slut(rid, status, fejl="", **cols):
    sets = "".join(f", {k}=?" for k in cols)
    _run(f"UPDATE b_job_run SET slut=?, status=?, fejl=?{sets} WHERE id=?", (_nu(), status, fejl[:500], *cols.values(), rid))
    _besked(status, fejl)


def _besked(status, fejl):
    """Besked i Stream365 Drift efter to fejlede kørsler i træk – og 'i orden igen' bagefter. Aldrig ved almindelige kørsler."""
    try:
        n = int(D["kv_get"]("buddy_fejl_i_traek") or 0)
    except (TypeError, ValueError):
        n = 0
    if status == "fejl":
        n += 1
        if n == 2 and D.get("telegram"):
            D["telegram"](f"🚨 Buddy – titelkataloget er fejlet to gange i træk\n\n{fejl[:300]}\n\nSe Fangarr › Guide › Buddy › Status.")
    elif status == "ok":
        if n >= 2 and D.get("telegram"):
            D["telegram"]("✅ Buddy – titelkataloget er i orden igen")
        n = 0
    D["kv_set"]("buddy_fejl_i_traek", str(n))


def koerer():
    graense = (datetime.datetime.now() - datetime.timedelta(seconds=PULS_DOED)).isoformat(timespec="seconds")
    return bool(_rows("SELECT 1 FROM b_job_run WHERE status='kører' AND COALESCE(puls, start) >= ?", (graense,)))


# ---------------------------------------------------------------- titelkataloget

def _gem_plex(rid, lib, rows):
    con = D["db"]()
    try:
        with con:
            for x in rows:
                con.execute("INSERT INTO b_title (kind, tmdb, title, year, plex_key, bibliotek, i_plex, set_run, status, created) VALUES (?,?,?,?,?,?,1,?,'ny',?) "
                            "ON CONFLICT(kind, tmdb) DO UPDATE SET title=excluded.title, year=excluded.year, plex_key=excluded.plex_key, "
                            "bibliotek=excluded.bibliotek, i_plex=1, set_run=excluded.set_run",
                            (x["kind"], x["tmdb"], x["title"], x["year"], x["plex_key"], lib["title"], rid, _nu()))
    finally:
        con.close()


def _gem_fakta(kind, tmdb, f):
    _run("UPDATE b_title SET facts=?, facts_at=?, tmdb_marks=?, fejl=0, fejl_tekst='', status=CASE WHEN status IN ('ny','sat_til_side') THEN 'fakta' ELSE status END "
         "WHERE kind=? AND tmdb=?", (titler.dumps(f), _nu(), titler.dumps(titler.marks(kind, f)), kind, tmdb))


def regn_om():
    """Regn TMDB-punkterne ud igen for alle titler med fakta ("Ny" afhænger af dagen i dag)."""
    con = D["db"]()
    n = 0
    try:
        rows = con.execute("SELECT kind, tmdb, facts, tmdb_marks FROM b_title WHERE facts IS NOT NULL").fetchall()
        with con:
            for r in rows:
                try:
                    ny = titler.dumps(titler.marks(r["kind"], json.loads(r["facts"])))
                except (TypeError, ValueError, KeyError):
                    continue
                if ny != r["tmdb_marks"]:
                    con.execute("UPDATE b_title SET tmdb_marks=? WHERE kind=? AND tmdb=?", (ny, r["kind"], r["tmdb"]))
                    n += 1
    finally:
        con.close()
    return n


class _Stoppet(Exception):
    pass


def koer(manuel=False):
    """Én kørsel af titelkataloget. Returnerer et kort resultat – eller None, hvis en anden kørsel er i gang."""
    with _lock:
        rid = _job_start("titler")
    if not rid:
        return None
    _stop.clear()
    res = {"plex": 0, "uden_tmdb": 0, "fakta": 0, "ukendt": 0, "ude": 0}
    try:
        S = indst()
        libs = [x for x in titler.plex_libraries() if S["libs"] is None or x["key"] in S["libs"]]
        if not libs:
            raise RuntimeError("Ingen biblioteker fundet i Plex (eller ingen er valgt)")
        for lib in libs:                                         # 1) titlerne fra Plex
            rows, uden = titler.plex_titles(lib, puls=lambda: _job_puls(rid))
            _gem_plex(rid, lib, rows)
            res["plex"] += len(rows)
            res["uden_tmdb"] += uden
        _run("UPDATE b_title SET i_plex=0 WHERE i_plex=1 AND set_run<>?", (rid,))      # kun når alle biblioteker er læst uden fejl
        res["ude"] = _rows("SELECT COUNT(*) n FROM b_title WHERE i_plex=0")[0]["n"]
        _job_puls(rid, titler=res["plex"])

        gammel = (datetime.datetime.now() - datetime.timedelta(days=titler.FAKTA_DAGE)).isoformat(timespec="seconds")
        nye = _rows("SELECT kind, tmdb FROM b_title WHERE i_plex=1 AND facts IS NULL AND status<>'sat_til_side' ORDER BY created")
        gamle = _rows("SELECT kind, tmdb FROM b_title WHERE i_plex=1 AND facts IS NOT NULL AND facts_at<? ORDER BY facts_at LIMIT ?", (gammel, titler.OPFRISK_MAX))
        i_traek = 0
        for i, t in enumerate(nye + gamle):                      # 2) fakta fra TMDB
            if _stop.is_set():
                raise _Stoppet()
            f, fejl = None, ""
            for forsoeg in range(3):                             # tre forsøg med stigende pause
                try:
                    f = titler.hent_fakta(t["kind"], t["tmdb"])
                    fejl = ""
                    break
                except Exception as e:
                    fejl = e.__class__.__name__
                    time.sleep(D.get("pause", titler.PAUSE) * (2 + 4 * forsoeg))
            if fejl:                                             # intet svar: titlen får ikke skylden
                i_traek += 1
                if i_traek >= titler.STOP_EFTER:
                    raise RuntimeError(f"TMDB (gennem Seerr) svarer ikke – {fejl}. Fortsætter ved næste kørsel.")
            elif f is None:                                      # TMDB kender ikke titlen
                i_traek = 0
                res["ukendt"] += 1
                _run("UPDATE b_title SET fejl=fejl+1, fejl_tekst='TMDB kender ikke titlen', status=CASE WHEN fejl+1>=? THEN 'sat_til_side' ELSE status END "
                     "WHERE kind=? AND tmdb=?", (titler.FEJL_MAX, t["kind"], t["tmdb"]))
            else:
                i_traek = 0
                res["fakta"] += 1
                _gem_fakta(t["kind"], t["tmdb"], f)
            if i % 20 == 0:
                _job_puls(rid)
            time.sleep(D.get("pause", titler.PAUSE))
        regn_om()                                                # 3) "Ny" følger kalenderen
        tekst = f"{res['plex']} titler i Plex · {res['fakta']} fik fakta"
        tekst += f" · {res['uden_tmdb']} uden TMDB-nummer" if res["uden_tmdb"] else ""
        tekst += f" · {res['ukendt']} kender TMDB ikke" if res["ukendt"] else ""
        _job_slut(rid, "ok", tekst, titler=res["plex"])
    except _Stoppet:                                             # stoppet med knappen: ikke en fejl, ingen besked
        _job_slut(rid, "afbrudt", f"Stoppet med knappen – {res['fakta']} fik fakta. Fortsætter ved næste kørsel.", titler=res["plex"])
    except Exception as e:
        _job_slut(rid, "fejl", str(e) or e.__class__.__name__, titler=res["plex"])
        if D.get("log"):
            try:
                D["log"].warning("Buddy: titelkataloget fejlede – %s", e.__class__.__name__)
            except Exception:
                pass
    return res


def loop():
    sidst = None
    while True:
        try:
            nu = datetime.datetime.now()
            if nu.hour == JOB_TIME and sidst != nu.date():
                sidst = nu.date()
                if indst()["job"]:
                    koer()
        except Exception:
            pass
        time.sleep(120)


def start():
    threading.Thread(target=loop, daemon=True, name="buddy").start()


# ---------------------------------------------------------------- til Fangarr

def _status():
    r = _rows("SELECT COUNT(*) alle, COALESCE(SUM(i_plex),0) i_plex, COALESCE(SUM(i_plex=1 AND facts IS NOT NULL),0) fakta, "
              "COALESCE(SUM(i_plex=1 AND facts IS NULL AND status<>'sat_til_side'),0) mangler, COALESCE(SUM(i_plex=1 AND status='sat_til_side'),0) til_side, "
              "COALESCE(SUM(i_plex=1 AND kind='movie'),0) film, COALESCE(SUM(i_plex=1 AND kind='tv'),0) serier FROM b_title")[0]
    return r


def fordeling():
    """Hvor mange titler rammer hvert punkt, Fangarr selv regner ud – til at vurdere grænserne i kataloget."""
    P = [p for p in katalog.PUNKTER if "tmdb" in p["kilde"]]
    tal = {p["key"]: {"film": 0, "serier": 0, "ved_ikke": 0, "ai": 0} for p in P}
    n = {"movie": 0, "tv": 0}
    udb = {k: {"kendt": 0, "mellem": 0, "overset": 0, "uden": 0} for k in ("movie", "tv")}
    for r in _rows("SELECT kind, tmdb_marks, facts FROM b_title WHERE i_plex=1 AND tmdb_marks IS NOT NULL"):
        try:
            m = json.loads(r["tmdb_marks"])
            u = titler.udbredelse(r["kind"], json.loads(r["facts"] or "{}"))
        except (TypeError, ValueError):
            continue
        n[r["kind"]] += 1
        udb[r["kind"]][u or "uden"] += 1
        for p in P:
            k = p["key"]
            if k not in m:
                tal[k]["ai"] += 1
            elif m[k] is None:
                tal[k]["ved_ikke"] += 1
            elif m[k] > 0:
                tal[k]["film" if r["kind"] == "movie" else "serier"] += 1
    return {"film": n["movie"], "serier": n["tv"], "punkter": [{"key": p["key"], "nr": p["nr"], "navn": p["navn"], **tal[p["key"]]} for p in P],
            "udbredelse": {"version": katalog.UDBREDELSE_VERSION, "graenser": katalog.UDBREDELSE, "film": udb["movie"], "serier": udb["tv"]}}


def titel(kind, tmdb):
    r = _rows("SELECT * FROM b_title WHERE kind=? AND tmdb=?", (kind, int(tmdb)))
    if not r:
        return None
    r = r[0]
    f = json.loads(r["facts"]) if r["facts"] else None
    m = json.loads(r["tmdb_marks"]) if r["tmdb_marks"] else {}
    ai = set(katalog.ai_keys(kind))
    punkter = []
    for p in katalog.PUNKTER:
        k = p["key"]
        if k in m:
            v, tilstand = m[k], ("ved_ikke" if m[k] is None else "tmdb")
        elif k in ai:
            v, tilstand = None, "ai"                              # afventer AI (1c)
        else:
            v, tilstand = None, ("mangler" if not f else "ved_ikke")
        punkter.append({"key": k, "nr": p["nr"], "navn": p["navn"], "gruppe": p["gruppe"], "v": v, "tilstand": tilstand})
    return {"kind": kind, "tmdb": r["tmdb"], "title": r["title"], "year": r["year"], "bibliotek": r["bibliotek"], "i_plex": bool(r["i_plex"]),
            "status": r["status"], "fejl": r["fejl"], "fejl_tekst": r["fejl_tekst"] or "", "facts_at": r["facts_at"], "fakta": f, "punkter": punkter,
            "grupper": [{"key": g, "navn": n} for g, n in katalog.GRUPPER]}


def overblik():
    P = punkter()
    con = D["db"]()
    try:
        mode = con.execute("PRAGMA journal_mode").fetchone()[0]
        titler = con.execute("SELECT COUNT(*) FROM b_title").fetchone()[0]
    finally:
        con.close()
    grupper = [{"key": g, "navn": navn, "note": katalog.GRUPPE_NOTE.get(g, ""), "punkter": [p for p in P if p["gruppe"] == g]} for g, navn in katalog.GRUPPER]
    return {"etape": ETAPE, "katalog_version": katalog.KATALOG_VERSION, "antal": len(P),
            "ai_film": len(katalog.ai_keys("movie")), "ai_serie": len(katalog.ai_keys("tv")),
            "grupper": grupper, "advarsler": katalog.ADVARSLER, "advarsel_note": katalog.ADVARSEL_NOTE,
            "ekstra": katalog.EKSTRA, "ekstra_note": katalog.EKSTRA_NOTE, "regler": katalog.AI_REGLER,
            "skala": [{"v": 0, "t": "ikke til stede"}, {"v": 0.3, "t": "i begrænset omfang"}, {"v": 0.6, "t": "tydeligt til stede"},
                      {"v": 1, "t": "centralt for titlen"}, {"v": None, "t": "for lidt at gå ud fra"}],
            "titler": titler, "db": {"journal_mode": mode}, "status": _status(), "koerer": koerer(), "indst": indst(),
            "koersler": _rows("SELECT * FROM b_job_run ORDER BY id DESC LIMIT 10"), "job_time": JOB_TIME}


@admin.get("")
def a_overblik():
    return overblik()


@admin.get("/biblioteker")
def a_biblioteker():
    S = indst()
    try:
        libs = titler.plex_libraries()
    except Exception as e:
        raise HTTPException(502, f"Plex svarer ikke ({e.__class__.__name__})")
    return {"biblioteker": [{**x, "valgt": S["libs"] is None or x["key"] in S["libs"]} for x in libs]}


@admin.get("/fordeling")
def a_fordeling():
    return fordeling()


@admin.post("/indstillinger")
async def a_indst(request: Request):
    return gem_indst(await request.json())


@admin.post("/koer")
def a_koer():
    if koerer():
        raise HTTPException(409, "En kørsel er allerede i gang")
    threading.Thread(target=koer, kwargs={"manuel": True}, daemon=True, name="buddy-koer").start()
    return {"ok": True}


@admin.post("/stop")
def a_stop():
    _stop.set()
    return {"ok": True}


@admin.get("/titler")
def a_titler(q: str = "", vis: str = ""):
    hvor, args = ["1=1"], []
    if q.strip():
        hvor.append("title LIKE ?")
        args.append(f"%{q.strip()}%")
    if vis == "til_side":
        hvor.append("status='sat_til_side'")
    elif vis == "mangler":
        hvor.append("facts IS NULL AND status<>'sat_til_side' AND i_plex=1")
    elif vis == "ude":
        hvor.append("i_plex=0")
    else:
        hvor.append("i_plex=1")
    return {"titler": _rows(f"SELECT kind, tmdb, title, year, bibliotek, status, i_plex, fejl_tekst, facts IS NOT NULL har_fakta FROM b_title WHERE {' AND '.join(hvor)} "
                            "ORDER BY title COLLATE NOCASE LIMIT 60", args)}


@admin.get("/titel/{kind}/{tmdb}")
def a_titel(kind: str, tmdb: int):
    t = titel(kind, tmdb) if kind in ("movie", "tv") else None
    if not t:
        raise HTTPException(404, "Titlen står ikke i kataloget")
    return t


@admin.post("/titel/{kind}/{tmdb}/igen")
def a_titel_igen(kind: str, tmdb: int):
    """Hent fakta for én titel igen med det samme (også en, der er sat til side)."""
    if kind not in ("movie", "tv") or not _rows("SELECT 1 FROM b_title WHERE kind=? AND tmdb=?", (kind, tmdb)):
        raise HTTPException(404, "Titlen står ikke i kataloget")
    try:
        f = titler.hent_fakta(kind, tmdb)
    except Exception as e:
        raise HTTPException(502, f"TMDB (gennem Seerr) svarer ikke ({e.__class__.__name__})")
    if f is None:
        raise HTTPException(404, "TMDB kender ikke titlen")
    _gem_fakta(kind, tmdb, f)
    return titel(kind, tmdb)
