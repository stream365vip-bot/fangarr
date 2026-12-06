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
"""
import datetime

from . import katalog, mere, motor, profil, selvset, setreg, smag

D = {}
SE_MIN, SE_ANTAL = 65, 15                # Se nu: lighed mindst 65, blandt de 15 bedste
JOKER_MAX, JOKER_BEDOEMT, JOKER_ANTAL = 60, 7.3, 20   # Jokeren: ikke allerede et match · bedømmelse mindst 7,3 · roterer blandt 20
JOKER_FRA, JOKER_KENDTE = 100, 700       # … og blandt plads 100–700 i kendthed: de 100 mest kendte har de fleste set (Gemini og ChatGPT 6. dec.)
JOKER_GENRE, JOKER_TRAEK, PROFIL_GENRE, PROFIL_TRAEK = 0.6, 0.6, 0.34, 0.4
OENSK_ANKRE, OENSK_ANTAL = 8, 5          # Kan ønskes: højst 8 af profilens titler spørges · roterer blandt de 5 bedste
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
        if not t["maerket"] or k not in kendte or k in fravalgte or (t.get("bedoemmelse") or 0) < JOKER_BEDOEMT or point >= JOKER_MAX or straf:
            continue
        g = _staerke(t, genrer, ix, JOKER_GENRE)
        bro = _staerke(t, traek, ix, JOKER_TRAEK) & kan_lide
        if not g or g & hoved or not bro or (se_genrer and g <= se_genrer):
            continue
        kand.append({"kind": k[0], "tmdb": k[1], "title": t["title"], "year": t["year"], "point": round(point), "bedoemmelse": t["bedoemmelse"], "stemmer": t["stemmer"],
                     "genrer": sorted(g), "bro": sorted(bro)})
    film_foerst = bool(se and se["kind"] == "tv")
    kand.sort(key=lambda x: (film_foerst and x["kind"] != "movie", -x["bedoemmelse"], -x["stemmer"], x["tmdb"]))
    top = kand[:JOKER_ANTAL]
    for i in range(len(top)):
        x = top[(n + i) % len(top)]
        if (x["kind"], x["tmdb"]) not in nylig:
            g = mere.GENRE.get(x["genrer"][0], x["genrer"][0])
            x = {**x, "linje": "Noget andet, end du plejer (%s) – men med %s, som du godt kan lide." % (g, _og([mere.TRAEK.get(b, b) for b in x["bro"][:2]]))}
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
    for i in range(len(top)):
        x = top[(n + i) % len(top)]
        if (x["kind"], x["tmdb"]) not in nylig:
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


def dagens(uid, pid, dag, historik=(), _husk=None):
    """Dagens bud for en profil. historik = [(dato, (kind, tmdb))] for tidligere dage. Gemmer intet.
    → {"dag", "bud": {"se", "oensk", "joker"}, "kandidater": {...}, "profil": {...}, "tilstand": "personlig" | "favoritter"}"""
    uid, pid = int(uid), int(pid)
    n = dag.toordinal()
    nylig = {k for d, k in historik if 0 < (dag - d).days <= IGEN_DAGE}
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
    return {"roller": [{"key": k, "navn": n} for k, n in ROLLER], "dage": f, "set": sete,
            "regler": {"se_min": SE_MIN, "se_antal": SE_ANTAL, "joker_max": JOKER_MAX, "joker_bedoemt": JOKER_BEDOEMT, "joker_fra": JOKER_FRA, "joker_kendte": JOKER_KENDTE,
                       "igen_dage": IGEN_DAGE}}
