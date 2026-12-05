"""Buddys motor (trin A, Fangarr 3.19.0; version 2 i 3.20.0): én fælles beregning, som alle Buddys funktioner skal bruge.

Trin A bruger kun ligheden mellem to titler ("Ligner" under Guide › Buddy › Titler, kun for Jesper), så det kan ses på rigtige titler,
om mærkerne holder, og hvilken regnemetode og hvilke vægte der giver de bedste forslag. Ingen AI, ingen udgift, intet i guiden.

- En titels værdi på et punkt: TMDB's værdi går forud, ellers AI'ens (samme regel som på titelsiden).
- "Ved ikke" (None) springes over. Ligheden ganges med dækningen: hvor stor en del af vægten der kunne sammenlignes.
- Grænserne (Grafisk vold osv.) tæller ikke i ligheden – de er krav. Familievenlig tæller med som smag (under Stemning).
- Film/serie er et krav, ikke et lighedspunkt.
- Hver gruppes vægt deles ligeligt mellem gruppens punkter, så en gruppe med mange punkter ikke fylder mere.

Version 2 (3.20.0) – efter første test (Saving Private Ryan gav The Last Duel og Amistad): den samlede beregning lod ét stemningspunkt
veje 30/9, mens én genre vejede 20/18, og gruppevægtene var derfor ikke faste. Tre lag, der kan slås til hver for sig:
- B · lighed pr. gruppe: overlap regnes for hver gruppe for sig og lægges sammen med de faste gruppevægte. En gruppe, hvor ingen af de to
  titler har noget (eller intet kan sammenlignes), springes over, og vægten fordeles på de øvrige.
- C · sjældne træk vejer mere – kun i Genrer og Miljø og tid. Dæmpet (kvadratrod) og holdt mellem SJ_MIN og SJ_MAX. Gruppens vægt ændres ikke.
- D · lille tillæg for fælles nøgleord fra TMDB – kun til at sortere de KAND bedste om. Ord på mere end ORD_MAX_ANDEL af biblioteket tæller
  ikke, hvert ord giver højst 0,4 af tillægget, og tillægget kan kun hæve. Nøgleord vises kun i Fangarr, aldrig for kunderne.
"""
import json
import math

from . import katalog

D = {}
MOTOR_VERSION = 2
METODER = [
    {"key": "overlap", "navn": "Overlap", "tekst": "Hvor meget de to titler har til fælles af det, de tilsammen har. Fælles nuller giver ingen bonus."},
    {"key": "afstand_uden_nul", "navn": "Afstand uden fælles nuller", "tekst": "Hvor tæt de ligger på hvert punkt – men kun punkter, hvor mindst én af dem har en værdi."},
    {"key": "faelles", "navn": "Fælles træk", "tekst": "Hvor meget de to titler har de samme stærke træk (cosinus)."},
    {"key": "afstand", "navn": "Afstand på alle punkter", "tekst": "Hvor tæt de ligger på alle punkter, også dem hvor begge står på 0. Med som reference."},
]
GRUPPER = [("stemning", "Stemning og tone"), ("tempo", "Tempo og oplevelse"), ("genrer", "Genrer"), ("miljo", "Miljø og tid"), ("form", "Form og sprog")]
STD = {"metode": "overlap", "vaegte": {"stemning": 30, "tempo": 30, "genrer": 20, "miljo": 15, "form": 5}}
LAG_STD = {"b": True, "c": True, "d": True, "tillaeg": 5.0}   # version 2 er slået til, til Jesper vælger andet
SJ_GRUPPER = ("genrer", "miljo")             # lag C gælder kun her (ikke stemning og tempo, hvor de almindelige punkter er kernen)
SJ_MIN, SJ_MAX = 0.75, 2.0                   # gulv og loft for sjældenhedsvægten
ORD_MAX_ANDEL = 0.05                         # et nøgleord på mere end 5 % af titlerne er for almindeligt til at tælle
ORD_LAV, ORD_HOEJ = 0.2, 0.4                 # hvert fælles ord giver 0,2–0,4 af det fulde tillæg (mindst tre ord til fuldt tillæg)
KAND = 50                                    # lag D sorterer kun de 50 bedste kandidater om
TILLAEG_MAX = 20.0
LAVT = 0.4                                   # under dette kendskab vises titlen ikke som forslag
_IKKE = ("film", "serie")                    # krav, ikke lighedspunkter
_FLYT = {"familievenlig": "stemning"}        # ligger under Grænser i kataloget, men er smag


def _punkter():
    """[(key, navn, gruppe)] for de punkter, der tæller i ligheden."""
    ud = []
    for p in katalog.PUNKTER:
        g = _FLYT.get(p["key"], p["gruppe"])
        if p["key"] not in _IKKE and g in dict(GRUPPER):
            ud.append((p["key"], p["navn"], g))
    return ud


def indst():
    try:
        v = json.loads(D["kv_get"]("buddy_motor") or "{}")
    except (TypeError, ValueError):
        v = {}
    m = v.get("metode") if v.get("metode") in [x["key"] for x in METODER] else STD["metode"]
    vg = {}
    for g, _ in GRUPPER:
        try:
            vg[g] = max(0.0, min(100.0, float((v.get("vaegte") or {}).get(g, STD["vaegte"][g]))))
        except (TypeError, ValueError):
            vg[g] = STD["vaegte"][g]
    return {"metode": m, "vaegte": vg, "lag": _lag(v.get("lag")), "valgt": bool(v.get("valgt")), "valgt_at": v.get("valgt_at") or ""}


def _lag(x, grund=None):
    """Hvilke af lagene B, C og D der er slået til, og hvor stort nøgleordstillægget højst må være (point på 0–100)."""
    ud = dict(grund or LAG_STD)
    if isinstance(x, dict):
        for k in ("b", "c", "d"):
            if k in x:
                ud[k] = bool(x[k])
        if "tillaeg" in x:
            try:
                ud["tillaeg"] = max(0.0, min(TILLAEG_MAX, float(str(x["tillaeg"]).replace(",", "."))))
            except (TypeError, ValueError):
                pass
    if not ud["b"]:                                              # C og D bygger på B
        ud["c"] = ud["d"] = False
    return ud


def gem_indst(metode, vaegte, nu="", lag=None):
    cur = _ren(metode, vaegte, lag)
    D["kv_set"]("buddy_motor", json.dumps({**cur, "valgt": True, "valgt_at": nu, "version": MOTOR_VERSION}))
    return indst()


def _ren(metode, vaegte, lag=None):
    s = indst()
    m = metode if metode in [x["key"] for x in METODER] else s["metode"]
    vg = dict(s["vaegte"])
    for g, _ in GRUPPER:
        if isinstance(vaegte, dict) and g in vaegte:
            try:
                vg[g] = max(0.0, min(100.0, float(str(vaegte[g]).replace(",", "."))))
            except (TypeError, ValueError):
                pass
    return {"metode": m, "vaegte": vg, "lag": _lag(lag, s["lag"])}


# ---------------------------------------------------------------- titlerne i hukommelsen

_C = {"stempel": None, "T": {}, "sj": [], "ordv": {}, "df": []}


def _rows(sql, args=()):
    con = D["db"]()
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()


def titler():
    """{(kind, tmdb): titel} med værdier klar til sammenligning. Læses ind igen, når noget i kataloget er ændret."""
    st = _rows("SELECT COUNT(*) n, COALESCE(MAX(marked_at),'') m, COALESCE(MAX(facts_at),'') f, COALESCE(SUM(i_plex),0) p FROM b_title")[0]
    stempel = (st["n"], st["m"], st["f"], st["p"], katalog.KATALOG_VERSION)
    if _C["stempel"] == stempel:
        return _C["T"]
    P = _punkter()
    T = {}
    for r in _rows("SELECT kind, tmdb, title, year, facts, tmdb_marks, ai_marks, kendskab FROM b_title WHERE i_plex=1 AND facts IS NOT NULL AND tmdb_marks IS NOT NULL"):
        try:
            tm, am, f = json.loads(r["tmdb_marks"]), json.loads(r["ai_marks"]) if r["ai_marks"] else {}, json.loads(r["facts"])
        except (TypeError, ValueError):
            continue
        v = []
        for k, _, _ in P:
            x = tm.get(k)
            if x is None:
                x = am.get(k)
            v.append(x)
        T[(r["kind"], r["tmdb"])] = {"kind": r["kind"], "tmdb": r["tmdb"], "title": r["title"] or "", "year": r["year"], "v": v,
                                     "maerket": bool(r["ai_marks"]), "kendskab": r["kendskab"], "spilletid": f.get("spilletid"),
                                     "afsluttet": (f.get("serie_status") or "") in ("Ended", "Canceled"), "graenser": {k: am.get(k) for k in SPAER},
                                     "ord": frozenset(str(o).strip().lower() for o in (f.get("noegleord") or []) if str(o).strip()),
                                     "stemmer": f.get("stemmer") or 0, "sprog": f.get("sprog") or ""}
    sj, df = _sjaelden(P, T)
    _C.update(stempel=stempel, T=T, sj=sj, df=df, ordv=_ordvaegte(T))
    return T


def _sjaelden(P, T):
    """Lag C: en faktor pr. punkt efter, hvor få titler der har det. Kun i SJ_GRUPPER; alle andre punkter får 1. Returnerer (faktorer, antal titler pr. punkt)."""
    n = len(T)
    df = [sum(1 for t in T.values() if (t["v"][i] or 0) >= 0.3) for i in range(len(P))]
    raa = [math.sqrt(math.log((n + 1) / (d + 1))) if n and g in SJ_GRUPPER else None for d, (_, _, g) in zip(df, P)]
    ud = [1.0] * len(P)
    for g in SJ_GRUPPER:
        idx = [i for i, (_, _, pg) in enumerate(P) if pg == g]
        snit = sum(raa[i] for i in idx) / len(idx) if idx and n else 0
        for i in idx:
            ud[i] = max(SJ_MIN, min(SJ_MAX, raa[i] / snit)) if snit else 1.0
    return ud, df


def _ordvaegte(T):
    """Lag D: {nøgleord: sjældenhed 0–1} for de ord, der kan tælle – på mindst to titler og højst ORD_MAX_ANDEL af biblioteket."""
    n, tael = len(T), {}
    for t in T.values():
        for o in t["ord"]:
            tael[o] = tael.get(o, 0) + 1
    if n < 2:
        return {}
    loft = max(2, int(n * ORD_MAX_ANDEL))
    return {o: min(1.0, math.log(n / d) / math.log(n / 2)) if n > 2 else 1.0 for o, d in tael.items() if 2 <= d <= loft}


def faelles_ord(a, b):
    """[(ord, sjældenhed)] for de nøgleord, to titler deler, og som kan tælle. Sjældneste først."""
    V = _C["ordv"]
    return sorted(((o, V[o]) for o in a["ord"] & b["ord"] if o in V), key=lambda z: (-z[1], z[0]))


def ord_tillaeg(a, b, tillaeg):
    """(tillæg 0–1, [de fælles ord]). Hvert ord giver ORD_LAV–ORD_HOEJ af det fulde tillæg, så ét tilfældigt fælles ord ikke bærer en titel ind."""
    F = faelles_ord(a, b)
    andel = min(1.0, sum(ORD_LAV + (ORD_HOEJ - ORD_LAV) * r for _, r in F))
    return (tillaeg / 100.0) * andel, [o for o, _ in F]


SPAER = ("vold", "uhygge", "tung", "sex", "sprog")


def krav_ok(t, krav):
    """De hårde krav i en ønskeseddel. krav = {kind, min_min, max_min, afsluttet, udeluk: [(kind, tmdb)], spaer: [punkter]}. Bruges af alle indgange."""
    krav = krav or {}
    if krav.get("kind") and t["kind"] != krav["kind"]:
        return False
    if (t["kind"], t["tmdb"]) in (krav.get("udeluk") or ()):
        return False
    tid = t.get("spilletid")
    if krav.get("max_min") and (tid is None or tid > krav["max_min"]):
        return False
    if krav.get("min_min") and (tid is None or tid < krav["min_min"]):
        return False
    if krav.get("afsluttet") and t["kind"] == "tv" and not t.get("afsluttet"):
        return False
    for k in krav.get("spaer") or ():
        if (t["graenser"].get(k) or 0) >= katalog.SPAER_FRA:
            return False
    return True


# ---------------------------------------------------------------- lighed

def _vaegt_pr_punkt(vaegte):
    P = _punkter()
    n = {}
    for _, _, g in P:
        n[g] = n.get(g, 0) + 1
    return [vaegte.get(g, 0) / n[g] for _, _, g in P]


def lighed(a, b, w, metode):
    """(lighed 0–1, dækning 0–1) mellem to titlers værdier. Dækning = andelen af vægten på a's kendte punkter, som også er kendt hos b."""
    kendt = sammen = 0.0
    s1 = s2 = s3 = 0.0
    for x, y, v in zip(a, b, w):
        if x is None or not v:
            continue
        kendt += v
        if y is None:
            continue
        sammen += v
        if metode == "afstand":
            s1 += v * (1 - abs(x - y))
            s2 += v
        elif metode == "afstand_uden_nul":
            if x or y:
                s1 += v * (1 - abs(x - y))
                s2 += v
        elif metode == "faelles":
            s1 += v * x * y
            s2 += v * x * x
            s3 += v * y * y
        else:                                                     # overlap
            s1 += v * min(x, y)
            s2 += v * max(x, y)
    if not kendt or not sammen:
        return 0.0, 0.0
    if metode == "faelles":
        sim = s1 / math.sqrt(s2 * s3) if s2 and s3 else 0.0
    else:
        sim = s1 / s2 if s2 else 0.0
    return sim, sammen / kendt


def _gruppe_idx():
    P = _punkter()
    return [(g, [i for i, (_, _, pg) in enumerate(P) if pg == g]) for g, _ in GRUPPER]


def lighed_grupper(a, b, vaegte, sj=None):
    """Lag B (og C, når sj er givet): overlap regnes pr. gruppe og lægges sammen med de faste gruppevægte.
    En gruppe springes over, når intet punkt kan sammenlignes, eller når begge titler står på 0 på alle gruppens punkter –
    den tæller hverken som 0 % eller 100 %, og vægten fordeles på de øvrige grupper. Dækningen regnes som i lighed()."""
    kendt = sammen = 0.0
    taeller = naevner = 0.0
    for g, idx in _gruppe_idx():
        wg = vaegte.get(g, 0)
        if not wg or not idx:
            continue
        pr = wg / len(idx)
        s1 = s2 = 0.0
        for i in idx:
            x, y = a[i], b[i]
            if x is None:
                continue
            kendt += pr
            if y is None:
                continue
            sammen += pr
            m = sj[i] if sj else 1.0
            s1 += m * min(x, y)
            s2 += m * max(x, y)
        if s2:
            taeller += wg * (s1 / s2)
            naevner += wg
    if not kendt or not sammen or not naevner:
        return 0.0, (sammen / kendt if kendt else 0.0)
    return taeller / naevner, sammen / kendt


def _forklar(a, b, w):
    """De op til tre punkter, de to titler har mest til fælles, og det punkt, hvor de afviger mest."""
    P = _punkter()
    f, d = [], []
    for (k, navn, _), x, y, v in zip(P, a, b, w):
        if x is None or y is None or not v:
            continue
        if min(x, y) >= 0.3:
            f.append((v * min(x, y), navn, x, y))
        if abs(x - y) >= 0.6:
            d.append((v * abs(x - y), navn, x, y))
    f.sort(key=lambda z: -z[0])
    d.sort(key=lambda z: -z[0])
    return ([{"navn": n, "a": x, "b": y} for _, n, x, y in f[:3]], [{"navn": n, "a": x, "b": y} for _, n, x, y in d[:1]])


def _score(kilde, t, S, w):
    """(lighed, dækning) efter de valgte lag."""
    L = S["lag"]
    if L["b"]:
        return lighed_grupper(kilde["v"], t["v"], S["vaegte"], _C["sj"] if L["c"] else None)
    return lighed(kilde["v"], t["v"], w, S["metode"])


def ligner(kind, tmdb, metode=None, vaegte=None, begge=False, lavt=False, n=10, lag=None):
    """De n titler, der ligner mest. Returnerer None, hvis titlen ikke findes eller mangler fakta."""
    T = titler()
    kilde = T.get((kind, tmdb))
    if not kilde:
        return None
    S = _ren(metode, vaegte, lag)
    L = S["lag"]
    w = _vaegt_pr_punkt(S["vaegte"])
    if L["b"] and L["c"]:
        w = [x * m for x, m in zip(w, _C["sj"])]                    # kun til forklaringen: sjældne fælles træk nævnes først
    krav = {"kind": None if begge else kind, "udeluk": {(kind, tmdb)}}
    ud = []
    for t in T.values():
        if not krav_ok(t, krav):
            continue
        if kilde["maerket"] and not t["maerket"]:                 # en mærket titel sammenlignes kun med mærkede
            continue
        if not lavt and t["kendskab"] is not None and t["kendskab"] < LAVT:
            continue
        sim, daek = _score(kilde, t, S, w)
        ud.append([sim * daek, sim, daek, t, 0.0, []])
    ud.sort(key=lambda z: (-z[0], z[3]["title"].lower()))
    if L["d"] and L["tillaeg"]:                                    # nøgleord sorterer kun de bedste kandidater om – de henter ingen nye ind
        top = ud[:KAND]
        for z in top:
            z[4], z[5] = ord_tillaeg(kilde, z[3], L["tillaeg"])
            z[0] = min(1.0, z[0] + z[4])
        top.sort(key=lambda z: (-z[0], z[3]["title"].lower()))
        ud[:KAND] = top
    res = []
    for score, sim, daek, t, till, ordene in ud[:max(1, min(50, n))]:
        f, d = _forklar(kilde["v"], t["v"], w)
        res.append({"kind": t["kind"], "tmdb": t["tmdb"], "title": t["title"], "year": t["year"], "score": round(100 * score), "lighed": round(100 * sim),
                    "daekning": round(100 * daek), "kendskab": t["kendskab"], "faelles": f, "forskel": d, "tillaeg": round(100 * till), "ord": ordene[:4],
                    "har_ord": bool(t["ord"])})
    return {"metode": S["metode"], "vaegte": S["vaegte"], "lag": L, "kilde": {"maerket": kilde["maerket"], "kendskab": kilde["kendskab"], "ord": len(kilde["ord"])},
            "sammenlignet": len(ud), "titler": res}


# ---------------------------------------------------------------- sammenlign og testrapport

UDGAVER = [("A", "A · som i 3.19.0", {"b": False, "c": False, "d": False}),
           ("B", "B · lighed pr. gruppe", {"b": True, "c": False, "d": False}),
           ("BC", "B+C · sjældne træk vejer mere", {"b": True, "c": True, "d": False}),
           ("BCD", "B+C+D · med nøgleord", {"b": True, "c": True, "d": True})]


def sammenlign(kind, tmdb, vaegte=None, begge=False, lavt=False, tillaeg=None, n=10):
    """Samme titel, samme kandidater og samme vægte i de fire udgaver. A bruger altid overlap. Hver titel får sin flytning i forhold til udgaven før."""
    T = titler()
    if (kind, tmdb) not in T:
        return None
    ud, foer = [], None
    for key, navn, lag in UDGAVER:
        lag = dict(lag, tillaeg=indst()["lag"]["tillaeg"] if tillaeg is None else tillaeg)
        r = ligner(kind, tmdb, "overlap", vaegte, begge, lavt, n, lag)
        nu = {(t["kind"], t["tmdb"]): i for i, t in enumerate(r["titler"])}
        for i, t in enumerate(r["titler"]):
            t["flyt"] = None if foer is None else ("ny" if (t["kind"], t["tmdb"]) not in foer else foer[(t["kind"], t["tmdb"])] - i)
        ud.append({"key": key, "navn": navn, "titler": r["titler"]})
        foer = nu
    k = T[(kind, tmdb)]
    return {"udgaver": ud, "vaegte": _ren(None, vaegte)["vaegte"], "tillaeg": indst()["lag"]["tillaeg"] if tillaeg is None else tillaeg,
            "kilde": {"title": k["title"], "year": k["year"], "ord": sorted(k["ord"])[:30], "sjaelden": _sjaeldneste(k)}}


def _sjaeldneste(t, gruppe="genrer"):
    """Titlens sjældneste tydelige punkt (værdi mindst 0,6) i en gruppe: (indeks, navn) eller None. Bruges som et groft, objektivt mål i rapporten."""
    P, df = _punkter(), _C["df"]
    kand = [(df[i], i) for i, (_, _, g) in enumerate(P) if g == gruppe and (t["v"][i] or 0) >= 0.6]
    if not kand:
        return None
    i = min(kand)[1]
    return {"i": i, "navn": P[i][1], "titler": df[i]}


def testsaet(ekstra=()):
    """Et bredt, fast testsæt af kendte titler: de to mest kendte film for hver genre, kendte serier fra forskellige genrer og nordiske titler
    med og uden nøgleord. Kendte titler, så både Jesper og andre kan vurdere listerne. Rækkefølgen er den samme fra gang til gang."""
    T, P = titler(), _punkter()
    brugt, ud = set(), []

    def tag(t, hvorfor):
        k = (t["kind"], t["tmdb"])
        if k not in brugt and t["maerket"] and (t["kendskab"] is None or t["kendskab"] >= LAVT):
            brugt.add(k)
            ud.append((t, hvorfor))
            return True
        return False

    for kind, tmdb in ekstra:
        if (kind, tmdb) in T:
            tag(T[(kind, tmdb)], "valgt af Jesper")
    kendte = sorted(T.values(), key=lambda t: (-t["stemmer"], t["title"]))
    df = _C["df"]
    for i in sorted((i for i, (_, _, g) in enumerate(P) if g == "genrer"), key=lambda i: (df[i], i)):   # sjældne genrer vælger først, så en kendt krigsfilm ikke bliver brugt som "Drama"
        navn = P[i][1]
        n = 0
        for t in kendte:
            if t["kind"] == "movie" and t["v"][i] == 1 and tag(t, navn):
                n += 1
                if n == 2:
                    break
    genrer_set = set()
    for t in kendte:                                               # serier: én pr. sjældneste genre, de mest kendte først
        if t["kind"] != "tv":
            continue
        sj = _sjaeldneste(t)
        if sj and sj["navn"] not in genrer_set and tag(t, "serie · " + sj["navn"]):
            genrer_set.add(sj["navn"])
        if len(genrer_set) >= 10:
            break
    for kind in ("movie", "tv"):                                   # nordisk, med og uden nøgleord
        for med in (True, False):
            n = 0
            for t in kendte:
                if t["kind"] == kind and t["sprog"] in ("da", "sv", "no") and bool(t["ord"]) == med and tag(t, "nordisk " + ("med" if med else "uden") + " nøgleord"):
                    n += 1
                    if n == 2:
                        break
    return ud


def rapport(ekstra=(), vaegte=None, tillaeg=(5.0, 10.0), nu="", version=""):
    """Testrapporten som ren tekst: for hver titel i testsættet de ti forslag i hver udgave, og tre grove tal, der kan regnes uden at kende titlerne."""
    T = titler()
    S = _ren(None, vaegte)
    udg = [("A", {"b": False, "c": False, "d": False, "tillaeg": 0}), ("B", {"b": True, "c": False, "d": False, "tillaeg": 0}),
           ("B+C", {"b": True, "c": True, "d": False, "tillaeg": 0})] + [("B+C+D%g" % x, {"b": True, "c": True, "d": True, "tillaeg": x}) for x in tillaeg]
    bred = max(len(n) for n, _ in udg)
    L = ["BUDDY – TESTRAPPORT FOR MOTOREN", "Fangarr %s · motorversion %d · %s" % (version, MOTOR_VERSION, nu),
         "Titler i kataloget: %d · nøgleord, der kan tælle: %d" % (len(T), len(_C["ordv"])),
         "Vægte: " + " · ".join("%s %g" % (n, S["vaegte"][g]) for g, n in GRUPPER), "",
         "UDGAVERNE",
         "A        = som i 3.19.0: ét samlet overlap over alle 53 punkter.",
         "B        = overlap regnet pr. gruppe og lagt sammen med de faste gruppevægte.",
         "B+C      = B, og sjældne træk vejer mere i Genrer og Miljø og tid (faktor %g–%g)." % (SJ_MIN, SJ_MAX),
         "B+C+D5   = B+C, og et tillæg på højst 5 point for fælles nøgleord (kun blandt de %d bedste)." % KAND,
         "B+C+D10  = det samme med højst 10 point.", "",
         "TALLENE under hver titel er grove og kan regnes uden at kende filmene (af de 10 forslag):",
         "genre = deler titlens sjældneste tydelige genre · ord = deler mindst ét nøgleord, der tæller · uden = har slet ingen nøgleord.",
         "De siger ikke, om forslagene er gode – det kan kun et menneske, der kender titlerne.", ""]
    sum_tal = {n: [0, 0, 0, 0] for n, _ in udg}
    for nr, (t, hvorfor) in enumerate(testsaet(ekstra), 1):
        sj = _sjaeldneste(t)
        L.append("== %d. %s (%s) · %s · udvalgt som: %s" % (nr, t["title"], t["year"] or "?", "film" if t["kind"] == "movie" else "serie", hvorfor))
        L.append("   sjældneste genre: %s · nøgleord: %s" % (("%s (%d titler)" % (sj["navn"], sj["titler"])) if sj else "ingen tydelig",
                                                          ", ".join(sorted(t["ord"], key=lambda o: (-_C["ordv"].get(o, -1), o))[:8]) or "ingen"))
        tal = []
        for navn, lag in udg:
            r = ligner(t["kind"], t["tmdb"], "overlap", vaegte, False, False, 10, lag)
            L.append("   %s: %s" % (navn.ljust(bred), " · ".join("%s (%s) %d" % (x["title"], x["year"] or "?", x["score"]) for x in r["titler"])))
            res = [T[(x["kind"], x["tmdb"])] for x in r["titler"]]
            g = sum(1 for x in res if sj and (x["v"][sj["i"]] or 0) >= 0.6)
            o = sum(1 for x in res if faelles_ord(t, x))
            u = sum(1 for x in res if not x["ord"])
            tal.append("%s %d/%d/%d" % (navn, g, o, u))
            for i, v in enumerate((g if sj else 0, o, u, 1 if sj else 0)):
                sum_tal[navn][i] += v
        L.append("   genre/ord/uden: " + " · ".join(tal))
        L.append("")
    n = len(testsaet(ekstra))
    L.append("SAMLET over %d titler (gennemsnit af 10 forslag)" % n)
    for navn, _ in udg:
        g, o, u, ng = sum_tal[navn]
        L.append("   %s: deler sjældneste genre %.1f · deler nøgleord %.1f · uden nøgleord %.1f" % (navn.ljust(bred), g / ng if ng else 0, o / n if n else 0, u / n if n else 0))
    return "\n".join(L) + "\n"
