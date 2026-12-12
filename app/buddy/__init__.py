"""Buddy – personlige anbefalinger i guiden (planlagt 4. dec. 2026). Etape 1a (3.16.0), 1b (3.17.0) og 1c (3.18.0): fundamentet. Trin A (3.19.0): motoren (motor.py) og "Ligner" under Titler.

Plan: claude/buddy-teknisk-plan.md (version 2.1), claude/buddy-etape-1-byggeplan.md og claude/buddy-katalog.md i projektet.

1a: tabellerne og de 60 punkter.
1b: titelkataloget – et natjob (kl. 2) henter titlerne fra Plex og fakta fra TMDB (gennem Seerr) og regner de punkter ud,
    Fangarr selv kan. Jobstyring: lås mod dobbeltkørsel, genforsøg, jobstatus og besked i Stream365 Drift efter to fejl i træk.
1c: AI-mærkning (ai.py er det eneste sted, der taler med AI-udbyderen), AI-log, lofter i kroner og antal, "Slå AI fra" og modeltest.
    Der mærkes først, når Jesper har valgt en model under AI. Til AI'en sendes kun offentlige oplysninger om titler – aldrig noget om kunder.
Intet i guiden. Kunderne ser ingenting. Plex og TMDB læses kun.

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

from fastapi import APIRouter, Body, HTTPException, Request

from . import ai, bud, chat, chat_test, forside, gennemgang, guide, katalog, mere, motor, nylig, ordsort, profil, reality, ret, selvset, setreg, smag, titler

admin = APIRouter(prefix="/api/buddy")      # Fangarr (bag Authelia)
find_router = APIRouter(prefix="/api/konto/find")     # samme vej som Find og ønsk i guiden: /api/find/buddy og /api/find/buddyh (3.24.0)
router = APIRouter(prefix="/api/buddy/g")   # guiden (appen nyt) – kun med NYT_TOKEN, inde i Docker-netværket (3.23.0)
D = {}
ETAPE = "1c"
JOB_TIME = 2                 # natjobbet starter i denne time (containerens tid = dansk tid)
PULS_DOED = 15 * 60          # en kørsel uden livstegn i så mange sekunder regnes som afbrudt
_lock = threading.Lock()
_stop = threading.Event()


def setup(**deps):
    D.update(deps)
    titler.D.update(deps)
    ai.D.update(deps)
    motor.D.update(deps)
    ordsort.D.update(deps)
    reality.D.update(deps)
    smag.D.update(deps)
    forside.D.update(deps)
    nylig.D.update(deps)
    bud.D.update(deps)
    gennemgang.D.update(deps)
    chat.D.update(deps)
    setreg.D.update(deps)
    guide.D.update(deps)
    mere.D.update(deps)
    profil.D.update(deps)
    ret.D.update(deps)
    selvset.D.update(deps)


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
    _run("CREATE TABLE IF NOT EXISTS b_ai_test (kind TEXT NOT NULL, tmdb INTEGER NOT NULL, model TEXT NOT NULL, title TEXT, data TEXT, fejl TEXT, "
         "PRIMARY KEY (kind, tmdb, model))")
    for col, typ in (("bibliotek", "TEXT"), ("i_plex", "INTEGER DEFAULT 1"), ("set_run", "INTEGER DEFAULT 0"),
                     ("ekstra", "TEXT"), ("om", "INTEGER DEFAULT 0"), ("ai_fejl", "INTEGER DEFAULT 0")):
        if col not in cols:
            _run(f"ALTER TABLE b_title ADD COLUMN {col} {typ}")
    _run("CREATE INDEX IF NOT EXISTS b_title_title ON b_title (title)")
    ordsort.init()
    reality.init()
    guide.init()
    mere.init()
    profil.init()
    ret.init()
    selvset.init()
    setreg.init()
    bud.init()
    gennemgang.init()
    chat.init()
    chat_test.init()
    profil.D.update(ryd_profil=(selvset.ryd_profil, bud.ryd_profil, ret.ryd_profil), ryd_konto=(selvset.ryd_konto, bud.ryd_konto, ret.ryd_konto), set_tal=selvset.tal)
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
    def tal(k, std, lav=0.0):
        try:
            return max(lav, float(v.get(k, std)))
        except (TypeError, ValueError):
            return std
    return {"job": v.get("job", True) is not False, "libs": v.get("libs") if isinstance(v.get("libs"), list) else None,
            "ai": v.get("ai", True) is not False, "model": v.get("model") if v.get("model") in ai.MODELLER else "",
            "loft_dag": tal("loft_dag", 25.0), "loft_md": tal("loft_md", 150.0), "loft_nat": int(tal("loft_nat", 500)), "kurs": tal("kurs", ai.KURS, 1.0)}


def gem_indst(b):
    cur = indst()
    if "job" in b:
        cur["job"] = bool(b["job"])
    if "libs" in b:
        cur["libs"] = [str(x) for x in b["libs"]] if isinstance(b["libs"], list) else None
    if "ai" in b:
        cur["ai"] = bool(b["ai"])
    if "model" in b:
        if b["model"] and b["model"] not in ai.MODELLER:
            raise HTTPException(400, "ukendt model")
        cur["model"] = b["model"] or ""
    for k in ("loft_dag", "loft_md", "loft_nat", "kurs"):
        if k in b:
            try:
                x = float(str(b[k]).replace(",", "."))
            except (TypeError, ValueError):
                raise HTTPException(400, "Skriv et tal")
            if x < (1 if k == "kurs" else 0) or x > 100000:
                raise HTTPException(400, "Tallet er uden for det tilladte")
            cur[k] = int(x) if k == "loft_nat" else x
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
                if x.get("plex_afsnit"):
                    con.execute("UPDATE b_title SET plex_afsnit=?, plex_saesoner=?, plex_min=? WHERE kind=? AND tmdb=?",
                                (x.get("plex_afsnit"), x.get("plex_saesoner"), x.get("plex_min"), x["kind"], x["tmdb"]))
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


# ---------------------------------------------------------------- AI-mærkning (1c)

def forbrug():
    """AI-forbruget i kroner i dag og i denne måned, ud fra AI-loggen."""
    r = _rows("SELECT COALESCE(SUM(CASE WHEN substr(ts,1,10)=date('now','localtime') THEN pris_kr END),0) dag, "
              "COALESCE(SUM(CASE WHEN substr(ts,1,7)=strftime('%Y-%m',date('now','localtime')) THEN pris_kr END),0) md FROM b_ai_log")[0]
    return {"dag": r["dag"], "md": r["md"]}


def ai_klar(S=None):
    """Tom tekst, hvis AI'en må bruges lige nu – ellers årsagen."""
    S = S or indst()
    if not ai.noegle():
        return "Nøglen ANTHROPIC_API_KEY mangler i fangarr.env"
    if not S["ai"]:
        return "AI er slået fra"
    f = forbrug()
    if f["dag"] >= S["loft_dag"]:
        return f"Dagsloftet på {S['loft_dag']:g} kr. er nået"
    if f["md"] >= S["loft_md"]:
        return f"Månedsloftet på {S['loft_md']:g} kr. er nået"
    return ""


def _log_id():
    return _rows("SELECT COALESCE(MAX(id),0) n FROM b_ai_log")[0]["n"]


def _kr_siden(lid, formaal):
    return _rows("SELECT COALESCE(SUM(pris_kr),0) kr FROM b_ai_log WHERE id>? AND formaal=?", (lid, formaal))[0]["kr"]


def _bidder(rows):
    """Rækker → bidder a højst 5 titler af samme type, med fakta læst."""
    ud = []
    for kind in ("movie", "tv"):
        R = []
        for r in rows:
            if r["kind"] != kind:
                continue
            try:
                R.append({"kind": kind, "tmdb": r["tmdb"], "title": r.get("title") or "", "facts": json.loads(r["facts"])})
            except (TypeError, ValueError):
                continue
        ud += [R[i:i + ai.PR_KALD] for i in range(0, len(R), ai.PR_KALD)]
    return ud


def _gem_ai(model, res):
    con = D["db"]()
    try:
        with con:
            for (kind, tmdb), x in res.items():
                con.execute("UPDATE b_title SET ai_marks=?, advarsler=?, ekstra=?, kendskab=?, beskrivelse=?, model=?, prompt_version=?, katalog_version=?, "
                            "marked_at=?, om=0, ai_fejl=0 WHERE kind=? AND tmdb=?",
                            (titler.dumps(x["marks"]), titler.dumps(x["advarsler"]), titler.dumps(x["ekstra"]), x["kendskab"], x["beskrivelse"],
                             model, ai.PROMPT_VERSION, katalog.KATALOG_VERSION, _nu(), kind, tmdb))
    finally:
        con.close()


def maerket_i_dag():
    return _rows("SELECT COUNT(*) n FROM b_title WHERE substr(marked_at,1,10)=date('now','localtime')")[0]["n"]


def maerk(rid=None):
    """Mærk de titler, der mangler (eller er sat til at blive mærket om), med den valgte model – inden for lofterne.
    Returnerer {maerket, afvist, kr, stop}. Kaster RuntimeError, hvis udbyderen ikke svarer, og _Stoppet ved Stop-knappen."""
    S = indst()
    res = {"maerket": 0, "afvist": 0, "kr": 0.0, "stop": ""}
    if not S["model"]:
        res["stop"] = "Ingen model er valgt"
        return res
    rest = S["loft_nat"] - maerket_i_dag()
    if rest <= 0:
        res["stop"] = f"Loftet på {S['loft_nat']} mærkninger pr. døgn er nået"
        return res
    rows = _rows("SELECT kind, tmdb, title, facts FROM b_title WHERE i_plex=1 AND facts IS NOT NULL AND (ai_marks IS NULL OR om=1) AND COALESCE(ai_fejl,0)<? "
                 "ORDER BY om DESC, created, tmdb LIMIT ?", (titler.FEJL_MAX, rest))
    lid, i_traek, sidste = _log_id(), 0, ""
    try:
        for bid in _bidder(rows):
            if _stop.is_set():
                raise _Stoppet()
            res["stop"] = ai_klar(S)
            if res["stop"]:
                break
            try:
                ud, _ = ai.maerk_batch(bid, S["model"], kurs=S["kurs"])
            except ai.AIFejl as e:
                if e.kode == 200:                                # svaret blev afvist tre gange: titlerne får skylden
                    res["afvist"] += len(bid)
                    for t in bid:
                        _run("UPDATE b_title SET ai_fejl=COALESCE(ai_fejl,0)+1 WHERE kind=? AND tmdb=?", (t["kind"], t["tmdb"]))
                    continue
                i_traek += 1
                sidste = str(e)
                if e.kode in (400, 401, 403, 404) or i_traek >= 3:
                    raise RuntimeError(f"AI'en svarer ikke – {e}. Fortsætter ved næste kørsel.")
                continue
            i_traek = 0
            _gem_ai(S["model"], ud)
            res["maerket"] += len(ud)
            if rid:
                _job_puls(rid)
        if i_traek and not res["maerket"]:                       # få titler, og ingen af kaldene fik svar
            raise RuntimeError(f"AI'en svarer ikke – {sidste}. Fortsætter ved næste kørsel.")
    finally:
        res["kr"] = _kr_siden(lid, "maerkning")
    return res


def _ai_tekst(a):
    t = f"{a['maerket']} mærket af AI ({a['kr']:.2f} kr.)".replace(".", ",", 1) if a["maerket"] or a["kr"] else ""
    if a["afvist"]:
        t += (" · " if t else "") + f"{a['afvist']} afvist"
    if a["stop"]:
        t += (" · " if t else "") + a["stop"]
    return t


def koer_ai():
    """Kun AI-mærkningen (knappen Mærk nu). Samme lås som titelkataloget."""
    with _lock:
        rid = _job_start("ai")
    if not rid:
        return None
    _stop.clear()
    try:
        grund = ai_klar()
        if grund:
            raise RuntimeError(grund)
        a = maerk(rid)
        _job_slut(rid, "ok", _ai_tekst(a) or "Ingen titler mangler mærker", titler=a["maerket"])
        return a
    except _Stoppet:
        _job_slut(rid, "afbrudt", "Stoppet med knappen. Fortsætter ved næste kørsel.")
    except Exception as e:
        _job_slut(rid, "fejl", str(e) or e.__class__.__name__)
    return None


def koer_ord():
    """Sortér de nøgleord, der mangler (knappen under Nøgleord). Samme lås og samme lofter som al anden AI-brug."""
    with _lock:
        rid = _job_start("ord")
    if not rid:
        return None
    _stop.clear()
    try:
        S = indst()
        grund = ai_klar(S) or ("" if S["model"] else "Ingen model er valgt")
        if grund:
            raise RuntimeError(grund)
        o = ordsort.sorter(S["model"], S["kurs"], None, _stop.is_set, lambda n: _job_puls(rid, titler=n), lambda: ai_klar(S), _nu)
        tekst = f"{o['sorteret']} nøgleord sorteret · {o['kr']:.2f} kr."
        tekst += f" · {o['afvist']} fik intet brugbart svar" if o["afvist"] else ""
        tekst += f" · {o['tilbage']} mangler stadig" if o["tilbage"] else ""
        if o["grund"] == "stoppet":
            _job_slut(rid, "afbrudt", "Stoppet med knappen – " + tekst, titler=o["sorteret"])
        elif o["grund"] and not o["sorteret"]:
            raise RuntimeError(o["grund"])
        else:
            _job_slut(rid, "ok", tekst + (f" · stoppet: {o['grund']}" if o["grund"] else ""), titler=o["sorteret"])
        return o
    except Exception as e:
        _job_slut(rid, "fejl", str(e) or e.__class__.__name__)
    return None


def koer_reality():
    """Sortér de reality-serier, der mangler (knappen under I guiden). Samme lås og samme lofter som al anden AI-brug."""
    with _lock:
        rid = _job_start("reality")
    if not rid:
        return None
    _stop.clear()
    try:
        S = indst()
        grund = ai_klar(S) or ("" if S["model"] else "Ingen model er valgt")
        if grund:
            raise RuntimeError(grund)
        o = reality.sorter(S["model"], S["kurs"], None, _stop.is_set, lambda n: _job_puls(rid, titler=n), lambda: ai_klar(S), _nu)
        tekst = f"{o['sorteret']} reality-serier sorteret · {o['kr']:.2f} kr."
        tekst += f" · {o['afvist']} fik intet brugbart svar" if o["afvist"] else ""
        tekst += f" · {o['tilbage']} mangler stadig" if o["tilbage"] else ""
        if o["grund"] == "stoppet":
            _job_slut(rid, "afbrudt", "Stoppet med knappen – " + tekst, titler=o["sorteret"])
        elif o["grund"] and not o["sorteret"]:
            raise RuntimeError(o["grund"])
        else:
            _job_slut(rid, "ok", tekst + (f" · stoppet: {o['grund']}" if o["grund"] else ""), titler=o["sorteret"])
        motor._C["stempel"] = None                               # fravalgene regnes om
        return o
    except Exception as e:
        _job_slut(rid, "fejl", str(e) or e.__class__.__name__)
    return None


TEST_MAX = 60
SPAER = ("vold", "uhygge", "tung", "sex", "sprog")       # punkterne, "vis mig aldrig" kan spærre på


def test_titler():
    """De ca. 60 titler til modeltesten: kendte, nordiske, mellemkendte, nogle AI'en næppe kender, og titler med hård aldersgrænse. Samme udvalg hver gang."""
    R = []
    for r in _rows("SELECT kind, tmdb, title, facts FROM b_title WHERE i_plex=1 AND facts IS NOT NULL ORDER BY tmdb"):
        try:
            f = json.loads(r["facts"])
        except (TypeError, ValueError):
            continue
        R.append({**r, "n": f.get("stemmer") or 0, "nord": ai.er_nordisk(f),
                  "haard": (f.get("alder") or {}).get("US") in ("R", "NC-17", "TV-MA") or (f.get("alder") or {}).get("DK") in ("15", "16", "18")})
    top = lambda rows: sorted(rows, key=lambda x: -x["n"])
    film = [r for r in R if r["kind"] == "movie" and not r["nord"]]
    serier = [r for r in R if r["kind"] == "tv" and not r["nord"]]
    nord = [r for r in R if r["nord"]]
    valg = (top(film)[:12] + top(serier)[:4] + top([r for r in nord if r["kind"] == "movie"])[:8] + top([r for r in nord if r["kind"] == "tv"])[:4]
            + [r for r in nord if 5 <= r["n"] <= 60][:4] + [r for r in film if 250 <= r["n"] < 1000][:8] + [r for r in film if r["n"] < 30][:6]
            + top([r for r in film + serier if r["haard"]])[:26])            # 3.18.2: titler med hård aldersgrænse, så grænser og advarsler bliver prøvet
    set_, ud = set(), []
    for r in valg:
        if (r["kind"], r["tmdb"]) not in set_ and len(ud) < TEST_MAX:
            set_.add((r["kind"], r["tmdb"]))
            ud.append(r)
    return ud


def koer_test():
    """Modeltesten: de samme titler gennem alle modellerne. Resultatet lægges i b_ai_test – titlernes rigtige mærker røres ikke."""
    with _lock:
        rid = _job_start("test")
    if not rid:
        return None
    _stop.clear()
    S, n = indst(), 0
    try:
        rows = test_titler()
        if not rows:
            raise RuntimeError("Der er ingen titler med fakta at teste på")
        _run("DELETE FROM b_ai_test")
        D["kv_set"]("buddy_test_log", str(_log_id()))
        for model in ai.MODELLER:
            for bid in _bidder(rows):
                if _stop.is_set():
                    raise _Stoppet()
                grund = ai_klar(S)
                if grund:
                    raise RuntimeError(grund)
                fejl = ""
                try:
                    ud, _ = ai.maerk_batch(bid, model, formaal="modeltest", kurs=S["kurs"])
                except ai.AIFejl as e:
                    if e.kode in (0, 400, 401, 403, 404):
                        raise RuntimeError(f"AI'en svarer ikke – {e}")
                    ud = {}
                    fejl = str(e)
                for t in bid:
                    x = ud.get((t["kind"], t["tmdb"]))
                    _run("INSERT OR REPLACE INTO b_ai_test (kind, tmdb, model, title, data, fejl) VALUES (?,?,?,?,?,?)",
                         (t["kind"], t["tmdb"], model, t["title"], titler.dumps(x) if x else None, "" if x else fejl[:200]))
                    n += 1 if x else 0
                _job_puls(rid)
        _job_slut(rid, "ok", f"Modeltest: {len(rows)} titler gennem {len(ai.MODELLER)} modeller ({_kr_siden(int(D['kv_get']('buddy_test_log') or 0), 'modeltest'):.2f} kr.)", titler=len(rows))
    except _Stoppet:
        _job_slut(rid, "afbrudt", "Modeltesten blev stoppet med knappen.")
    except Exception as e:
        _job_slut(rid, "fejl", str(e) or e.__class__.__name__)
    return n


def test_resultat():
    """Modeltesten side om side: nøgletal pr. model, hvor enige modellerne er, og hver titel med begge sæt mærker."""
    rows = _rows("SELECT * FROM b_ai_test ORDER BY title COLLATE NOCASE, kind, tmdb")
    if not rows:
        return {"modeller": [], "titler": [], "enighed": None}
    try:
        lid = int(D["kv_get"]("buddy_test_log") or 0)
    except (TypeError, ValueError):
        lid = 0
    T, trin = {}, {v: i for i, v in enumerate(katalog.SKALA)}
    for r in rows:
        t = T.setdefault((r["kind"], r["tmdb"]), {"kind": r["kind"], "tmdb": r["tmdb"], "title": r["title"], "svar": {}})
        t["svar"][r["model"]] = json.loads(r["data"]) if r["data"] else {"fejl": r["fejl"] or "intet svar"}
    modeller = []
    for mid, m in ai.MODELLER.items():
        ok = [t["svar"][mid] for t in T.values() if mid in t["svar"] and "marks" in t["svar"][mid]]
        log = _rows("SELECT COALESCE(SUM(pris_kr),0) kr, COALESCE(SUM(ms),0) ms, COALESCE(SUM(fejl<>''),0) fejl, COALESCE(SUM(tokens_ind),0) ind, COALESCE(SUM(tokens_ud),0) ud "
                    "FROM b_ai_log WHERE id>? AND formaal='modeltest' AND model=?", (lid, mid))[0]
        vaerdier = [v for x in ok for v in x["marks"].values()]
        modeller.append({"id": mid, "navn": m["navn"], "titler": len(ok), "kr": log["kr"], "pr_1000": (log["kr"] / len(ok) * 1000) if ok else None,
                         "sek": round(log["ms"] / 1000), "afviste": log["fejl"], "tokens_ind": log["ind"], "tokens_ud": log["ud"],
                         "kendskab": (sum(x["kendskab"] for x in ok) / len(ok)) if ok else None,
                         "ved_ikke": (sum(v is None for v in vaerdier) / len(vaerdier)) if vaerdier else None})
    ens = taet = alle = g_ens = g_taet = g_alle = 0
    ids = list(ai.MODELLER)
    for t in T.values():
        A, B = t["svar"].get(ids[0]) or {}, t["svar"].get(ids[1]) or {}
        a, b = A.get("marks"), B.get("marks")
        t["forskelle"], t["spaerre"], t["adv"] = 0, [], []
        if not a or not b:
            continue
        for k in a:
            if k not in b:
                continue
            alle += 1
            g = k in SPAER
            g_alle += g
            if a[k] == b[k]:
                ens += 1
                taet += 1
                g_ens += g
                g_taet += g
            else:
                t["forskelle"] += 1
                if a[k] is not None and b[k] is not None and abs(trin[a[k]] - trin[b[k]]) == 1:
                    taet += 1
                    g_taet += g
            if g and ((a[k] or 0) >= katalog.SPAER_FRA) != ((b[k] or 0) >= katalog.SPAER_FRA):
                t["spaerre"].append(k)                           # den ene model ville spærre titlen, den anden ikke
        for k in (A.get("advarsler") or {}):
            x, y = A["advarsler"].get(k), (B.get("advarsler") or {}).get(k)
            if bool(x) != bool(y):
                t["adv"].append(k)                               # advarslen er sat hos den ene, ikke hos den anden
    TT = list(T.values())
    return {"modeller": modeller, "titler": TT,
            "enighed": {"ens": ens / alle, "taet": taet / alle, "punkter": alle,
                        "graenser": {"ens": g_ens / g_alle, "taet": g_taet / g_alle, "punkter": g_alle} if g_alle else None,
                        "spaerre": sum(len(t["spaerre"]) for t in TT), "spaerre_titler": sum(bool(t["spaerre"]) for t in TT),
                        "adv": sum(len(t["adv"]) for t in TT), "adv_titler": sum(bool(t["adv"]) for t in TT)} if alle else None}


def ai_overblik():
    S, f = indst(), forbrug()
    tal = _rows("SELECT COALESCE(SUM(ai_marks IS NOT NULL),0) maerket, COALESCE(SUM(facts IS NOT NULL AND ai_marks IS NULL AND COALESCE(ai_fejl,0)<?),0) mangler, "
                "COALESCE(SUM(COALESCE(ai_fejl,0)>=?),0) ai_fejl, COALESCE(SUM(om=1),0) om, "
                "COALESCE(SUM(ai_marks IS NOT NULL AND COALESCE(om,0)=0 AND (COALESCE(model,'')<>? OR COALESCE(prompt_version,0)<>? OR COALESCE(katalog_version,0)<>?)),0) foraeldet "
                "FROM b_title WHERE i_plex=1", (titler.FEJL_MAX, titler.FEJL_MAX, S["model"], ai.PROMPT_VERSION, katalog.KATALOG_VERSION))[0]
    pris = {}
    try:
        lid = int(D["kv_get"]("buddy_test_log") or 0)            # kun kald siden den seneste modeltest: ældre forsøg kan have kostet noget andet
    except (TypeError, ValueError):
        lid = 0
    for mid in ai.MODELLER:                                      # målt pris pr. titel, når modellen har været brugt
        r = _rows("SELECT COALESCE(SUM(pris_kr),0) kr, COALESCE(SUM(titler),0) n FROM b_ai_log WHERE model=? AND fejl='' AND id>?", (mid, lid))[0]
        pris[mid] = (r["kr"] / r["n"]) if r["n"] else None
    return {"noegle": bool(ai.noegle()), "indst": S, "forbrug": f, "tal": {**tal, "i_dag": maerket_i_dag()}, "klar": ai_klar(S),
            "modeller": [{"id": k, "navn": m["navn"], "ind": m["ind"], "ud": m["ud"], "pr_titel": pris[k]} for k, m in ai.MODELLER.items()],
            "prompt_version": ai.PROMPT_VERSION, "katalog_version": katalog.KATALOG_VERSION, "pr_kald": ai.PR_KALD, "koerer": koerer(),
            "har_test": bool(_rows("SELECT 1 FROM b_ai_test LIMIT 1")),
            "log": _rows("SELECT * FROM b_ai_log ORDER BY id DESC LIMIT 40")}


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
        har = {(t["kind"], t["tmdb"]) for t in nye + gamle}        # 3.21.0: film, hvor filmserien (TMDB's samling) ikke er hentet endnu. Rører ikke AI-mærkerne
        saml = [t for t in _rows("SELECT kind, tmdb FROM b_title WHERE i_plex=1 AND kind='movie' AND facts IS NOT NULL AND facts NOT LIKE '%\"samling\"%' "
                                 "ORDER BY facts_at LIMIT ?", (titler.SAMLING_MAX,)) if (t["kind"], t["tmdb"]) not in har]
        res["samling"] = len(saml)
        i_traek = 0
        for i, t in enumerate(nye + gamle + saml):               # 2) fakta fra TMDB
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
        if S["model"] and S["ai"] and ai.noegle():               # 4) AI-mærkning, når en model er valgt
            a = maerk(rid)
            res["ai"] = a["maerket"]
            tekst += (" · " + _ai_tekst(a)) if _ai_tekst(a) else ""
            if ordsort.kategorier() and not ai_klar(S):          # 5) nye nøgleord sorteres – kun når den første sortering er sat i gang af Jesper
                o = ordsort.sorter(S["model"], S["kurs"], ordsort.ORD_NAT, _stop.is_set, lambda n: _job_puls(rid), lambda: ai_klar(S), _nu)
                tekst += f" · {o['sorteret']} nye nøgleord sorteret" if o["sorteret"] else ""
            if reality.typer() and not ai_klar(S):               # 5b) nye reality-serier sorteres – kun når Jesper selv har sat den første sortering i gang
                o = reality.sorter(S["model"], S["kurs"], reality.NAT, _stop.is_set, lambda n: _job_puls(rid), lambda: ai_klar(S), _nu)
                tekst += f" · {o['sorteret']} nye reality-serier sorteret" if o["sorteret"] else ""
        try:                                                     # 5d) Buddy-samtaler ældre end 14 dage slettes (3.44.0)
            chat.ryd()
            n = chat.lyd_koer(stop=_stop.is_set)                  # 5e) lydsporenes sprog for familiefilm og animation (3.45.0)
            tekst += f" · lydspor hentet for {n} titler" if n else ""
        except Exception as e:
            D["log"].warning("Buddy: gamle samtaler kunne ikke slettes (%s)", e.__class__.__name__)
        try:                                                     # 5c) set-registeret: kontoens historik hentes igen for konti med Buddy (3.38.0)
            n = setreg.nat()
            tekst += f" · historik hentet for {n} konti" if n else ""
        except Exception as e:
            D["log"].warning("Buddy: kontoens historik kunne ikke hentes (%s)", e.__class__.__name__)
        try:                                                     # 6) målingen: blev forslagene set? Og oprydning af gamle linjer (3.23.0)
            guide.foelg_op()
            guide.ryd_op()
        except Exception as e:
            D["log"].warning("Buddy: målingen kunne ikke følges op (%s)", e.__class__.__name__)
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


def _varm():
    """3.40.1: smagen regnes ud på forhånd for de profiler, der bruger guiden – så ingen venter på den ved første visning."""
    try:
        from .. import hylder
        forside.D["plex_nyt"] = lambda: hylder.plex_new(forside.NYT_DAGE, size=forside.NYT_HENT)
        n = forside.varm_op(stop=_stop.is_set)
        if n and D.get("log"):
            D["log"].info("Buddy: smagen er regnet ud på forhånd for %d profil%s (%s)", n, "" if n == 1 else "er", forside.varm_tal())
    except Exception as e:
        if D.get("log"):
            D["log"].warning("Buddy: smagen kunne ikke regnes ud på forhånd (%s)", e.__class__.__name__)


VARM_VENT = 45                                                   # sekunder efter start, før smagen regnes ud på forhånd (None = aldrig – testene)


def loop():
    sidst = None
    if VARM_VENT is not None:
        time.sleep(VARM_VENT)                                    # lad Fangarr komme i gang først
        _varm()
    while True:
        try:
            nu = datetime.datetime.now()
            if nu.hour == JOB_TIME and sidst != nu.date():
                sidst = nu.date()
                if indst()["job"]:
                    koer()
                if VARM_VENT is not None:
                    _varm()                                      # kataloget kan være ændret: regn om nu, ikke når den første kunde kommer
        except Exception:
            pass
        time.sleep(120)


def start():
    threading.Thread(target=loop, daemon=True, name="buddy").start()


# ---------------------------------------------------------------- til Fangarr

def _status():
    r = _rows("SELECT COUNT(*) alle, COALESCE(SUM(i_plex),0) i_plex, COALESCE(SUM(i_plex=1 AND facts IS NOT NULL),0) fakta, "
              "COALESCE(SUM(i_plex=1 AND facts IS NULL AND status<>'sat_til_side'),0) mangler, COALESCE(SUM(i_plex=1 AND status='sat_til_side'),0) til_side, "
              "COALESCE(SUM(i_plex=1 AND kind='movie'),0) film, COALESCE(SUM(i_plex=1 AND kind='tv'),0) serier, "
              "COALESCE(SUM(i_plex=1 AND ai_marks IS NOT NULL),0) maerket FROM b_title")[0]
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
    ai_k = set(katalog.ai_keys(kind))
    am = json.loads(r["ai_marks"]) if r["ai_marks"] else None
    punkter = []
    for p in katalog.PUNKTER:
        k = p["key"]
        if k in m and not (m[k] is None and am and k in am):     # TMDB's værdi går forud for AI'ens
            v, tilstand = m[k], ("ved_ikke" if m[k] is None else "tmdb")
        elif k in ai_k and am is not None and k in am:
            v, tilstand = am[k], ("ai_ved_ikke" if am[k] is None else "ai_sat")
        elif k in ai_k:
            v, tilstand = None, "ai"                              # afventer AI
        else:
            v, tilstand = None, ("mangler" if not f else "ved_ikke")
        punkter.append({"key": k, "nr": p["nr"], "navn": p["navn"], "gruppe": p["gruppe"], "v": v, "tilstand": tilstand})
    return {"kind": kind, "tmdb": r["tmdb"], "title": r["title"], "year": r["year"], "bibliotek": r["bibliotek"], "i_plex": bool(r["i_plex"]),
            "status": r["status"], "fejl": r["fejl"], "fejl_tekst": r["fejl_tekst"] or "", "facts_at": r["facts_at"], "fakta": f, "punkter": punkter,
            "ai": None if am is None else {"kendskab": r["kendskab"], "beskrivelse": r["beskrivelse"] or "", "model": r["model"], "marked_at": r["marked_at"],
                                           "prompt_version": r["prompt_version"], "katalog_version": r["katalog_version"], "om": bool(r["om"]),
                                           "ekstra": [{"navn": e["navn"], "v": (json.loads(r["ekstra"] or "{}")).get(e["key"])} for e in katalog.EKSTRA],
                                           "advarsler": [{"navn": a["navn"], "v": (json.loads(r["advarsler"] or "{}")).get(a["key"])} for a in katalog.ADVARSLER]},
            "ai_fejl": r["ai_fejl"] or 0,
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
    elif vis == "maerket":                                       # 3.18.3: de senest mærkede først
        hvor.append("i_plex=1 AND ai_marks IS NOT NULL")
    elif vis == "lavt":
        hvor.append("i_plex=1 AND ai_marks IS NOT NULL AND kendskab<0.4")
    elif vis == "ikke_maerket":
        hvor.append("i_plex=1 AND facts IS NOT NULL AND ai_marks IS NULL")
    elif vis == "ai_fejl":
        hvor.append("i_plex=1 AND COALESCE(ai_fejl,0)>0 AND ai_marks IS NULL")
    else:
        hvor.append("i_plex=1")
    orden = "marked_at DESC, title COLLATE NOCASE" if vis in ("maerket", "lavt") else "title COLLATE NOCASE"
    hv = " AND ".join(hvor)
    return {"antal": _rows(f"SELECT COUNT(*) n FROM b_title WHERE {hv}", args)[0]["n"],
            "titler": _rows("SELECT kind, tmdb, title, year, bibliotek, status, i_plex, fejl_tekst, facts IS NOT NULL har_fakta, ai_marks IS NOT NULL maerket, "
                            f"kendskab, model, marked_at, COALESCE(ai_fejl,0) ai_fejl FROM b_title WHERE {hv} ORDER BY {orden} LIMIT 60", args)}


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


@admin.get("/ai")
def a_ai():
    return ai_overblik()


@admin.post("/ai/maerk")
def a_ai_maerk():
    if koerer():
        raise HTTPException(409, "En kørsel er allerede i gang")
    S = indst()
    if not S["model"]:
        raise HTTPException(400, "Vælg en model først")
    grund = ai_klar(S)
    if grund:
        raise HTTPException(400, grund)
    threading.Thread(target=koer_ai, daemon=True, name="buddy-ai").start()
    return {"ok": True}


# ---------------------------------------------------------------- 3.23.0: Buddy i guiden – tænd/sluk og måling (trin B1a)

def _guide_ud():
    s = guide.indst()
    valgt = {int(k) for k in s["konti"]}
    return {**s, "plex_konti": guide.plex_konti(), "ukendte": sorted(valgt - {k["uid"] for k in guide.plex_konti()}),
            "steder": guide.STEDER, "typer": guide.TYPER, "mere": {**mere.indst(), "min_lighed": mere.MIN_LIGHED, "min_antal": mere.MIN_ANTAL, "straf_point": mere.STRAF,
                                                                   "straf_bed": mere.STRAF_BED, "straf_stemmer": mere.STRAF_STEMMER, "miljoe": mere.miljoe_uden_sprog()},
            "profiler": profil.oversigt(), "profil_max": profil.MAX, "koder": ret.konti_med_kode(), "godk_venter": ret.venter_alle(), "fravalg": selvset.fravalg_tal(), "reality": a_reality()}


@admin.get("/guide")
def a_guide():
    return _guide_ud()


@admin.post("/guide")
def a_guide_gem(body: dict = Body(default={})):
    guide.gem(body)
    if isinstance(body.get("mere"), dict):
        mere.gem(body["mere"])
    return _guide_ud()


@admin.post("/guide/forfra")
def a_guide_forfra(body: dict = Body(default={})):
    """Testværktøj: slet kontoens profiler, så guiden begynder forfra med "Hvem ser?". Kun for konti med testværktøjer."""
    if not guide.er_test(body.get("uid")):
        raise HTTPException(400, "Start forfra kan kun bruges på en konto med testværktøjer.")
    n = profil.start_forfra(body.get("uid"))
    return {**_guide_ud(), "slettet": n}


@admin.post("/guide/kode")
def a_guide_kode(body: dict = Body(default={})):
    """3.60.0: kunden har glemt admin-koden. Koden fjernes; profilerne og deres rettigheder bliver, og kunden vælger en ny kode under Ret profiler."""
    if not ret.har_kode(body.get("uid")):
        raise HTTPException(400, "Kontoen har ingen admin-kode.")
    ret.nulstil_kode(body.get("uid"))
    return _guide_ud()


@admin.get("/maaling")
def a_maaling(dage: int = 30):
    return guide.oversigt(dage)


def _nyt(req: Request):
    """Kun guiden må spørge: samme hemmelige nøgle som Min konto og Find og ønsk. Uden nøgle findes adresserne ikke (404)."""
    D["nyt_check"](req)


@router.post("/status")
def g_status(req: Request, body: dict = Body(default={})):
    _nyt(req)
    uid = body.get("uid")
    return {"on": guide.er_til(uid), "test": guide.er_test(uid)}


@router.post("/haendelse")
def g_haendelse(req: Request, body: dict = Body(default={})):
    """Guiden melder, at en række har været på skærmen, eller at kunden trykkede. Svarer altid ok – guiden skal aldrig vise en fejl for måling."""
    _nyt(req)
    kind = body.get("kind") if body.get("kind") in ("movie", "tv") else None
    return {"ok": guide.haendelse(body.get("uid"), body.get("liste"), str(body.get("type") or ""), kind, body.get("tmdb"))}


@find_router.post("/buddy")
def f_buddy(req: Request, body: dict = Body(default={})):
    """Titelkortet i guiden: Fortsæt filmserien og Mere som denne. En konto uden Buddy får {"on": false} og ser kortet som før."""
    _nyt(req)
    try:
        pid = profil.gyldig_pid(body.get("uid"), body.get("pid"))
        ud = mere.for_guiden(body.get("uid"), body.get("type"), body.get("id"), pid=pid)
        if ud.get("on") and pid:                                 # 3.39.0: titelkortet har "Har set den" – her er profilens tilstand for titlen
            ud["set"] = setreg.tilstand(body.get("uid"), pid, body.get("type"), body.get("id"))
            ud["kan_set"] = True
        return ud
    except Exception as e:                                       # Buddy må aldrig vælte titelkortet
        D["log"].warning("Buddy: Mere som denne fejlede (%s)", e.__class__.__name__)
        return {"on": False}


@find_router.post("/profil")
def f_profil(req: Request, body: dict = Body(default={})):
    """Hvem ser? – kontoens profiler, og opret/omdøb/slet. Kontoen er altid den, guiden har logget ind (uid kommer fra guidens session)."""
    _nyt(req)
    return profil.for_guiden(body.get("uid"), str(body.get("hvad") or ""), body.get("navn"), body.get("pid"), body)


@find_router.post("/selvset")
def f_selvset(req: Request, body: dict = Body(default={})):
    """Hvad har du selv set? – titler fra kontoens historik, som profilen bekræfter. Profilen kontrolleres mod kontoen."""
    _nyt(req)
    if str(body.get("hvad") or "") == "forslag":
        # 3.34.1: de tre første forslag hentes for sig. I 3.34.0 kom de i samme svar som "Det har jeg lært", og fordi smagen først skal regnes ud,
        # kom begge dele et par sekunder for sent – slutskærmen var forladt forinden (Jesper 6. dec.)
        if not guide.er_til(body.get("uid")):
            return {"on": False}
        return {"on": True, "forslag": forside.foerste(body.get("uid"), body.get("pid"))}
    return selvset.for_guiden(body.get("uid"), body.get("pid"), str(body.get("hvad") or ""), body.get("type"), body.get("id"), str(body.get("svar") or ""), body.get("on") is True,
                              fravalg=body.get("fravalg"), form=str(body.get("form") or ""))


@find_router.post("/bud")
def f_bud(req: Request, body: dict = Body(default={})):
    """3.39.0: Dine tre bud på guidens forside – dagens bud, "Har set den" og fortryd. Profilen kontrolleres mod kontoen."""
    _nyt(req)
    try:
        return bud.for_guiden(body.get("uid"), body.get("pid"), str(body.get("hvad") or ""), str(body.get("rolle") or ""), body.get("type"), body.get("id"),
                              foer=str(body.get("svar") or ""))
    except Exception as e:                                       # buddene må aldrig vælte forsiden
        D["log"].warning("Buddy: dine tre bud fejlede (%s)", e.__class__.__name__)
        return {"on": True, "bud": []}


@find_router.post("/gennemgang")
def f_gennemgang(req: Request, body: dict = Body(default={})):
    """3.41.0, trin S3: gennemgangen "Hvad har du selv set?" – næste hold, gem et hold, fortryd et hold. Profilen kontrolleres mod kontoen."""
    _nyt(req)
    try:
        return gennemgang.for_guiden(body.get("uid"), body.get("pid"), str(body.get("hvad") or ""), body.get("sete"), body.get("ikke"), body.get("spring"),
                                     str(body.get("at") or ""))
    except Exception as e:
        D["log"].warning("Buddy: gennemgangen fejlede (%s)", e.__class__.__name__)
        return {"on": True, "titler": [], "i_alt": 0, "rest": 0}


@find_router.post("/spoerg")
def f_spoerg(req: Request, body: dict = Body(default={})):
    """3.49.0, Buddy i søgefeltet (etape 2): ét spørgsmål fra guiden. Kun konti, der har Buddy; kontoen er altid den, guiden er logget ind som.
    Er AI slået fra eller over loftet, svares {"slukket": true}, og guiden viser almindelig søgning i stedet."""
    _nyt(req)
    try:
        uid = int(body.get("uid"))
    except (TypeError, ValueError):
        return {"on": False}
    if not guide.er_til(uid):
        return {"on": False}
    S = indst()
    if ai_klar(S):
        return {"on": True, "slukket": True}
    try:
        pid = int(body.get("pid") or 0)
    except (TypeError, ValueError):
        pid = 0
    try:
        r = chat.svar(uid, 0 if body.get("hele") else pid, body.get("tekst"), body.get("chat"), None, "", S["kurs"])
        return chat.til_guiden(r)
    except Exception as e:
        D["log"].warning("Buddy: spørgsmålet fra guiden fejlede (%s)", e.__class__.__name__)
        return {"on": True, "fejl": True, "tekst": "", "trin": [], "kort": [], "links": [], "handlinger": [], "forslag": []}


@find_router.post("/nylig")
def f_nylig(req: Request, body: dict = Body(default={})):
    """3.35.0: linjen under søgefeltet – hvad der er kommet på Stream365 det seneste døgn."""
    _nyt(req)
    return nylig.for_guiden(body.get("uid"))


@find_router.post("/buddyh")
def f_buddyh(req: Request, body: dict = Body(default={})):
    _nyt(req)
    kind = body.get("type") if body.get("type") in ("movie", "tv") else None
    return {"ok": guide.haendelse(body.get("uid"), body.get("liste"), str(body.get("hvad") or ""), kind, body.get("id"))}


@admin.get("/ord")
def a_ord(kat: str = "", q: str = "", mindst: int = 1):
    S = indst()
    tael = ordsort.alle_ord()
    ov = ordsort.oversigt(tael)
    return {**ov, "liste": ordsort.liste(kat, q, max(1, mindst), 300, tael), "model": S["model"], "model_navn": (ai.MODELLER.get(S["model"]) or {}).get("navn", ""),
            "skoen_kr": round(ordsort.skoen_kr(ov["mangler"], S["model"], S["kurs"]), 2) if S["model"] else None,
            "klar": ai_klar(S) or ("" if S["model"] else "Vælg en model under AI først"), "koerer": koerer(),
            "valg": [{"key": k, "navn": n, "taeller": bool(p)} for _, k, n, p, _ in ordsort.KAT]}


@admin.post("/ord/sorter")
def a_ord_sorter():
    if koerer():
        raise HTTPException(409, "En kørsel er allerede i gang")
    S = indst()
    if not S["model"]:
        raise HTTPException(400, "Vælg en model under AI først")
    grund = ai_klar(S)
    if grund:
        raise HTTPException(400, grund)
    threading.Thread(target=koer_ord, daemon=True, name="buddy-ord").start()
    return {"ok": True}


@admin.get("/smag")
def a_smag(pid: str = "", test: str = ""):
    """Trin C1d: de tre måder at regne en profils smag ud på, side om side – for en rigtig profil eller en fast testprofil."""
    r = smag.for_fangarr(pid if pid != "" else None, test)
    h = r.get("hvem") or {}
    if h.get("pid") and not r.get("grund"):      # 3.35.0: hvorfor profilen får – eller ikke får – "Nyt, som passer til dig"
        from .. import hylder
        konto = next((p["konto"] for p in r.get("profiler") or [] if p["pid"] == h["pid"]), None)
        if konto is not None:
            r["nyt"] = forside.nyt_status(konto, h["pid"], lambda: hylder.plex_new(forside.NYT_DAGE, size=forside.NYT_HENT))
    return r


@admin.get("/bud")
def a_bud(pid: str = "", dage: int = 7, hent: int = 0):
    """3.37.0: dine tre bud, trin 1 – profilens bud for i dag og de næste dage, med kandidaterne bag. Kun til Fangarr; intet gemmes.
    3.38.0: med set-registeret – hent=1 henter kontoens historik hos Tautulli igen først."""
    return bud.for_fangarr(pid, dage, bool(hent))


@admin.post("/chat")
def a_chat(body: dict = Body(default={})):
    """3.44.0: Prøv Buddy – ét spørgsmål, som en profil ville stille det i guiden. Kun til Fangarr; guiden har ingen skærm endnu.
    hele=1 spørger som hele husstanden (kontoen bag profilen)."""
    try:
        pid = int(body.get("pid"))
    except (TypeError, ValueError):
        raise HTTPException(400, "Vælg en profil.") from None
    konto = next((p["konto"] for p in smag.for_fangarr(pid).get("profiler") or [] if p["pid"] == pid), None)
    if konto is None:
        raise HTTPException(404, "Profilen findes ikke.")
    S = indst()
    r = chat.svar(konto, 0 if body.get("hele") else pid, body.get("tekst"), body.get("chat"), str(body.get("model") or ""), ai_klar(S), S["kurs"])
    r["brugt_i_dag"], r["loft"] = chat.brugt_i_dag(konto), chat.MAX_DOEGN
    return r


def _chat_konto(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        raise HTTPException(400, "Vælg en profil.") from None
    konto = next((p["konto"] for p in smag.for_fangarr(pid).get("profiler") or [] if p["pid"] == pid), None)
    if konto is None:
        raise HTTPException(404, "Profilen findes ikke.")
    return konto, pid


@admin.get("/chat/lyd")
def a_chat_lyd():
    """3.45.0: hvor mange familiefilm og animationstitler vi kender lydsporene på (til kravet "dansk tale")."""
    return chat.lyd_status()


@admin.post("/chat/lyd")
def a_chat_lyd_start():
    if not chat.lyd_start():
        raise HTTPException(409, "Hentningen kører allerede.")
    return chat.lyd_status()


@admin.get("/chat/test")
def a_chat_test(runde: str = "", facit: int = 0):
    return chat_test.resultat(runde or None, bool(facit))


@admin.post("/chat/test")
def a_chat_test_start(body: dict = Body(default={})):
    """Blindtesten: 20 spørgsmål til begge modeller som den valgte profil. Kører i baggrunden og koster rigtige AI-penge."""
    konto, pid = _chat_konto(body.get("pid"))
    S = indst()
    grund = ai_klar(S)
    if grund:
        raise HTTPException(409, grund)
    liste = chat_test.egne(body.get("egne")) if body.get("egne") else None           # 3.49.3: stresstest med egne spørgsmål (ét pr. linje, >> mellem led i en samtale)
    if body.get("egne") and not liste:
        raise HTTPException(400, "Indsæt mindst ét spørgsmål.")
    runde = chat_test.start(konto, pid, S["kurs"], lambda: ai_klar(indst()), model=str(body.get("model") or "") or (next(iter(ai.MODELLER)) if liste else None), liste=liste)
    if not runde:
        raise HTTPException(409, "En test kører allerede.")
    return {"runde": runde}


@admin.post("/chat/test/dom")
def a_chat_test_dom(body: dict = Body(default={})):
    if not chat_test.doem(body.get("runde"), body.get("nr") or 0, body.get("dom")):
        raise HTTPException(404, "Spørgsmålet findes ikke i runden.")
    return {"ok": True}


@admin.get("/chat/log")
def a_chat_log(n: int = 40):
    return {"beskeder": chat.log(n), "modeller": list(ai.MODELLER), "slettes_efter_dage": chat.SLET_DAGE}


@admin.post("/smag/valg")
def a_smag_valg(body: dict = Body(default={})):
    if str(body.get("metode") or "") not in {m[0] for m in smag.METODER}:
        raise HTTPException(400, "Ukendt måde")
    return smag.gem(str(body["metode"]))


@admin.get("/reality")
def a_reality():
    S = indst()
    ov = reality.oversigt()
    return {**ov, "model": S["model"], "model_navn": (ai.MODELLER.get(S["model"]) or {}).get("navn", ""),
            "skoen_kr": round(reality.skoen_kr(ov["mangler"], S["model"], S["kurs"]), 2) if S["model"] else None,
            "klar": ai_klar(S) or ("" if S["model"] else "Vælg en model under AI først"), "koerer": koerer()}


@admin.post("/reality/sorter")
def a_reality_sorter():
    if koerer():
        raise HTTPException(409, "En kørsel er allerede i gang")
    S = indst()
    if not S["model"]:
        raise HTTPException(400, "Vælg en model under AI først")
    grund = ai_klar(S)
    if grund:
        raise HTTPException(400, grund)
    threading.Thread(target=koer_reality, daemon=True, name="buddy-reality").start()
    return {"ok": True}


@admin.post("/reality/ret")
def a_reality_ret(body: dict = Body(default={})):
    kind, typ = str(body.get("kind") or ""), str(body.get("type") or "")
    try:
        tmdb = int(body.get("tmdb"))
    except (TypeError, ValueError):
        raise HTTPException(400, "Ukendt serie")
    if typ not in reality.NAVN or not any((x["kind"], x["tmdb"]) == (kind, tmdb) for x in reality.serier()):
        raise HTTPException(400, "Ukendt serie eller type")
    reality.gem({(kind, tmdb): typ}, "jesper", "", _nu())
    motor._C["stempel"] = None
    return a_reality()


@admin.post("/ord/ret")
def a_ord_ret(body: dict = Body(default={})):
    o, kat = str(body.get("ord") or "").strip().lower(), str(body.get("kategori") or "")
    if not o or kat not in ordsort.NAVN:
        raise HTTPException(400, "Ukendt ord eller kategori")
    ordsort.gem({o: kat}, "jesper", "", _nu())
    return {"ok": True}


@admin.post("/ai/test")
def a_ai_test():
    if koerer():
        raise HTTPException(409, "En kørsel er allerede i gang")
    grund = ai_klar()
    if grund:
        raise HTTPException(400, grund)
    threading.Thread(target=koer_test, daemon=True, name="buddy-test").start()
    return {"ok": True}


@admin.get("/ai/test")
def a_ai_test_vis():
    return test_resultat()


@admin.post("/ai/om")
def a_ai_om():
    """Sæt de titler, der er mærket med en anden model, prompt eller katalogversion, til at blive mærket om. Sker kun, når Jesper trykker."""
    S = indst()
    if not S["model"]:
        raise HTTPException(400, "Vælg en model først")
    con = D["db"]()
    try:
        with con:
            n = con.execute("UPDATE b_title SET om=1 WHERE i_plex=1 AND ai_marks IS NOT NULL AND COALESCE(om,0)=0 AND "
                            "(COALESCE(model,'')<>? OR COALESCE(prompt_version,0)<>? OR COALESCE(katalog_version,0)<>?)",
                            (S["model"], ai.PROMPT_VERSION, katalog.KATALOG_VERSION)).rowcount
    finally:
        con.close()
    return {"antal": n}


@admin.post("/titel/{kind}/{tmdb}/maerk")
def a_titel_maerk(kind: str, tmdb: int):
    """Mærk én titel (igen) med det samme med den valgte model."""
    S = indst()
    r = _rows("SELECT kind, tmdb, title, facts FROM b_title WHERE kind=? AND tmdb=? AND facts IS NOT NULL", (kind, tmdb)) if kind in ("movie", "tv") else []
    if not r:
        raise HTTPException(404, "Titlen har ingen fakta endnu")
    if not S["model"]:
        raise HTTPException(400, "Vælg en model under AI først")
    grund = ai_klar(S)
    if grund:
        raise HTTPException(400, grund)
    try:
        ud, _ = ai.maerk_batch(_bidder(r)[0], S["model"], kurs=S["kurs"])
    except ai.AIFejl as e:
        raise HTTPException(502, f"AI'en gav ikke et brugbart svar ({e})")
    _gem_ai(S["model"], ud)
    return titel(kind, tmdb)


@admin.get("/motor")
def a_motor():
    return {"version": motor.MOTOR_VERSION, "metoder": motor.METODER, "grupper": [{"key": k, "navn": n} for k, n in motor.GRUPPER],
            "standard": motor.indst(), "start": {**motor.STD, "lag": dict(motor.LAG_STD)}, "punkter": len(motor._punkter()), "tillaeg_max": motor.TILLAEG_MAX}


@admin.post("/motor")
def a_motor_gem(b: dict = Body(...)):
    """Gem den regnemetode, de lag og de vægte, Jesper har valgt, som standard for Buddys motor."""
    if b.get("metode") not in [m["key"] for m in motor.METODER]:
        raise HTTPException(400, "ukendt metode")
    return motor.gem_indst(b["metode"], b.get("vaegte") or {}, _nu(), b.get("lag"))


@admin.post("/ligner/{kind}/{tmdb}")
def a_ligner(kind: str, tmdb: int, b: dict = Body(default={})):
    r = motor.ligner(kind, tmdb, b.get("metode"), b.get("vaegte"), bool(b.get("begge")), bool(b.get("lavt")), 10, b.get("lag")) if kind in ("movie", "tv") else None
    if r is None:
        raise HTTPException(404, "Titlen har ingen fakta endnu")
    return r


@admin.post("/sammenlign/{kind}/{tmdb}")
def a_sammenlign(kind: str, tmdb: int, b: dict = Body(default={})):
    """Samme titel i de fire udgaver af motoren (A, B, B+C, B+C+D) side om side."""
    r = motor.sammenlign(kind, tmdb, b.get("vaegte"), bool(b.get("begge")), bool(b.get("lavt")), (b.get("lag") or {}).get("tillaeg")) if kind in ("movie", "tv") else None
    if r is None:
        raise HTTPException(404, "Titlen har ingen fakta endnu")
    return r


@admin.post("/motor/rapport")
def a_motor_rapport(b: dict = Body(default={})):
    """Testrapporten som tekst: et bredt, fast testsæt af kendte titler i alle udgaver. Ekstra titler kan nævnes ved navn, én pr. linje."""
    T = motor.titler()
    navne = [x.strip().lower() for x in str(b.get("ekstra") or "").replace(";", "\n").split("\n") if x.strip()]
    ekstra, ukendt = [], []
    for n in navne:
        hit = sorted((t for t in T.values() if t["title"].lower() == n), key=lambda t: -t["stemmer"])
        if hit:
            ekstra.append((hit[0]["kind"], hit[0]["tmdb"]))
        else:
            ukendt.append(n)
    tekst = motor.rapport(ekstra, b.get("vaegte"), nu=_nu(), version=D.get("version") or "")
    if ukendt:
        tekst += "\nIkke fundet i kataloget (skriv titlen præcis, som den står under Titler): " + ", ".join(ukendt) + "\n"
    return {"tekst": tekst, "titler": len(motor.testsaet(ekstra)), "ukendt": ukendt}
