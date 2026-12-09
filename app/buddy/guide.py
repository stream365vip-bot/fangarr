"""Buddy i guiden – trin B1a (Fangarr 3.23.0): tænd/sluk pr. konto, nødbremse og måling.

Regler (Jesper, 5. dec. 2026):
- Buddy bygges kun til Jespers egen konto, til han siger til. Standard er SLUKKET for alle konti. Én knap slukker for alle.
- Motoren måles på rigtig brug: hvilke forslag blev vist, åbnet, lagt på listen, afvist, startet og set (Tautulli).
- Tautulli bruges kun til at måle Buddys egne forslag til en konto – aldrig til at lave forslag ud fra, hvad andre har set.
- Kunder ser aldrig noget om andre. Målingen er kun til Jesper, gemmer Plex-id og titel (ingen navne), og intet sendes til AI.
- Rå linjer slettes efter RAA_DAGE dage; tallene lagt sammen pr. måned og sted beholdes.

Sådan hænger det sammen: når Fangarr giver guiden en liste med forslag (fra B1b), gemmes listen her med et nummer
(ny_liste). Guiden melder tilbage med nummeret: "synlig", når rækken faktisk er på skærmen – ét kald pr. række, ikke pr. kort –
og derefter hvert tryk. Kun lister, der har været synlige, tæller som vist.
"""
import datetime
import json
import threading
import time

D = {}
STEDER = {"mere": "Mere som denne", "serie": "Fortsæt filmserien", "hylde": "Hylden Mere som …", "humoer": "Humørvalg", "nyt": "Nyt",
          "smag": "Rammer din smag", "nytdig": "Nyt, som passer til dig", "nu": "Du kan se nu", "start": "Dine første forslag",
          "bud_se": "Dine tre bud – Se nu", "bud_oensk": "Dine tre bud – Kan ønskes", "bud_joker": "Dine tre bud – Jokeren"}      # 3.34.0: forsidens hylder
TYPER = {"synlig": "Rækken var på skærmen", "aaben": "Åbnet", "plex": "Åbn i Plex", "liste": "Lagt på watchlisten", "afvis": "Ikke noget for mig",
         "forlad": "Forladt uden et tryk"}
RAA_DAGE = 180                     # så længe gemmes de rå linjer
FOELG_DAGE = 30                    # så længe efter et forslag holdes der øje med, om titlen bliver set
FAERDIG_PCT = 85                   # en film eller et afsnit er set færdigt fra så mange procent
I_GANG_AFSNIT = 2                  # en serie er "kommet i gang" fra så mange færdige afsnit (Gemini; nordiske miniserier har 4–6)
LISTE_MAX = 30                     # højst så mange titler i én liste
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
    return (D.get("nu") or (lambda: datetime.datetime.now()))().isoformat(timespec="seconds")


def init():
    con = D["db"]()
    try:
        with con:
            con.execute("CREATE TABLE IF NOT EXISTS b_liste (id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, uid INTEGER NOT NULL, sted TEXT NOT NULL,"
                        " anker_kind TEXT, anker_tmdb INTEGER, motor INTEGER, titler TEXT NOT NULL, synlig_at TEXT)")
            if "pid" not in {r[1] for r in con.execute("PRAGMA table_info(b_liste)").fetchall()}:
                con.execute("ALTER TABLE b_liste ADD COLUMN pid INTEGER")        # 3.25.0: målingen pr. profil (NULL = før profilerne, 0 = Hele familien)
            con.execute("CREATE INDEX IF NOT EXISTS b_liste_uid ON b_liste (uid, at)")
            con.execute("CREATE TABLE IF NOT EXISTS b_haendelse (id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, uid INTEGER NOT NULL, liste INTEGER NOT NULL,"
                        " type TEXT NOT NULL, kind TEXT, tmdb INTEGER)")
            con.execute("CREATE INDEX IF NOT EXISTS b_haendelse_liste ON b_haendelse (liste)")
            con.execute("CREATE TABLE IF NOT EXISTS b_fulgt (uid INTEGER NOT NULL, kind TEXT NOT NULL, tmdb INTEGER NOT NULL, vist_at TEXT NOT NULL, startet_at TEXT,"
                        " faerdig INTEGER DEFAULT 0, afsnit INTEGER DEFAULT 0, tjekket_at TEXT, PRIMARY KEY (uid, kind, tmdb))")
            con.execute("CREATE TABLE IF NOT EXISTS b_maal_sum (maaned TEXT NOT NULL, sted TEXT NOT NULL, lister INTEGER, vist INTEGER, aabnet INTEGER, plex INTEGER,"
                        " liste INTEGER, afvist INTEGER, startet INTEGER, faerdig INTEGER, PRIMARY KEY (maaned, sted))")
    finally:
        con.close()


# ---------------------------------------------------------------- tænd/sluk og nødbremse

def indst():
    try:
        s = json.loads(D["kv_get"]("buddy_guide") or "{}")
    except (TypeError, ValueError):
        s = {}
    konti = {}
    for k, v in (s.get("konti") or {}).items():
        try:
            konti[str(int(k))] = {"on": bool(v.get("on")), "test": bool(v.get("test")), "navn": str(v.get("navn") or "")[:60]}
            if v.get("forfra"):                                   # 3.25.0: testværktøjet "Start forfra" – guiden spørger "Hvem ser?" igen
                konti[str(int(k))]["forfra"] = str(v["forfra"])[:25]
        except (TypeError, ValueError, AttributeError):
            continue
    return {"slukket": bool(s.get("slukket")), "konti": konti}


def gem_raa(s):
    """Gem indstillingerne, som de er (bruges af profil.start_forfra)."""
    D["kv_set"]("buddy_guide", json.dumps({"slukket": bool(s.get("slukket")), "konti": s.get("konti") or {}}))


def gem(b):
    s = indst()
    if "slukket" in b:
        s["slukket"] = bool(b["slukket"])
    if isinstance(b.get("konti"), dict):
        ny = {}
        for k, v in b["konti"].items():
            try:
                uid = str(int(k))
            except (TypeError, ValueError):
                continue
            if isinstance(v, dict) and (v.get("on") or v.get("test")):
                ny[uid] = {"on": bool(v.get("on")), "test": bool(v.get("test")), "navn": str(v.get("navn") or "")[:60]}
                if (s["konti"].get(uid) or {}).get("forfra"):
                    ny[uid]["forfra"] = s["konti"][uid]["forfra"]
        s["konti"] = ny
    D["kv_set"]("buddy_guide", json.dumps(s))
    return s


def er_til(uid):
    """Har denne Plex-konto Buddy i guiden? Nødbremsen går forud for alt. Ukendt eller ulæseligt id = nej."""
    try:
        s = indst()
        return not s["slukket"] and bool((s["konti"].get(str(int(uid))) or {}).get("on"))
    except (TypeError, ValueError):
        return False


def er_test(uid):
    """Må kontoen se testværktøjerne (Hvorfor fik jeg den?)? Kun når Buddy også er slået til."""
    try:
        return er_til(uid) and bool((indst()["konti"].get(str(int(uid))) or {}).get("test"))
    except (TypeError, ValueError):
        return False


def plex_konti():
    """Plex-konti fra Tautulli (via Kunder) – til at vælge imellem i Fangarr."""
    try:
        return _rows("SELECT user_id uid, COALESCE(NULLIF(friendly_name,''), username, '') navn FROM k_plex WHERE user_id IS NOT NULL ORDER BY navn COLLATE NOCASE")
    except Exception:
        return []


# ---------------------------------------------------------------- lister og hændelser

def ny_liste(uid, sted, titler, anker=None, motor=0, pid=None):
    """Gem en liste med forslag, som guiden er ved at vise. titler = [(kind, tmdb), …] i den viste rækkefølge.
    Returnerer listens nummer – eller 0, hvis kontoen ikke har Buddy (så gemmes intet)."""
    if sted not in STEDER or not er_til(uid) or not titler:
        return 0
    t = [[k, int(m)] for k, m in list(titler)[:LISTE_MAX] if k in ("movie", "tv")]
    if not t:
        return 0
    return _run("INSERT INTO b_liste (at, uid, sted, anker_kind, anker_tmdb, motor, titler, pid) VALUES (?,?,?,?,?,?,?,?)",
                (_nu(), int(uid), sted, anker[0] if anker else None, int(anker[1]) if anker else None, int(motor or 0), json.dumps(t), pid))


def _rate_ok(uid, n=120, secs=600):
    now = time.time()
    with _rate_lock:
        ts = [t for t in _rate.get(uid, []) if now - t < secs]
        ok = len(ts) < n
        if ok:
            ts.append(now)
        _rate[uid] = ts
        return ok


def haendelse(uid, liste, typ, kind=None, tmdb=None):
    """Gem ét tryk fra guiden. Afvises stille, hvis kontoen ikke har Buddy, listen ikke er kontoens, eller titlen ikke stod på listen.
    Returnerer True, når noget blev gemt."""
    try:
        uid, liste = int(uid), int(liste)
    except (TypeError, ValueError):
        return False
    if typ not in TYPER or not er_til(uid) or not _rate_ok(uid):
        return False
    r = _rows("SELECT uid, titler, synlig_at FROM b_liste WHERE id=?", (liste,))
    if not r or r[0]["uid"] != uid:
        return False
    nu = _nu()
    if typ in ("synlig", "forlad"):
        if typ == "synlig":
            if r[0]["synlig_at"]:
                return False
            _run("UPDATE b_liste SET synlig_at=? WHERE id=?", (nu, liste))
        elif _rows("SELECT 1 FROM b_haendelse WHERE liste=? AND type='forlad'", (liste,)):
            return False
        _run("INSERT INTO b_haendelse (at, uid, liste, type) VALUES (?,?,?,?)", (nu, uid, liste, typ))
        return True
    try:
        tmdb = int(tmdb)
    except (TypeError, ValueError):
        return False
    if [kind, tmdb] not in json.loads(r[0]["titler"]):
        return False
    if _rows("SELECT 1 FROM b_haendelse WHERE liste=? AND type=? AND kind=? AND tmdb=?", (liste, typ, kind, tmdb)):
        return False                                             # samme tryk på samme titel i samme liste tæller én gang
    if not r[0]["synlig_at"]:
        _run("UPDATE b_liste SET synlig_at=? WHERE id=?", (nu, liste))      # et tryk beviser, at rækken var på skærmen
    _run("INSERT INTO b_haendelse (at, uid, liste, type, kind, tmdb) VALUES (?,?,?,?,?,?)", (nu, uid, liste, typ, kind, tmdb))
    return True


def afviste(uid):
    """De titler, kontoen har sagt "Ikke noget for mig" til – de vises ikke som forslag igen."""
    try:
        return {(r["kind"], r["tmdb"]) for r in _rows("SELECT DISTINCT kind, tmdb FROM b_haendelse WHERE uid=? AND type='afvis'", (int(uid),))}
    except (TypeError, ValueError):
        return set()


# ---------------------------------------------------------------- blev det set? (Tautulli)

def _historik(uid):
    """{(kind, tmdb): [(dato som tekst, procent), …]} for kontoens seneste afspilninger. Bruger samme opslag som "Fordi du så …"."""
    d = D["tautulli"]("get_history", user_id=int(uid), length=600, order_column="date", order_dir="desc") or {}
    ud = {}
    for r in d.get("data") or []:
        mt = r.get("media_type")
        if mt == "movie":
            kind, rk, title = "movie", r.get("rating_key"), r.get("full_title") or r.get("title")
        elif mt == "episode":
            kind, rk, title = "tv", r.get("grandparent_rating_key"), r.get("grandparent_title")
        else:
            continue
        tmdb = D["rk_tmdb"](rk, kind, title)
        if not tmdb:
            continue
        try:
            dag = datetime.datetime.fromtimestamp(int(r.get("date") or 0)).isoformat(timespec="seconds")
        except (TypeError, ValueError, OSError):
            continue
        ud.setdefault((kind, int(tmdb)), []).append((dag, int(r.get("percent_complete") or 0), str(r.get("rating_key") or "")))
    return ud


def foelg_op():
    """Natjob: for hvert forslag, der har været på skærmen de seneste FOELG_DAGE dage, ses der efter, om kontoen har startet eller set titlen
    EFTER, at den blev foreslået. Returnerer antal konti, der blev tjekket. Fejler Tautulli for en konto, springes den over."""
    if not (D.get("tautulli_enabled") or (lambda: False))():
        return 0
    nu = (D.get("nu") or (lambda: datetime.datetime.now()))()
    fra = (nu - datetime.timedelta(days=FOELG_DAGE)).isoformat(timespec="seconds")
    foerst = {}
    for r in _rows("SELECT uid, titler, synlig_at FROM b_liste WHERE synlig_at IS NOT NULL AND synlig_at>=? ORDER BY synlig_at", (fra,)):
        for kind, tmdb in json.loads(r["titler"]):
            foerst.setdefault(r["uid"], {}).setdefault((kind, tmdb), r["synlig_at"])
    n = 0
    for uid, titler in foerst.items():
        if not er_til(uid):
            continue
        try:
            H = _historik(uid)
        except Exception:
            continue
        n += 1
        for (kind, tmdb), vist in titler.items():
            spil = [x for x in H.get((kind, tmdb), []) if x[0] >= vist]
            startet = min((x[0] for x in spil), default=None)
            if kind == "movie":
                faerdig, afsnit = int(any(x[1] >= FAERDIG_PCT for x in spil)), 0
            else:
                afsnit = len({x[2] for x in spil if x[1] >= FAERDIG_PCT})
                faerdig = int(afsnit >= I_GANG_AFSNIT)
            _run("INSERT INTO b_fulgt (uid, kind, tmdb, vist_at, startet_at, faerdig, afsnit, tjekket_at) VALUES (?,?,?,?,?,?,?,?) "
                 "ON CONFLICT(uid, kind, tmdb) DO UPDATE SET startet_at=COALESCE(b_fulgt.startet_at, excluded.startet_at), "
                 "faerdig=MAX(b_fulgt.faerdig, excluded.faerdig), afsnit=MAX(b_fulgt.afsnit, excluded.afsnit), tjekket_at=excluded.tjekket_at",
                 (uid, kind, tmdb, vist, startet, faerdig, afsnit, nu.isoformat(timespec="seconds")))
    return n


# ---------------------------------------------------------------- oversigten og oprydning

def _tael(fra, til=None):
    """{sted: tal} for lister, der har været på skærmen i perioden. Hvert forslag tæller én gang pr. liste."""
    ud = {}
    lister = _rows("SELECT id, uid, sted, titler FROM b_liste WHERE synlig_at IS NOT NULL AND synlig_at>=? AND synlig_at<?", (fra, til or "9999"))
    if not lister:
        return ud
    H = {}
    for h in _rows("SELECT liste, type, kind, tmdb FROM b_haendelse WHERE liste IN (%s)" % ",".join(str(x["id"]) for x in lister)):
        H.setdefault(h["liste"], []).append(h)
    F = {(f["uid"], f["kind"], f["tmdb"]): f for f in _rows("SELECT * FROM b_fulgt")}
    talt = set()
    for x in lister:
        s = ud.setdefault(x["sted"], {"sted": x["sted"], "navn": STEDER.get(x["sted"], x["sted"]), "lister": 0, "vist": 0, "aabnet": 0, "plex": 0, "liste": 0,
                                      "afvist": 0, "startet": 0, "faerdig": 0, "forladt": 0, "top3": {"vist": 0, "aabnet": 0}, "resten": {"vist": 0, "aabnet": 0}})
        s["lister"] += 1
        hh = H.get(x["id"], [])
        s["forladt"] += int(any(h["type"] == "forlad" for h in hh))
        for plads, (kind, tmdb) in enumerate(json.loads(x["titler"])):
            s["vist"] += 1
            trin = "top3" if plads < 3 else "resten"
            s[trin]["vist"] += 1
            mine = {h["type"] for h in hh if h["kind"] == kind and h["tmdb"] == tmdb}
            s["aabnet"] += "aaben" in mine
            s[trin]["aabnet"] += "aaben" in mine
            s["plex"] += "plex" in mine
            s["liste"] += "liste" in mine
            s["afvist"] += "afvis" in mine
            f = F.get((x["uid"], kind, tmdb))
            if f and (x["uid"], kind, tmdb, x["sted"]) not in talt:      # set tæller én gang pr. konto, titel og sted
                talt.add((x["uid"], kind, tmdb, x["sted"]))
                s["startet"] += bool(f["startet_at"])
                s["faerdig"] += bool(f["faerdig"])
    return ud


def oversigt(dage=30):
    nu = (D.get("nu") or (lambda: datetime.datetime.now()))()
    dage = max(1, min(int(dage or 30), RAA_DAGE))
    fra = (nu - datetime.timedelta(days=dage)).isoformat(timespec="seconds")
    T = _tael(fra)
    aldrig = {}
    for x in _rows("SELECT id, titler FROM b_liste WHERE synlig_at IS NOT NULL AND synlig_at>=?", (fra,)):
        for kind, tmdb in json.loads(x["titler"]):
            aldrig.setdefault((kind, tmdb), [0, 0])[0] += 1
    for h in _rows("SELECT h.kind, h.tmdb FROM b_haendelse h JOIN b_liste l ON l.id=h.liste WHERE h.type='aaben' AND l.synlig_at>=?", (fra,)):
        if (h["kind"], h["tmdb"]) in aldrig:
            aldrig[(h["kind"], h["tmdb"])][1] += 1
    navne = {(r["kind"], r["tmdb"]): r["title"] for r in _rows("SELECT kind, tmdb, title FROM b_title")}
    overset = sorted(((k, v[0]) for k, v in aldrig.items() if v[0] >= 3 and not v[1]), key=lambda z: -z[1])[:15]
    return {"dage": dage, "steder": [T[s] for s in STEDER if s in T], "konti": len({x["uid"] for x in _rows("SELECT DISTINCT uid FROM b_liste WHERE synlig_at>=?", (fra,))}),
            "overset": [{"kind": k[0], "tmdb": k[1], "title": navne.get(k, "?"), "vist": n} for k, n in overset],
            "gemt": _rows("SELECT * FROM b_maal_sum ORDER BY maaned DESC, sted LIMIT 60"), "regler": {"faerdig_pct": FAERDIG_PCT, "i_gang_afsnit": I_GANG_AFSNIT,
                                                                                                    "foelg_dage": FOELG_DAGE, "raa_dage": RAA_DAGE}}


def ryd_op():
    """Natjob: læg måneder, der er helt ældre end RAA_DAGE, sammen i b_maal_sum, og slet de rå linjer. Returnerer antal slettede lister."""
    nu = (D.get("nu") or (lambda: datetime.datetime.now()))()
    graense = (nu - datetime.timedelta(days=RAA_DAGE)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    g = graense.isoformat(timespec="seconds")
    gamle = _rows("SELECT DISTINCT substr(COALESCE(synlig_at, at),1,7) m FROM b_liste WHERE at<?", (g,))
    for r in gamle:
        m = r["m"]
        aar, mdr = int(m[:4]), int(m[5:7])
        til = datetime.datetime(aar + (mdr == 12), mdr % 12 + 1, 1).isoformat(timespec="seconds")
        for sted, s in _tael(m + "-01T00:00:00", min(til, g)).items():
            _run("INSERT OR REPLACE INTO b_maal_sum (maaned, sted, lister, vist, aabnet, plex, liste, afvist, startet, faerdig) VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (m, sted, s["lister"], s["vist"], s["aabnet"], s["plex"], s["liste"], s["afvist"], s["startet"], s["faerdig"]))
    n = _rows("SELECT COUNT(*) n FROM b_liste WHERE at<?", (g,))[0]["n"]
    _run("DELETE FROM b_haendelse WHERE liste IN (SELECT id FROM b_liste WHERE at<?)", (g,))
    _run("DELETE FROM b_liste WHERE at<?", (g,))
    _run("DELETE FROM b_fulgt WHERE vist_at<?", (g,))
    return n
