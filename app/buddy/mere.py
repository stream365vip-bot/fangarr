"""Buddy i guiden – trin B1b (Fangarr 3.24.0, teksterne fra 3.24.1): "Mere som denne" og "Fortsæt filmserien" på titelkortet.

Regler (Jesper, 5. dec. 2026):
- Den låste motor bruges uændret. Det eneste, der lægges oven på, er visningslaget her: mindstegrænse, en lille straf til dokumenteret
  svage film (Gemini; kan slås fra), læselige titler, og hvad kontoen har afvist eller set.
- Hellere ingen række end en svag: under MIN_ANTAL forslag over MIN_LIGHED vises "Mere som denne" ikke.
- Det fælles står én gang over rækken; kortet siger, hvad der er særligt ved titlen (3.24.1). Almindeligt dansk – aldrig tal, mærker eller nøgleord til kunden.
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

# Teksterne (3.24.1, Jesper 5. dec.): det, forslagene har til fælles med titlen, står ÉN gang over rækken. Kortet siger i stedet, hvad der er
# særligt ved netop den titel – et positivt træk, aldrig en sammenligning ("mørkere"). Punkter, der ikke står her (Film, Nutid, Ny …), nævnes ikke.
# "For hele familien" nævnes ikke: mærket er et skøn, ikke en aldersgrænse (kommer med aldersgrænserne i trin C).
GENRE = {"action": "action", "eventyr": "eventyr", "komedie": "humor", "drama": "drama", "scifi": "science fiction", "fantasy": "fantasy", "krimi": "krimi",
         "mysterie": "mystik", "thriller": "thriller", "gys": "gys", "romantik": "kærlighed", "historisk": "historisk drama", "krig": "krig", "western": "western",
         "musik": "musik", "dokumentar": "dokumentar", "animation": "animation", "sand_historie": "sande historier"}
TRAEK = {"moerk": "mørk stemning", "feelgood": "varm stemning", "spaending": "spænding", "roerende": "rørende tone", "alvorlig": "alvor", "satire": "tør humor",
         "absurd": "skæv humor", "romantisk": "romantisk tone", "langsom": "roligt tempo", "haesblaesende": "højt tempo", "overraskelser": "uforudsigelighed",
         "dialog": "fokus på dialogen", "jordnaer": "jordnær stil", "visuel": "store billeder", "kraevende": "dybde", "let": "let tone", "karakter": "fokus på personerne",
         "antihelt": "moralske gråzoner", "nordisk": "nordisk miljø", "britisk": "britisk miljø", "storby": "storbymiljø", "smaaby": "småbymiljø", "natur": "vild natur",
         "historisk_tid": "historisk ramme", "fremtid": "fremtidsunivers"}
KUN_FAELLES = {"dokumentar", "animation", "sand_historie"}       # siges over rækken, men ikke som "Med …" på et kort
ORD = dict(GENRE, **TRAEK)
STAERK = 0.6                       # et træk skal mindst være så tydeligt for at blive nævnt
FAELLES_ANDEL = 0.6                # over rækken: titlen selv og mindst så stor en del af forslagene har trækket
SAER_ANDEL = 0.5                   # på kortet: højst så stor en del af de andre forslag må have trækket – ellers er det ikke særligt
ENS_MAX = 2                        # samme linje højst så mange gange i en række
# Et miljø-mærke er AI'ens skøn; originalsproget er en kendsgerning fra TMDB. Passer de ikke sammen, nævnes miljøet ikke (3.24.2 – Relatos salvajes,
# argentinsk, stod med "britisk miljø"). Kendes sproget ikke, nævnes miljøet som før.
MILJOE_SPROG = {"britisk": {"en", "ga", "cy", "gd"},                                   # mærket hedder britisk/irsk: også irsk, walisisk og skotsk gælisk (3.25.1)
                "nordisk": {"da", "sv", "no", "nb", "nn", "is", "fi", "en", "se", "fo", "kl"}}    # også samisk, færøsk og grønlandsk
HUMOR = ("satire", "absurd")       # siger mere end "humor" (komedie) – står en af dem over rækken, nævnes "humor" ikke også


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


def _vaerdier(t):
    """{nøgle: værdi} for de træk, der kan siges højt, og som titlen har tydeligt."""
    sprog = str(t.get("sprog") or "").lower()
    return {key: t["v"][i] for i, (key, _, _) in enumerate(motor._punkter()) if key in ORD and t["v"][i] is not None and t["v"][i] >= STAERK
            and not (sprog and key in MILJOE_SPROG and sprog not in MILJOE_SPROG[key])}


def miljoe_uden_sprog(eksempler=12):
    """Titler i Plex med et miljø-mærke, der ikke passer med originalsproget – til Fangarr, så omfanget kan ses. {"antal", "af", "titler": [...]}"""
    P = [key for key, _, _ in motor._punkter()]
    ud, af = [], 0
    for (kind, tmdb), t in motor.titler().items():
        sprog = str(t.get("sprog") or "").lower()
        for key, ok in MILJOE_SPROG.items():
            v = t["v"][P.index(key)] if key in P else None
            if v is None or v < STAERK:
                continue
            af += 1
            if sprog and sprog not in ok:
                ud.append({"kind": kind, "tmdb": tmdb, "title": t.get("title") or "", "year": t.get("year") or "", "maerke": TRAEK[key], "sprog": sprog})
    ud.sort(key=lambda x: (x["title"].lower(), x["tmdb"]))
    return {"antal": len(ud), "af": af, "titler": ud[:eksempler]}


def tekster(kilde, titler):
    """(det fælles over rækken, [linjen til hvert kort]) – titler er forslagene i den rækkefølge, de vises.
    Fælles: op til tre træk, som titlen selv og de fleste forslag har – genren først (den sjældneste siger mest), så det stærkeste træk.
    Kortet: "Med …" af et-to træk, titlen har tydeligt, som ikke står over rækken, og som få af de andre forslag har. Intet særligt: ingen linje."""
    P = [key for key, _, _ in motor._punkter()]
    df = dict(zip(P, motor._C["df"]))
    orden = {k: i for i, k in enumerate(ORD)}
    V = [_vaerdier(t) for t in titler]
    K = _vaerdier(kilde) if kilde else {}
    n = len(V)
    antal = {k: sum(1 for v in V if k in v) for k in ORD}
    f = [k for k in K if n and antal[k] >= FAELLES_ANDEL * n]
    if any(k in f for k in HUMOR):
        f = [k for k in f if k != "komedie"]
    g = sorted((k for k in f if k in GENRE), key=lambda k: (df.get(k, 0), orden[k]))[:2]
    tr = sorted((k for k in f if k in TRAEK), key=lambda k: (-antal[k], -K[k], orden[k]))[:3 - len(g) if g else 2]
    faelles = g + tr
    brugt, linjer = {}, []
    for v in V:
        kand = sorted((k for k in v if k not in faelles and k not in KUN_FAELLES and (antal[k] - 1) <= SAER_ANDEL * (n - 1)), key=lambda k: (antal[k], -v[k], orden[k]))[:3]
        valg = [kand[:2]] + [[k] for k in kand] + ([kand[1:3]] if len(kand) > 2 else [])
        linje = ""
        for par in valg:
            ordene = list(dict.fromkeys(ORD[k] for k in par))
            if len(ordene) == 2 and "humor" in ordene[0] and "humor" in ordene[1]:
                ordene = ordene[:1]
            t = "Med " + " og ".join(ordene) + "." if ordene else ""
            if t and brugt.get(t, 0) < ENS_MAX:
                linje = t
                break
        if linje:
            brugt[linje] = brugt.get(linje, 0) + 1
        linjer.append(linje)
    return ", ".join(ORD[k] for k in faelles), linjer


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


def samlingsnavn(navn):
    """"Harry Potter (Samling)" → "Harry Potter". Ordet samling eller collection til sidst siger ikke kunden noget."""
    return re.sub(r"\s*[\(\-–:]?\s*\b(samling|samlingen|collection|filmserien|filmserie)\)?\s*$", "", str(navn or ""), flags=re.I).strip() or str(navn or "").strip()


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
            return {"type": p[0], "id": p[1], "title": titel, "year": F[p][1] or "", "navn": samlingsnavn((F[p][2].get("samling") or {}).get("navn"))}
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
        ud.append({"type": p[0], "id": p[1], "title": titel, "year": F[p][1] or "", "grund": "", "_score": score, "_raa": x["score"], "_straf": straf,
                   "_x": x, "_bed": bed, "_stemmer": stemmer})
    ud.sort(key=lambda z: -z["_score"])
    ud = ud[:ANTAL]
    if len(ud) < MIN_ANTAL:
        ud = []
    faelles = ""
    if ud and kilde and all((z["type"], z["id"]) in T for z in ud):
        faelles, linjer = tekster(kilde, [T[(z["type"], z["id"])] for z in ud])
        for z, linje in zip(ud, linjer):
            z["grund"] = linje
    P = _plakater([(z["type"], z["id"]) for z in ud] + ([(serie["type"], serie["id"])] if serie else []))
    for z in ud:
        z["poster"] = P.get((z["type"], z["id"]), "")
    if serie:
        serie["poster"] = P.get((serie["type"], serie["id"]), "")
    return {"serie": serie, "titler": ud, "faelles": faelles, "lag": r["lag"], "kilde": r.get("kilde")}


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


def hvorfor(z, lag, version, faelles=""):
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
    L.append("Over rækken: " + (faelles or "(intet)") + " · på kortet: " + (z["grund"] or "(ingen linje)"))
    L.append("Fangarr %s · motor %d · lag %s" % (version, motor.MOTOR_VERSION, "".join(k.upper() for k in "bcde" if lag.get(k)) + " · tillæg %g" % lag.get("tillaeg", 0)))
    return "\n".join(L)


def for_guiden(uid, kind, tmdb, pid=None):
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
        s["liste"] = guide.ny_liste(uid, "serie", [(s["type"], s["id"])], anker=(kind, tmdb), motor=motor.MOTOR_VERSION, pid=pid)
        ud["serie"] = s
    titler = [z for z in svar["titler"] if (z["type"], z["id"]) not in afvist]
    if len(titler) >= MIN_ANTAL:
        titler = [z for z in titler if (z["type"], z["id"]) not in sete] + [z for z in titler if (z["type"], z["id"]) in sete]
        items = []
        for z in titler:
            it = {k: v for k, v in z.items() if not k.startswith("_")}
            it["set"] = (z["type"], z["id"]) in sete
            if ud["test"]:
                it["hvorfor"] = hvorfor(z, svar["lag"], D.get("version", ""), svar.get("faelles") or "")
            items.append(it)
        ud["mere"] = {"faelles": svar.get("faelles") or "", "liste": guide.ny_liste(uid, "mere", [(z["type"], z["id"]) for z in titler], anker=(kind, tmdb), motor=motor.MOTOR_VERSION, pid=pid), "items": items}
    return ud
