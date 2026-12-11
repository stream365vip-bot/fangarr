"""Buddy – dine tre bud, trin 1 (Fangarr 3.37.0–3.38.0): valget af dagens bud, UDEN AI. I denne version ses buddene kun i Fangarr › Guide › Buddy › Smag,
så Jesper kan dømme valgene, før de kommer på guidens forside.

Rollerne (Jesper 6. dec. 2026): Se nu · Kan ønskes · Jokeren. Regler efter Gemini og ChatGPT (claude/buddy-trin-c-byggeplan.md):
- Se nu: et af profilens bedste match ("Lidt af det hele", lighed mindst 65, de 15 bedste). Skifter dagligt – også hvilken af profilens titler,
  der driver buddet, så fire dage ikke bliver fire af samme slags. Aldrig en middelgod titel, bare fordi den ikke har været vist længe.
- Kan ønskes: TMDB's lignende titler til det, profilen selv har bedømt positivt – kun titler, der kan skaffes. Forslag, der går igen for flere
  af profilens titler, og udgaver med danske tekster kommer først. Fravalg tjekkes mod TMDB's genrer (groft, men forsigtigt). Rollen er mere
  forsigtig end Se nu, fordi titler uden for Plex ikke har mærker.
- Jokeren: "én bro og ét brud" – en anden hovedgenre, end profilen plejer, men med mindst ét stærkt træk i stemning eller tempo, som profilen kan lide.
  Stramt kvalitetsgulv (TMDB-bedømmelse mindst 7,3 og blandt de 500 mest kendte i Plex). Må ikke allerede være et godt match, ikke ramme et fravalg
  og ikke ligne noget, profilen har sagt "Ikke for mig" til. En anden slags end dagens Se nu.
- 3.38.0, set-registeret (setreg.py): det, profilen har set ("Set af mig"), og det, kontoen har afspillet ("Set på kontoen"), foreslås ikke i nogen af
  de tre roller. Et "Ikke set" fra profilen åbner titlen igen. Jokeren vælges nu blandt plads 100–700 i kendthed, så den ikke bare bliver de klassikere,
  alle har set.
- En titel vises ikke igen inden for 14 dage – uanset rolle. Mindst ét af de to bud i Plex er en film, når det kan lade sig gøre.
- Hellere to bud end et dårligt tredje: en rolle må være tom.
- Profiler med under tre positive svar (og "Hele familien") får generelle favoritter som Se nu og Jokeren (Jesper 6. dec.). Kan ønskes kræver mindst én positiv titel.
- Linjen fra Buddy bygges af mærkerne. For Jokeren siger den ærligt, at det er en afstikker – den opfinder ikke en lighed.
- Kunden ser aldrig tal. Tallene her er til Fangarr.

3.39.0, trin S2 (Jesper 9. dec. efter Gemini og ChatGPT) – buddene står nu på guidens forside:
- Dagens bud GEMMES pr. profil (b_bud), så de er ens på alle enheder og ligger fast hele dagen.
- "Har set den" er en synlig knap på hvert bud. Den skriver kun i set-registeret (svaret "set" – aldrig smag); bedømmelsen tilbydes bagefter og kan springes over.
- Et nyt bud glider ind i samme rolle – højst BUD_SKIFT (8) gange pr. rolle pr. dag. De andre roller røres ikke. Det seneste tryk kan fortrydes.
- Jokeren: plads 300–1.500 i kendthed (før 100–700: tre af syv var set i forvejen), og film skal have mindst 7,3, serier mindst 7,8
  (serier ligger systematisk højere hos TMDB). Klassikerrunden er droppet.
- "Hele familien" ser buddene (generelle favoritter), men har ingen "Har set den" – der er ingen profil at gemme det på.
"""
import datetime
import threading
import time

from . import forside, gennemgang, guide, katalog, mere, motor, profil, selvset, setreg, smag

D = {}
SE_MIN, SE_ANTAL = 65, 15                # Se nu: lighed mindst 65, blandt de 15 bedste
JOKER_MAX, JOKER_BEDOEMT, JOKER_ANTAL = 60, 7.3, 20   # Jokeren: ikke allerede et match · bedømmelse mindst 7,3 (film) · roterer blandt 20
JOKER_BEDOEMT_SERIE = 7.8                # serier ligger 0,4–0,7 højere end film hos TMDB – uden egen grænse fylder de Jokeren (Gemini 9. dec.)
JOKER_FRA, JOKER_KENDTE = 300, 1500      # … og blandt plads 300–1.500 i kendthed (3.39.0; før 100–700, hvor tre af syv jokere var set i forvejen)
BUD_SKIFT = 8                            # "Har set den": så mange gange pr. rolle pr. dag glider et nyt bud ind
HUSK_SEK = 900                           # smagen bag dagens bud huskes så længe, så et nyt bud kommer med det samme
_L, _HUSK, _REGNER = threading.Lock(), {}, {}
JOKER_GENRE, JOKER_TRAEK, PROFIL_GENRE, PROFIL_TRAEK = 0.6, 0.6, 0.34, 0.4
OENSK_ANKRE, OENSK_ANTAL = 12, 20        # Kan ønskes: højst 12 af profilens titler spørges · roterer blandt de 20 bedste (3.40.1; før 8 og 5 –
                                         # på Jespers profil kom 4 af de 5 fra samme titel, og rollen løb tør efter få dage)
IGEN_DAGE = 14
FAVORIT_ANTAL = 40                       # generelle favoritter: roterer blandt de 40 mest kendte, der klarer gulvet
# profilens fravalg → TMDB's genrer (film og serier). Groft: "anime" spærrer al animation, "musical" al musik – rollen skal være forsigtig
TMDB_FRAVALG = {"gys": {27}, "western": {37}, "musical": {10402}, "anime": {16}, "reality": {10764}}
ROLLER = (("se", "Se nu"), ("oensk", "Kan ønskes"), ("joker", "Jokeren"))


def _grupper():
    P = motor._punkter()
    return [k for k, _, _ in P], {k for k, _, g in P if g == "genrer"}, {k for k, _, g in P if g in ("stemning", "tempo")}


def _staerke(t, keys, ix, graense):
    return {k for k in keys if (t["v"][ix[k]] or 0) >= graense}


def _profil_traek(pos, T, genrer, traek, ix):
    """(profilens hovedgenrer, de træk i stemning og tempo, profilen kan lide) – ud fra de titler, profilen har bedømt positivt."""
    total, g, tr = 0.0, {}, {}
    for k, v in pos:
        w = smag.SNIT_VAEGT[v]
        total += w
        for x in _staerke(T[k], genrer, ix, JOKER_GENRE):
            g[x] = g.get(x, 0) + w
        for x in _staerke(T[k], traek, ix, JOKER_TRAEK):
            tr[x] = tr.get(x, 0) + w
    if not total:
        return set(), set()
    hoved = {x for x, w in g.items() if w / total >= PROFIL_GENRE} or ({max(g, key=g.get)} if g else set())
    return hoved, {x for x, w in tr.items() if w / total >= PROFIL_TRAEK}


def _kendte(T):
    return {k for k, _ in sorted(((k, t["stemmer"]) for k, t in T.items()), key=lambda x: -x[1])[JOKER_FRA:JOKER_KENDTE]}


def _ligner(kind, tmdb):
    from .. import forslag
    return forslag.ligner_alle(kind, tmdb)


def _pris(kind, tmdb):
    """Pointprisen for en film – serier har pris pr. sæson og vises først på kortet."""
    if kind != "movie":
        return None
    try:
        from .. import forslag, point
        return point.film_points((forslag._det(kind, tmdb) or {}).get("runtime"))
    except Exception:
        return None


def _og(navne):
    navne = list(navne)
    return navne[0] if len(navne) == 1 else ", ".join(navne[:-1]) + " og " + navne[-1]


def _og_traek(navne):
    """Som _og, men til træk: begynder to ens ("fokus på dialogen", "fokus på personerne"), siges det fælles kun én gang – "fokus på dialogen og personerne"."""
    navne = list(navne)
    if len(navne) == 2:
        a, b = navne[0].split(" "), navne[1].split(" ")
        n = 0
        while n < min(len(a), len(b)) - 1 and a[n] == b[n]:
            n += 1
        if n:
            return navne[0] + " og " + " ".join(b[n:])
    return _og(navne)


def _gulv(t):
    return JOKER_BEDOEMT_SERIE if t["kind"] == "tv" else JOKER_BEDOEMT


def _se_nu(liste, n, nylig, T):
    """Dagens Se nu blandt de bedste match. liste = [(kind, tmdb, via, point)] i "Lidt af det hele"-rækkefølge."""
    kand = [x for x in liste if x[3] >= SE_MIN][:SE_ANTAL]
    vias = list(dict.fromkeys(x[2] for x in kand))
    if not vias:
        return None, kand
    for i in range(len(vias)):
        via = vias[(n + i) % len(vias)]
        for k, m, v, p in kand:
            if v == via and (k, m) not in nylig:
                return {"kind": k, "tmdb": m, "title": T[(k, m)]["title"], "year": T[(k, m)]["year"], "via": via, "point": p, "linje": "Minder om %s" % via}, kand
    return None, kand


def _joker(alle, T, pos, n, nylig, se, fravalgte):
    """Dagens Joker: en anden hovedgenre, men et træk, profilen kan lide – og høj kvalitet."""
    P, genrer, traek = _grupper()
    ix = {k: i for i, k in enumerate(P)}
    hoved, kan_lide = _profil_traek(pos, T, genrer, traek, ix)
    kendte = _kendte(T)
    se_genrer = _staerke(T[(se["kind"], se["tmdb"])], genrer, ix, JOKER_GENRE) if se else set()
    kand = []
    for k, (point, via, straf) in alle.items():
        t = T[k]
        if not t["maerket"] or k not in kendte or k in fravalgte or (t.get("bedoemmelse") or 0) < _gulv(t) or point >= JOKER_MAX or straf:
            continue
        g = _staerke(t, genrer, ix, JOKER_GENRE)
        bro = _staerke(t, traek, ix, JOKER_TRAEK) & kan_lide
        if not g or g & hoved or not bro or (se_genrer and g <= se_genrer):
            continue
        kand.append({"kind": k[0], "tmdb": k[1], "title": t["title"], "year": t["year"], "point": round(point), "bedoemmelse": t["bedoemmelse"], "stemmer": t["stemmer"],
                     "genrer": sorted(g, key=lambda x: (-(t["v"][ix[x]] or 0), x)), "bro": sorted(bro)})      # den stærkeste genre først – det er den, linjen nævner
    film_foerst = bool(se and se["kind"] == "tv")
    kand.sort(key=lambda x: (film_foerst and x["kind"] != "movie", -x["bedoemmelse"], -x["stemmer"], x["tmdb"]))
    top = kand[:JOKER_ANTAL]
    for i in range(len(top)):
        x = top[(n + i) % len(top)]
        if (x["kind"], x["tmdb"]) not in nylig:
            g = mere.GENRE.get(x["genrer"][0], x["genrer"][0])
            x = {**x, "linje": "Noget andet, end du plejer (%s) – men med %s, som du godt kan lide." % (g, _og_traek([mere.TRAEK.get(b, b) for b in x["bro"][:2]]))}
            return x, top, {"hovedgenrer": sorted(hoved), "kan_lide": sorted(kan_lide)}
    return None, top, {"hovedgenrer": sorted(hoved), "kan_lide": sorted(kan_lide)}


def _oensk(pos, T, svar, fravalg, n, nylig, sete=()):
    """Dagens Kan ønskes: det, TMDB foreslår ud fra profilens egne positive titler – flest fælles titler og danske tekster først."""
    spaer = set().union(*[TMDB_FRAVALG.get(f, set()) for f in fravalg]) if fravalg else set()
    ankre = sorted(pos, key=lambda x: (smag.RAEKKEFOELGE.get(x[1], 9), x[0]))[:OENSK_ANKRE]
    kand = {}
    for k, v in ankre:
        try:
            fundet = _ligner(k[0], k[1])
        except Exception:
            continue
        for it in fundet:
            key = (it["type"], int(it["id"]))
            if key in svar or key in T or key in sete or (spaer and spaer & set(it.get("genres") or [])):
                continue
            c = kand.setdefault(key, {"kind": key[0], "tmdb": key[1], "title": it["title"], "year": it["year"], "poster": it.get("poster") or "", "dansk": bool(it.get("dansk")),
                                      "ankre": [], "vaegt": 0.0, "pos": it["pos"]})
            c["ankre"].append(T[k]["title"])
            c["vaegt"] += smag.SNIT_VAEGT[v]          # Elsker 2, Kan lide 1 – danske tekster tæller som en halv Elsker
            c["pos"] = min(c["pos"], it["pos"])
    top = sorted(kand.values(), key=lambda c: (-(c["vaegt"] + (1 if c["dansk"] else 0)), c["pos"], c["tmdb"]))[:OENSK_ANTAL]
    # 3.40.1: dag for dag skiftes der mellem de af profilens titler, ønskerne bygger på (som Se nu) – så én titel ikke driver alle ugens ønsker
    vias = list(dict.fromkeys(x["ankre"][0] for x in top))
    for i in range(len(vias)):
        via = vias[(n + i) % len(vias)]
        for x in top:
            if x["ankre"][0] == via and (x["kind"], x["tmdb"]) not in nylig:
                return {**x, "pris": _pris(x["kind"], x["tmdb"]), "linje": "Fordi du kunne lide %s" % _og(x["ankre"][:2])}, top
    return None, top


def _favoritter(T, n, nylig, ude):
    """Generelle favoritter til profiler uden nok svar: (Se nu, Jokeren) blandt de mest kendte titler, der klarer kvalitetsgulvet og er uden tydelig vold, uhygge og sex."""
    P, genrer, _ = _grupper()
    ix = {k: i for i, k in enumerate(P)}
    felt = [t for t in sorted(T.values(), key=lambda t: (-t["stemmer"], t["tmdb"])) if t["maerket"] and (t["kind"], t["tmdb"]) not in ude and (t.get("bedoemmelse") or 0) >= JOKER_BEDOEMT
            and not any(((t.get("graenser") or {}).get(g) or 0) >= 0.6 for g in ("vold", "uhygge", "sex"))][:FAVORIT_ANTAL]
    film = [t for t in felt if t["kind"] == "movie"] or felt
    se = None
    for i in range(len(film)):
        t = film[(n + i) % len(film)]
        if (t["kind"], t["tmdb"]) not in nylig:
            se = {"kind": t["kind"], "tmdb": t["tmdb"], "title": t["title"], "year": t["year"], "linje": "En af de mest elskede titler på Stream365."}
            break
    joker = None
    if se:
        sg = _staerke(T[(se["kind"], se["tmdb"])], genrer, ix, JOKER_GENRE)
        andre = [t for t in felt if (t["kind"], t["tmdb"]) != (se["kind"], se["tmdb"]) and not (_staerke(t, genrer, ix, JOKER_GENRE) & sg)]
        andre.sort(key=lambda t: (t["kind"] == se["kind"], -t["stemmer"]))
        for i in range(len(andre)):
            t = andre[(n * 7 + i) % len(andre)]
            if (t["kind"], t["tmdb"]) not in nylig:
                joker = {"kind": t["kind"], "tmdb": t["tmdb"], "title": t["title"], "year": t["year"], "linje": "Noget helt andet, hvis du vil prøve en anden slags i aften."}
                break
    return se, joker


def dagens(uid, pid, dag, historik=(), _husk=None, ekstra=()):
    """Dagens bud for en profil. historik = [(dato, (kind, tmdb))] for tidligere dage. Gemmer intet.
    → {"dag", "bud": {"se", "oensk", "joker"}, "kandidater": {...}, "profil": {...}, "tilstand": "personlig" | "favoritter"}"""
    uid, pid = int(uid), int(pid)
    n = dag.toordinal()
    nylig = {k for d, k in historik if 0 < (dag - d).days <= IGEN_DAGE} | set(ekstra or ())      # ekstra: det, profilen allerede har fået vist i dag
    nylig |= motor.standup()                        # 3.53.2: stand-up anbefales ikke i de tre bud (Jesper)
    T = motor.titler()
    svar = selvset.svar_for(pid) if pid else {}
    q = selvset.spoergsmaal(uid, pid) if pid else {"fravalg": [], "form": "begge"}
    fravalg = set(q["fravalg"])
    pos = [(k, v) for k, v in sorted(svar.items()) if v in smag.VAEGT and k in T]
    if _husk is not None and "r" in _husk:          # forloeb(): smagen og det sete er de samme alle dagene – regn det én gang
        r, sete = _husk["r"], _husk["sete"]
    else:
        sete = setreg.spring_over(uid, pid)         # 3.38.0: Set af mig + Set på kontoen
        r = smag.regn(svar, fravalg, q["form"] or "begge", med_alle=True, spring=sete) if pid else {"grund": "Hele familien"}
        if _husk is not None:
            _husk["r"], _husk["sete"] = r, sete
    ude = {k for k, v in svar.items() if v in smag.VAEGT or v == "ikke_for_mig"} | sete
    ud = {"dag": dag.isoformat(), "bud": {"se": None, "oensk": None, "joker": None}, "kandidater": {}, "profil": {}}
    if r["grund"]:
        ud["tilstand"] = "favoritter"
        ud["bud"]["se"], ud["bud"]["joker"] = _favoritter(T, n, nylig, ude)
    else:
        ud["tilstand"] = "personlig"
        liste = [(x["kind"], x["tmdb"], x.get("via") or "", x["score"]) for x in r["metoder"].get("blandet") or []]
        se, kand = _se_nu(liste, n, nylig, T)
        ud["bud"]["se"] = se
        ud["kandidater"]["se"] = [{"title": T[(k, m)]["title"], "via": v, "point": p} for k, m, v, p in kand]
        FK = selvset.fravalg_kort() if fravalg else {}
        fravalgte = {k for k, f in FK.items() if f & fravalg}
        joker, top, prof = _joker(r["alle"], T, pos, n, nylig | ({(se["kind"], se["tmdb"])} if se else set()), se, fravalgte)
        ud["bud"]["joker"], ud["profil"] = joker, prof
        ud["kandidater"]["joker"] = [{"title": x["title"], "point": x["point"], "bedoemmelse": x["bedoemmelse"], "genrer": x["genrer"], "bro": x["bro"]} for x in top]
    if pos:
        oensk, top = _oensk(pos, T, svar, fravalg, n, nylig, sete)
        ud["bud"]["oensk"] = oensk
        ud["kandidater"]["oensk"] = [{"title": x["title"], "ankre": x["ankre"], "dansk": x["dansk"]} for x in top]
    return ud


def forloeb(uid, pid, dage=7, start=None):
    """Buddene for de næste dage, regnet én dag ad gangen, så reglen om 14 dage virker. Til Fangarr – intet gemmes."""
    start = start or datetime.date.today()
    historik, ud, husk = [], [], {}
    for i in range(max(1, min(int(dage), 14))):
        dag = start + datetime.timedelta(days=i)
        d = dagens(uid, pid, dag, historik, husk)
        for b in d["bud"].values():
            if b:
                historik.append((dag, (b["kind"], b["tmdb"])))
        ud.append(d)
    return ud


def for_fangarr(pid, dage=7, hent=False):
    """Til fanen Smag: profilens bud for i dag og de næste dage, med kandidaterne bag – og set-registerets tal."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return {"fejl": "Vælg en profil."}
    konto = next((p["konto"] for p in smag.for_fangarr(pid).get("profiler") or [] if p["pid"] == pid), None)
    if konto is None:
        return {"fejl": "Profilen findes ikke."}
    try:
        setreg.hent(konto) if hent else setreg.frisk(konto)      # kontoens historik: hentes, når den mangler eller er gammel
        f = forloeb(konto, pid, dage)
        sete = setreg.oversigt(konto, pid)
    except Exception as e:
        return {"fejl": e.__class__.__name__}
    return {"roller": [{"key": k, "navn": n} for k, n in ROLLER], "dage": f, "set": sete, "gemt": gemt_tal(konto, pid), "gennemgang": gennemgang.tal(konto, pid) if pid else None,
            "regler": {"se_min": SE_MIN, "se_antal": SE_ANTAL, "joker_max": JOKER_MAX, "joker_bedoemt": JOKER_BEDOEMT, "joker_bedoemt_serie": JOKER_BEDOEMT_SERIE, "joker_fra": JOKER_FRA, "joker_kendte": JOKER_KENDTE, "skift": BUD_SKIFT,
                       "igen_dage": IGEN_DAGE}}


# ---------------------------------------------------------------- 3.39.0, trin S2: dagens bud gemmes og vises i guiden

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
    # status: vist (det bud, der står der nu) · set (profilen trykkede "Har set den") · tom (dagen er regnet, men rollen fik intet bud)
    _run("CREATE TABLE IF NOT EXISTS b_bud (id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER NOT NULL, pid INTEGER NOT NULL, dag TEXT NOT NULL, rolle TEXT NOT NULL,"
         " nr INTEGER NOT NULL, kind TEXT, tmdb INTEGER, title TEXT, year TEXT, poster TEXT, linje TEXT, pris INTEGER, status TEXT NOT NULL DEFAULT 'vist',"
         " foer TEXT, liste INTEGER, at TEXT, set_at TEXT)")
    _run("CREATE INDEX IF NOT EXISTS b_bud_dag ON b_bud (uid, pid, dag)")


def _dagens_rk(uid, pid, dag):
    return _rows("SELECT * FROM b_bud WHERE uid=? AND pid=? AND dag=? ORDER BY rolle, nr", (uid, pid, dag.isoformat()))


def _foer(uid, pid, dag):
    """Det, profilen har fået vist de seneste IGEN_DAGE dage (før i dag): [(dato, (kind, tmdb))]."""
    fra = (dag - datetime.timedelta(days=IGEN_DAGE)).isoformat()
    return [(datetime.date.fromisoformat(r["dag"]), (r["kind"], r["tmdb"]))
            for r in _rows("SELECT dag, kind, tmdb FROM b_bud WHERE uid=? AND pid=? AND dag>=? AND dag<? AND tmdb IS NOT NULL", (uid, pid, fra, dag.isoformat()))]


def _husk_for(uid, pid, dag):
    """Smagen og det sete bag dagens bud, husket i et kvarter – så længe profilens bedømmelser, fravalg og film/serie-valg er de samme."""
    svar = selvset.svar_for(pid) if pid else {}
    q = selvset.spoergsmaal(uid, pid) if pid else {"fravalg": [], "form": ""}
    sig = (dag.isoformat(), tuple(sorted((k, v) for k, v in svar.items() if v in smag.VAEGT or v == "ikke_for_mig")), tuple(sorted(q["fravalg"])), q["form"] or "")
    with _L:
        h = _HUSK.get((uid, pid))
        if not h or h["sig"] != sig or time.time() - h["at"] > HUSK_SEK:
            h = _HUSK[(uid, pid)] = {"sig": sig, "at": time.time(), "husk": {}}
        for k in [k for k, v in _HUSK.items() if time.time() - v["at"] > HUSK_SEK * 4]:
            del _HUSK[k]
        return h["husk"]


def _gem(uid, pid, dag, rolle, nr, b):
    """Gem ét bud, som det skal stå i guiden: læselig titel og plakat. Titler i Plex slås op i kataloget; ønsker har titel og plakat med fra TMDB."""
    k = (b["kind"], int(b["tmdb"]))
    title, year, poster = b.get("title") or "", b.get("year") or "", b.get("poster") or ""
    if rolle != "oensk":
        try:
            L = forside._laeselige([k])
            if k in L:
                title, year = L[k]
            poster = mere._plakater([k]).get(k, "") or poster
        except Exception:
            pass
    try:
        liste = guide.ny_liste(uid, "bud_" + rolle, [k], motor=motor.MOTOR_VERSION, pid=pid)
    except Exception:
        liste = 0
    _run("INSERT INTO b_bud (uid, pid, dag, rolle, nr, kind, tmdb, title, year, poster, linje, pris, status, liste, at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'vist',?,?)",
         (uid, pid, dag.isoformat(), rolle, nr, k[0], k[1], str(title), str(year or ""), poster, b.get("linje") or "", b.get("pris"), liste, _nu().isoformat(timespec="seconds")))


def _sikr(uid, pid, dag):
    """Dagens bud for profilen – regnes og gemmes første gang, de bliver bedt om den dag."""
    rk = _dagens_rk(uid, pid, dag)
    if rk:
        return rk
    with _L:
        i_gang = _REGNER.get((uid, pid, dag.isoformat()))
        if i_gang and time.time() - i_gang < 60:
            return []                                            # en anden forespørgsel regner allerede – guiden spørger igen om lidt
        _REGNER[(uid, pid, dag.isoformat())] = time.time()
    try:
        try:
            setreg.frisk(uid)
        except Exception:
            pass
        d = dagens(uid, pid, dag, _foer(uid, pid, dag), _husk_for(uid, pid, dag))
        if not _dagens_rk(uid, pid, dag):
            for rolle, _ in ROLLER:
                b = d["bud"].get(rolle)
                if b:
                    _gem(uid, pid, dag, rolle, 1, b)
                else:
                    _run("INSERT INTO b_bud (uid, pid, dag, rolle, nr, status, at) VALUES (?,?,?,?,1,'tom',?)", (uid, pid, dag.isoformat(), rolle, _nu().isoformat(timespec="seconds")))
    finally:
        with _L:
            _REGNER.pop((uid, pid, dag.isoformat()), None)
    return _dagens_rk(uid, pid, dag)


def _ud(uid, pid, rk, sidst=None):
    """Svaret til guiden: ét kort pr. rolle – det bud, der står der nu, eller en tom plads med en forklaring."""
    T = motor.titler()
    kort = []
    for rolle, navn in ROLLER:
        mine = [r for r in rk if r["rolle"] == rolle]
        nu = next((r for r in reversed(mine) if r["status"] == "vist"), None)
        sete = sum(1 for r in mine if r["status"] == "set")
        if nu:
            kort.append({"rolle": rolle, "navn": navn, "type": nu["kind"], "id": nu["tmdb"], "title": nu["title"], "year": nu["year"], "poster": nu["poster"], "linje": nu["linje"],
                         "pris": nu["pris"], "liste": nu["liste"] or 0, "kan_set": bool(pid)})
        elif sete:
            kort.append({"rolle": rolle, "navn": navn, "tom": "Jeg har ikke flere bud her i dag. Der kommer et nyt i morgen."})
    ud = {"on": True, "bud": kort, "gen": gennemgang.antal(uid, pid) if pid else 0}      # 3.41.0: så mange titler kan profilen gå igennem
    if sidst:
        ud["sidst"] = {**sidst, "kan_bedoemmes": sidst["rolle"] != "oensk" and (sidst["type"], sidst["id"]) in T}
    return ud


def _skift(uid, pid, dag, rolle, rk):
    """Et nyt bud til rollen, efter at profilen har set det, der stod der. Intet nyt, når loftet er nået, eller der ikke er flere gode kandidater."""
    mine = [r for r in rk if r["rolle"] == rolle]
    if sum(1 for r in mine if r["status"] == "set") > BUD_SKIFT:
        return
    vist = {(r["kind"], r["tmdb"]) for r in rk if r["tmdb"] is not None}
    try:
        d = dagens(uid, pid, dag, _foer(uid, pid, dag), _husk_for(uid, pid, dag), ekstra=vist)
    except Exception as e:
        if D.get("log"):
            D["log"].warning("Buddy: et nyt bud kunne ikke findes (%s)", e.__class__.__name__)
        return
    b = d["bud"].get(rolle)
    if b and (b["kind"], int(b["tmdb"])) not in vist:
        _gem(uid, pid, dag, rolle, max(r["nr"] for r in mine) + 1, b)


def for_guiden(uid, pid, hvad="", rolle="", kind=None, tmdb=None, dag=None, foer=""):
    """Dine tre bud i guiden. hvad: "" (dagens bud) · "set" (Har set den på et bud) · "fortryd" (det seneste Har set den i rollen) ·
    "titel" / "titel_fortryd" (Har set den på titelkortet). Konti uden Buddy får {"on": False}; en profil, der ikke er kontoens, får ingen bud."""
    if not guide.er_til(uid):
        return {"on": False}
    try:
        uid, pid = int(uid), int(pid)
    except (TypeError, ValueError):
        return {"on": True, "bud": []}
    if not profil.findes(uid, pid):
        return {"on": True, "bud": []}
    dag = dag or _nu().date()
    if hvad in ("titel", "titel_fortryd"):
        try:
            tmdb = int(tmdb)
        except (TypeError, ValueError):
            return {"on": True, "ok": False}
        if not pid or kind not in ("movie", "tv") or not selvset._rate_ok(uid) or not _rows("SELECT 1 x FROM b_title WHERE kind=? AND tmdb=? AND i_plex=1", (kind, tmdb)):
            return {"on": True, "ok": False}                     # kun titler, der ligger i Plex – det er dem, titelkortet viser knappen på
        if hvad == "titel":
            foer = setreg.marker(uid, pid, kind, tmdb)
            return {"on": True, "ok": foer is not None, "set": setreg.tilstand(uid, pid, kind, tmdb), "foer": foer or ""}
        ok = setreg.svar(pid, kind, tmdb) == "set" and setreg.fortryd(uid, pid, kind, tmdb, foer if foer in ("ikke_set", "ved_ikke", "ikke") else "")
        return {"on": True, "ok": bool(ok), "set": setreg.tilstand(uid, pid, kind, tmdb)}
    rk = _sikr(uid, pid, dag)
    if not rk:
        return {"on": True, "bud": [], "venter": True}
    if hvad not in ("set", "fortryd") or not pid or rolle not in dict(ROLLER) or not selvset._rate_ok(uid):
        return _ud(uid, pid, rk)
    try:
        tmdb = int(tmdb)
    except (TypeError, ValueError):
        return _ud(uid, pid, rk)
    mine = [r for r in rk if r["rolle"] == rolle]
    if hvad == "set":
        nu = next((r for r in reversed(mine) if r["status"] == "vist" and (r["kind"], r["tmdb"]) == (kind, tmdb)), None)
        if not nu:
            # 3.56.0: buddet er ikke længere dagens (fx en side, der har stået åben siden i går) – trykket gemmes alligevel i set-registeret,
            # så knappen aldrig er "død" (Jesper 11. dec.: "jeg kan ikke trykke har set den på kortet")
            if not _rows("SELECT 1 x FROM b_bud WHERE uid=? AND pid=? AND kind=? AND tmdb=?", (uid, pid, kind, tmdb)) or setreg.marker(uid, pid, kind, tmdb) is None:
                return _ud(uid, pid, rk)
            t = next((r["title"] for r in rk if (r["kind"], r["tmdb"]) == (kind, tmdb)), "")
            return _ud(uid, pid, _dagens_rk(uid, pid, dag), sidst={"rolle": rolle, "type": kind, "id": tmdb, "title": t, "uden_fortryd": True})
        foer = setreg.marker(uid, pid, kind, tmdb)
        if foer is None:
            return _ud(uid, pid, rk)
        _run("UPDATE b_bud SET status='set', foer=?, set_at=? WHERE id=?", (foer, _nu().isoformat(timespec="seconds"), nu["id"]))
        _skift(uid, pid, dag, rolle, _dagens_rk(uid, pid, dag))
        return _ud(uid, pid, _dagens_rk(uid, pid, dag), sidst={"rolle": rolle, "type": kind, "id": tmdb, "title": nu["title"]})
    # fortryd: kun det seneste "Har set den" i rollen – buddet, der gled ind bagefter, tages væk igen
    sete = [r for r in mine if r["status"] == "set"]
    if not sete or (sete[-1]["kind"], sete[-1]["tmdb"]) != (kind, tmdb):
        return _ud(uid, pid, rk)
    sidste = sete[-1]
    setreg.fortryd(uid, pid, kind, tmdb, sidste["foer"] or "")
    _run("DELETE FROM b_bud WHERE uid=? AND pid=? AND dag=? AND rolle=? AND nr>?", (uid, pid, dag.isoformat(), rolle, sidste["nr"]))
    _run("UPDATE b_bud SET status='vist', foer=NULL, set_at=NULL WHERE id=?", (sidste["id"],))
    return _ud(uid, pid, _dagens_rk(uid, pid, dag))


def gemt_tal(uid, pid, dage=30):
    """Til Fangarr: hvor ofte profilen har trykket "Har set den" pr. rolle de seneste dage – viser, om en rolle (fx Jokeren) rammer det sete oftere end de andre."""
    fra = (_nu().date() - datetime.timedelta(days=dage)).isoformat()
    tal = {r: {"vist": 0, "set": 0} for r, _ in ROLLER}
    for r in _rows("SELECT rolle, status, COUNT(*) n FROM b_bud WHERE uid=? AND pid=? AND dag>=? AND tmdb IS NOT NULL GROUP BY rolle, status", (int(uid), int(pid), fra)):
        if r["rolle"] in tal:
            tal[r["rolle"]]["vist"] += r["n"]
            if r["status"] == "set":
                tal[r["rolle"]]["set"] += r["n"]
    return {"dage": dage, "roller": tal}


def ryd_profil(pid):
    _run("DELETE FROM b_bud WHERE pid=?", (int(pid),))


def ryd_konto(uid):
    _run("DELETE FROM b_bud WHERE uid=?", (int(uid),))
