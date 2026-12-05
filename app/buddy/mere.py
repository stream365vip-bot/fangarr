"""Buddy i guiden – trin B1b (Fangarr 3.24.0): "Mere som denne" og "Fortsæt filmserien" på titelkortet.

Regler (Jesper, 5. dec. 2026):
- Den låste motor bruges uændret. Det eneste, der lægges oven på, er visningslaget her: mindstegrænse, en lille straf til dokumenteret
  svage film (Gemini; kan slås fra), læselige titler, og hvad kontoen har afvist eller set.
- Hellere ingen række end en svag: under MIN_ANTAL forslag over MIN_LIGHED vises "Mere som denne" ikke.
- Én grund pr. titel i almindeligt dansk, bygget af de et-to stærkeste fælles træk. Aldrig tal, mærker eller nøgleord til kunden.
- "Fortsæt filmserien" er den næste film i rækken (TMDB's samling, efter udgivelsesdato) og blandes ikke ind i ligheden.
- En titel, kontoen har afvist, vises ikke igen. En titel, kontoen har set, står sidst med mærket "Set" – den skjules ikke, for flere
  kan se på samme konto.
- Guiden må ikke vente på en beregning: svaret pr. titel huskes, til kataloget eller indstillingerne ændres.
"""
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor

from . import guide, katalog, motor

D = {}
MIN_LIGHED = 55                    # et forslag skal mindst have så høj lighed (efter evt. straf)
MIN_ANTAL = 3                      # færre gode forslag end det: ingen række
ANTAL = 10
STRAF = 4                          # point trukket fra en dokumenteret svag film
STRAF_BED, STRAF_STEMMER = 5.5, 100          # … når TMDB-bedømmelsen er under 5,5 OG mindst 100 har stemt (rammer aldrig titler med få stemmer)
IMG = "https://image.tmdb.org/t/p/w185"
_L = threading.Lock()
_C = {"stempel": None, "svar": {}}

# Det, en grund kan bygges af. GENRE: som "Også …". SAMME: som "samme …". Punkter, der ikke står her (Film, Serie, Nutid, Ny …), nævnes ikke.
GENRE = {"action": ("en actionfilm", "en actionserie"), "eventyr": ("et eventyr", "et eventyr"), "komedie": ("en komedie", "en komedie"), "drama": ("et drama", "et drama"),
         "scifi": ("science fiction", "science fiction"), "fantasy": ("fantasy", "fantasy"), "krimi": ("en krimi", "en krimi"), "mysterie": ("et mysterie", "et mysterie"),
         "thriller": ("en thriller", "en thriller"), "gys": ("en gyser", "en gyserserie"), "romantik": ("en kærlighedshistorie", "en kærlighedshistorie"),
         "dokumentar": ("en dokumentar", "en dokumentarserie"), "historisk": ("et historisk drama", "et historisk drama"), "krig": ("en krigsfilm", "en krigsserie"),
         "western": ("en western", "en western"), "musik": ("en musikfilm", "en musikserie"), "sand_historie": ("en sand historie", "en sand historie"),
         "familie": ("en film for hele familien", "en serie for hele familien"), "animation": ("animation", "animation")}
SAMME = {"moerk": "mørke stemning", "feelgood": "varme stemning", "spaending": "spænding", "roerende": "rørende tone", "alvorlig": "alvor", "satire": "tørre humor",
         "absurd": "skæve humor", "romantisk": "romantiske tone", "langsom": "rolige tempo", "haesblaesende": "høje tempo", "overraskelser": "uforudsigelighed",
         "dialog": "fokus på dialogen", "jordnaer": "jordnære stil", "visuel": "store billeder", "kraevende": "dybde", "let": "lette tone", "karakter": "fokus på personerne",
         "antihelt": "moralske gråzoner", "nordisk": "nordiske miljø", "britisk": "britiske miljø", "storby": "storbymiljø", "smaaby": "småbymiljø", "natur": "vilde natur",
         "historisk_tid": "historiske ramme", "fremtid": "fremtidsunivers"}


def _rows(sql, args=()):
    con = D["db"]()
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()


def init():
    con = D["db"]()
    try:
        with con:
            con.execute("CREATE TABLE IF NOT EXISTS b_plakat (kind TEXT NOT NULL, tmdb INTEGER NOT NULL, sti TEXT NOT NULL DEFAULT '', PRIMARY KEY (kind, tmdb))")
    finally:
        con.close()


def indst():
    try:
        s = json.loads(D["kv_get"]("buddy_mere") or "{}")
    except (TypeError, ValueError):
        s = {}
    return {"straf": s.get("straf", True) is not False}


def gem(b):
    s = indst()
    if "straf" in b:
        s["straf"] = bool(b["straf"])
    D["kv_set"]("buddy_mere", json.dumps(s))
    return s


def laeselig(titel, fakta):
    """Titlen, som en dansk kunde kan læse den. Står den kun med fx koreanske tegn, bruges TMDB's danske titel eller originaltitlen, hvis en af dem
    har latinske bogstaver. Ellers None – så vises titlen ikke i forslag."""
    for t in (titel, (fakta or {}).get("titel"), (fakta or {}).get("original")):
        if t and re.search(r"[A-Za-zÀ-ÖØ-öø-ÿ]", str(t)):
            return str(t)
    return None


_ORDEN = {k: i for i, k in enumerate(SAMME)}          # står to træk lige, nævnes det, der står først i SAMME


def staerkeste(kilde, t):
    """De træk, en grund kan bygges af, som nøgler – det sjældneste fælles genrepunkt først (det siger mest), derefter de fælles træk i
    stemning, tempo og miljø efter styrke. Motorens egen forklaring tager kun de tre tungeste punkter, og det er næsten altid stemning."""
    P, df = motor._punkter(), motor._C["df"]
    g, s = [], []
    for i, (key, _, _) in enumerate(P):
        x, y = kilde["v"][i], t["v"][i]
        if x is None or y is None or min(x, y) < 0.6:
            continue
        if key in GENRE:
            g.append((df[i] if i < len(df) else 0, key))
        elif key in SAMME:
            s.append((-min(x, y), df[i] if i < len(df) else 0, _ORDEN[key], key))
    return [k for _, k in sorted(g)[:2]], [k for _, _, _, k in sorted(s)[:2]]


def grund(genrer, andre, kind):
    """Én kort dansk sætning af de et-to stærkeste fælles træk (nøgler fra staerkeste). "" når intet egner sig til at blive sagt højt."""
    g = [GENRE[k][kind == "tv"] for k in genrer if k in GENRE][:2]
    s = [SAMME[k] for k in andre if k in SAMME][:2]
    if g and s:
        return "Også %s, med samme %s." % (g[0], s[0])
    if len(s) >= 2:
        return "Samme %s og %s." % (s[0], s[1])
    if len(g) >= 2:
        return "Også %s og %s." % (g[0], g[1])
    if g:
        return "Også %s." % g[0]
    return ("Samme %s." % s[0]) if s else ""


def _plakater(par):
    """{(kind, tmdb): adresse} – husket i b_plakat; det, der mangler, hentes hos TMDB (via Seerr) i flere tråde. Fejler et opslag, er plakaten tom."""
    par = list(dict.fromkeys(par))
    har = {(r["kind"], r["tmdb"]): r["sti"] for r in _rows("SELECT kind, tmdb, sti FROM b_plakat")} if par else {}
    mangler = [p for p in par if p not in har]

    def hent(p):
        try:
            return p, str((D["tmdb"](f"/{p[0]}/{int(p[1])}", language="da") or {}).get("posterPath") or "")
        except Exception:
            return p, None
    if mangler:
        with ThreadPoolExecutor(max_workers=6) as ex:
            fundet = list(ex.map(hent, mangler))
        con = D["db"]()
        try:
            with con:
                for p, sti in fundet:
                    if sti is not None:
                        con.execute("INSERT OR REPLACE INTO b_plakat (kind, tmdb, sti) VALUES (?,?,?)", (p[0], p[1], sti))
                        har[p] = sti
        finally:
            con.close()
    return {p: (IMG + har[p]) if har.get(p) else "" for p in par}


def _fakta(par):
    ud = {}
    for k, m in par:
        r = _rows("SELECT title, year, facts FROM b_title WHERE kind=? AND tmdb=? AND i_plex=1", (k, int(m)))
        if r:
            try:
                ud[(k, m)] = (r[0]["title"], r[0]["year"], json.loads(r[0]["facts"] or "{}"))
            except ValueError:
                ud[(k, m)] = (r[0]["title"], r[0]["year"], {})
    return ud


def naeste_film(kind, tmdb):
    """Den næste film i filmserien efter denne (TMDB's samling, efter udgivelsesdato) – kun hvis den ligger i Plex. Ellers None."""
    if kind != "movie":
        return None
    T = motor.titler()
    mig = T.get((kind, int(tmdb)))
    if not mig or not mig.get("samling"):
        return None
    sid = mig["samling"]
    andre = [(k, m) for (k, m), t in T.items() if k == "movie" and t.get("samling") == sid]
    F = _fakta(andre)
    if (kind, int(tmdb)) not in F:
        return None
    dato = lambda p: str(F[p][2].get("dato") or "") or "9999"
    senere = sorted((p for p in F if p != (kind, int(tmdb)) and (dato(p), p[1]) > (dato((kind, int(tmdb))), int(tmdb))), key=lambda p: (dato(p), p[1]))
    for p in senere:
        titel = laeselig(F[p][0], F[p][2])
        if titel:
            return {"type": p[0], "id": p[1], "title": titel, "year": F[p][1] or "", "navn": str((F[p][2].get("samling") or {}).get("navn") or "")}
    return None


def _stempel():
    motor.titler()
    return (motor._C["stempel"], json.dumps(motor.indst(), sort_keys=True), json.dumps(indst(), sort_keys=True))


def beregn(kind, tmdb):
    """Forslagene til én titel, ens for alle konti: {"serie": næste film eller None, "titler": [...]}. None, hvis titlen ikke kan bruges."""
    S = indst()
    r = motor.ligner(kind, int(tmdb), n=30)
    if not r:
        return None
    serie = naeste_film(kind, tmdb)
    T = motor.titler()
    kilde = T.get((kind, int(tmdb)))
    min_samling = (kilde or {}).get("samling")
    F = _fakta([(x["kind"], x["tmdb"]) for x in r["titler"]])
    ud = []
    for x in r["titler"]:
        p = (x["kind"], x["tmdb"])
        if p not in F:
            continue
        titel = laeselig(F[p][0], F[p][2])
        if not titel:
            continue
        if serie and min_samling and (T.get(p) or {}).get("samling") == min_samling:
            continue                                             # filmserien har sin egen linje ovenfor
        bed, stemmer = F[p][2].get("bedoemmelse"), F[p][2].get("stemmer") or 0
        straf = STRAF if S["straf"] and bed is not None and bed < STRAF_BED and stemmer >= STRAF_STEMMER else 0
        score = x["score"] - straf
        if score < MIN_LIGHED:
            continue
        ud.append({"type": p[0], "id": p[1], "title": titel, "year": F[p][1] or "", "grund": grund(*staerkeste(kilde, T[p]), p[0]) if kilde and p in T else "", "_score": score, "_raa": x["score"], "_straf": straf,
                   "_x": x, "_bed": bed, "_stemmer": stemmer})
    ud.sort(key=lambda z: -z["_score"])
    ud = ud[:ANTAL]
    if len(ud) < MIN_ANTAL:
        ud = []
    P = _plakater([(z["type"], z["id"]) for z in ud] + ([(serie["type"], serie["id"])] if serie else []))
    for z in ud:
        z["poster"] = P.get((z["type"], z["id"]), "")
    if serie:
        serie["poster"] = P.get((serie["type"], serie["id"]), "")
    return {"serie": serie, "titler": ud, "lag": r["lag"], "kilde": r.get("kilde")}


def _husket(kind, tmdb):
    st = _stempel()
    with _L:
        if _C["stempel"] != st:
            _C.update(stempel=st, svar={})
        if (kind, tmdb) in _C["svar"]:
            return _C["svar"][(kind, tmdb)]
    svar = beregn(kind, tmdb)
    with _L:
        if _C["stempel"] == st:
            _C["svar"][(kind, tmdb)] = svar
    return svar


def hvorfor(z, lag, version):
    """Teksten bag "Hvorfor fik jeg den?" – kun til konti med testværktøjer. Det er her, tal, mærker og nøgleord må stå."""
    x = z["_x"]
    L = ["%s (%s) · %s" % (z["title"], z["year"] or "?", "film" if z["type"] == "movie" else "serie"),
         "Lighed %d%s · dækning %d %% · kendskab %s" % (z["_raa"], (" − %d for lav bedømmelse = %d" % (z["_straf"], z["_score"])) if z["_straf"] else "", x["daekning"], x["kendskab"]),
         "TMDB: %s (%s stemmer)" % (z["_bed"] if z["_bed"] is not None else "ingen bedømmelse", z["_stemmer"]),
         "Fælles: " + (" · ".join("%s %g/%g" % (f["navn"], f["a"], f["b"]) for f in x["faelles"]) or "intet tydeligt"),
         "Forskel: " + (" · ".join("%s %g/%g" % (f["navn"], f["a"], f["b"]) for f in x["forskel"]) or "ingen stor")]
    if x.get("ord"):
        L.append("Nøgleord: " + " · ".join("%s (%s +%g)" % (o["ord"], o["navn"].lower(), o["point"]) for o in x["ord"]))
    if x.get("samme_serie"):
        L.append("Samme serie, ikke vist: " + " · ".join(x["samme_serie"][:5]))
    L.append("Grund vist: " + (z["grund"] or "(ingen)"))
    L.append("Fangarr %s · motor %d · lag %s" % (version, motor.MOTOR_VERSION, "".join(k.upper() for k in "bcde" if lag.get(k)) + " · tillæg %g" % lag.get("tillaeg", 0)))
    return "\n".join(L)


def for_guiden(uid, kind, tmdb):
    """Svaret til guidens titelkort for denne konto. {"on": False} for konti uden Buddy – så gemmes og regnes intet."""
    if not guide.er_til(uid):
        return {"on": False}
    try:
        tmdb = int(tmdb)
    except (TypeError, ValueError):
        return {"on": True}
    if kind not in ("movie", "tv"):
        return {"on": True}
    svar = _husket(kind, tmdb)
    ud = {"on": True, "test": guide.er_test(uid)}
    if not svar:
        return ud
    afvist = guide.afviste(uid)
    try:
        sete = set((D.get("set_af") or (lambda u: set()))(uid) or ())
    except Exception:
        sete = set()
    if svar["serie"] and (svar["serie"]["type"], svar["serie"]["id"]) not in afvist:
        s = dict(svar["serie"])
        s["liste"] = guide.ny_liste(uid, "serie", [(s["type"], s["id"])], anker=(kind, tmdb), motor=motor.MOTOR_VERSION)
        ud["serie"] = s
    titler = [z for z in svar["titler"] if (z["type"], z["id"]) not in afvist]
    if len(titler) >= MIN_ANTAL:
        titler = [z for z in titler if (z["type"], z["id"]) not in sete] + [z for z in titler if (z["type"], z["id"]) in sete]
        items = []
        for z in titler:
            it = {k: v for k, v in z.items() if not k.startswith("_")}
            it["set"] = (z["type"], z["id"]) in sete
            if ud["test"]:
                it["hvorfor"] = hvorfor(z, svar["lag"], D.get("version", ""))
            items.append(it)
        ud["mere"] = {"liste": guide.ny_liste(uid, "mere", [(z["type"], z["id"]) for z in titler], anker=(kind, tmdb), motor=motor.MOTOR_VERSION), "items": items}
    return ud
