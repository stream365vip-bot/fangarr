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
import re

from . import katalog, ordsort

D = {}
MOTOR_VERSION = 3
METODER = [
    {"key": "overlap", "navn": "Overlap", "tekst": "Hvor meget de to titler har til fælles af det, de tilsammen har. Fælles nuller giver ingen bonus."},
    {"key": "afstand_uden_nul", "navn": "Afstand uden fælles nuller", "tekst": "Hvor tæt de ligger på hvert punkt – men kun punkter, hvor mindst én af dem har en værdi."},
    {"key": "faelles", "navn": "Fælles træk", "tekst": "Hvor meget de to titler har de samme stærke træk (cosinus)."},
    {"key": "afstand", "navn": "Afstand på alle punkter", "tekst": "Hvor tæt de ligger på alle punkter, også dem hvor begge står på 0. Med som reference."},
]
GRUPPER = [("stemning", "Stemning og tone"), ("tempo", "Tempo og oplevelse"), ("genrer", "Genrer"), ("miljo", "Miljø og tid"), ("form", "Form og sprog")]
STD = {"metode": "overlap", "vaegte": {"stemning": 30, "tempo": 30, "genrer": 20, "miljo": 15, "form": 5}}
LAG_STD = {"b": True, "c": True, "d": True, "e": True, "tillaeg": 5.0}   # version 2 er slået til, til Jesper vælger andet
SJ_GRUPPER = ("genrer", "miljo")             # lag C gælder kun her (ikke stemning og tempo, hvor de almindelige punkter er kernen)
SJ_MIN, SJ_MAX = 0.75, 2.0                   # gulv og loft for sjældenhedsvægten
ORD_MAX_ANDEL = 0.05                         # et nøgleord på mere end 5 % af titlerne er for almindeligt til at tælle
ORD_LAV, ORD_HOEJ = 0.2, 0.4                 # hvert fælles ord giver 0,2–0,4 af det fulde tillæg (mindst tre ord til fuldt tillæg)
KAND = 100                                   # lag D sorterer kun de 100 bedste kandidater om (50 til og med 3.21.0)
TILLAEG_MAX = 20.0
SERIER_MAX, SERIER_PR_GENRE = 25, 3              # testsættet
LAVT = 0.4                                   # under dette kendskab vises titlen ikke som forslag
_IKKE = ("film", "serie")                    # krav, ikke lighedspunkter
_FLYT = {"familievenlig": "stemning"}        # ligger under Grænser i kataloget, men er smag


_PK = {}     # 3.40.3: punkterne og gruppernes pladser huskes – de blev bygget forfra for hvert par af titler (69.000 gange pr. smag, målt 9. dec.)


def _punkter():
    """[(key, navn, gruppe)] for de punkter, der tæller i ligheden. Listen huskes, så længe kataloget er det samme – den må ikke ændres af den, der får den."""
    noegle = (id(katalog.PUNKTER), len(katalog.PUNKTER))
    hit = _PK.get("p")
    if hit and hit[0] == noegle:
        return hit[1]
    ud = []
    for p in katalog.PUNKTER:
        g = _FLYT.get(p["key"], p["gruppe"])
        if p["key"] not in _IKKE and g in dict(GRUPPER):
            ud.append((p["key"], p["navn"], g))
    _PK["p"] = (noegle, ud)
    _PK.pop("g", None)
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
        for k in ("b", "c", "d", "e"):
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

_C = {"stempel": None, "T": {}, "sj": [], "ordv": {}, "df": [], "ordk": {}}


def _rows(sql, args=()):
    con = D["db"]()
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()


STANDUP_ORD = {"stand-up comedy", "stand up comedy", "stand-up comedian", "stand-up special", "comedy special", "one-man show", "one man show", "stand-up", "standup comedy"}
STANDUP_TEKST = re.compile(r"(?i)stand[\s-]?up|soloshow|one[\s-]man[\s-]show|comedy[\s-]?special|comedyshow|komikershow")
STANDUP_GENRER = {35, 99, 10402, 10770, 10767}   # 3.54.4: komedie, dokumentar, musik, tv-film, talkshow – et show har ikke drama eller romantik (The Big Sick er en film OM en komiker)
_SU = {"at": 0, "d": frozenset(), "st": None}


def standup():
    """3.53.2: stand-up-shows (TMDB's nøgleord eller "stand-up"/"soloshow" i beskrivelsen). Jesper: anbefales kun, når kunden beder om det.
    Gælder alle titler – også dem, der kan ønskes. Huskes i 10 min."""
    import time
    if time.time() - _SU["at"] > 600 or _SU["st"] is not _C["stempel"]:      # også når kataloget er læst ind igen
        d = set()
        for r in _rows("SELECT kind, tmdb, facts, beskrivelse FROM b_title WHERE facts IS NOT NULL"):
            try:
                f = json.loads(r["facts"]) or {}
            except (ValueError, TypeError):
                continue
            ord_ = {str(o).strip().lower() for o in f.get("noegleord") or []}
            tekst = " ".join(str(x or "") for x in (r["beskrivelse"], f.get("tekst_da"), f.get("tekst_en")))
            gen = set(f.get("genrer") or [])
            if (ord_ & STANDUP_ORD or STANDUP_TEKST.search(tekst)) and gen <= STANDUP_GENRER:
                d.add((r["kind"], r["tmdb"]))
        _SU.update(at=time.time(), d=frozenset(d), st=_C["stempel"])
    return _SU["d"]


def titler():
    """{(kind, tmdb): titel} med værdier klar til sammenligning. Læses ind igen, når noget i kataloget er ændret."""
    st = _rows("SELECT COUNT(*) n, COALESCE(MAX(marked_at),'') m, COALESCE(MAX(facts_at),'') f, COALESCE(SUM(i_plex),0) p FROM b_title")[0]
    so = _rows("SELECT COUNT(*) n, COALESCE(MAX(at),'') a, COALESCE(SUM(kilde='jesper'),0) j FROM b_ord")[0]
    stempel = (st["n"], st["m"], st["f"], st["p"], katalog.KATALOG_VERSION, so["n"], so["a"], so["j"])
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
                                     "maerket": bool(r["ai_marks"]), "kendskab": r["kendskab"], "spilletid": f.get("spilletid") if (f.get("spilletid") or 0) >= 3 else None,      # 3.55.1: "1 min." (Friends: The Reunion) er en fejl i TMDB
                                     "afsluttet": (f.get("serie_status") or "") in ("Ended", "Canceled"), "graenser": {k: am.get(k) for k in SPAER},
                                     "ord": frozenset(str(o).strip().lower() for o in (f.get("noegleord") or []) if str(o).strip()),
                                     "stemmer": f.get("stemmer") or 0, "bedoemmelse": f.get("bedoemmelse"), "sprog": f.get("sprog") or "",
                                     "samling": (f.get("samling") or {}).get("id") if isinstance(f.get("samling"), dict) else None,
                                     "samling_kendt": "samling" in f or r["kind"] != "movie", "nt": _norm(r["title"] or ""),
                                     # 3.55.0: dansk og original titel fra TMDB ("Ringenes Herre" = The Lord of the Rings), aldersmærker og TMDB's genrer
                                     "nt_alt": frozenset(_norm(x) for x in (f.get("titel"), f.get("original")) if x and _norm(x) != _norm(r["title"] or "")),
                                     "alder": f.get("alder") or {}, "genre_ids": tuple(f.get("genrer") or ())}
    sj, df = _sjaelden(P, T)
    ordv = _ordvaegte(T)
    K = ordsort.kategorier()
    _C.update(stempel=stempel, T=T, sj=sj, df=df, ordv=ordv, sorteret=len(K), ordk={o: K[o] for o in ordv if K.get(o) in ordsort.POINT})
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
    """{nøgleord: sjældenhed 0–1} for de ord, der står på mindst to titler og højst ORD_MAX_ANDEL af biblioteket. Fra 3.21.0 afgør
    sjældenheden ikke længere, hvor meget et ord tæller – kun kategorien gør (se ordsort) – men grænserne gælder stadig."""
    n, tael = len(T), {}
    for t in T.values():
        for o in t["ord"]:
            tael[o] = tael.get(o, 0) + 1
    if n < 2:
        return {}
    loft = max(2, int(n * ORD_MAX_ANDEL))
    return {o: min(1.0, math.log(n / d) / math.log(n / 2)) if n > 2 else 1.0 for o, d in tael.items() if 2 <= d <= loft}


def faelles_ord(a, b):
    """[(ord, kategori, point)] for de nøgleord, to titler deler, og som tæller: kun ord i en kategori, der siger, hvad historien
    handler om, hvor og hvornår. Usorterede ord tæller ikke. Stærkeste kategori først."""
    K = _C["ordk"]
    return sorted(((o, K[o], ordsort.POINT[K[o]][0]) for o in a["ord"] & b["ord"] if o in K), key=lambda z: (-z[2], z[1], z[0]))


def ord_tillaeg(a, b, tillaeg):
    """Lag D (3.21.0): (tillæg 0–1, [{ord, kategori, point}]). Hvert fælles ord giver faste point efter sin kategori. Hver kategori har et loft,
    så "world war ii" og "1940s" ikke tæller dobbelt, og summen kan højst blive tillaeg (point på 0–100). point = det, ordet reelt gav."""
    brugt, ud, sum_ = {}, [], 0.0
    F = faelles_ord(a, b)
    andet = any(kat not in ordsort.KRAEVER_ANDET for _, kat, _ in F)       # 3.21.1: et årti tæller kun sammen med et andet fælles ord
    for o, kat, p in F:
        loft = ordsort.POINT[kat][1]
        giv = max(0.0, min(p, loft - brugt.get(kat, 0.0), tillaeg - sum_)) if andet or kat not in ordsort.KRAEVER_ANDET else 0.0
        brugt[kat] = brugt.get(kat, 0.0) + giv
        sum_ += giv
        ud.append({"ord": o, "kategori": kat, "navn": ordsort.NAVN[kat], "point": round(giv, 1)})
    return sum_ / 100.0, ud


# ---------------------------------------------------------------- lag E: højst én fra samme serie

_ROM = r"(?:\d{1,2}|ii|iii|iv|v|vi|vii|viii|ix|x)"
_HALE = re.compile(r"^(?: %s| (?:part|del|chapter|kapitel|vol|volume|season|sæson) (?:%s|one|two|three|four)| ?[:–—] .+| - .+)$" % (_ROM, _ROM))


def _norm(titel):
    return re.sub(r"\s+", " ", titel.lower().replace("’", "'")).strip()


def samme_serie(a, b):
    """Hører to titler til samme film- eller serieunivers? Film med samme samling hos TMDB gør. Ellers en forsigtig titelregel:
    ens titler (nyindspilning), den lange titel = den korte + et tal, "Part 2", ": undertitel" eller " - undertitel", eller den lange
    titel slutter på den korte, når den korte er på mindst to ord ("Fear the Walking Dead" / "The Walking Dead").
    "House" og "House of the Dragon" er IKKE samme serie, og "Full House" heller ikke."""
    if a["samling"] and a["samling"] == b["samling"]:
        return True
    x, y = sorted((a["nt"], b["nt"]), key=len)
    if not x:
        return False
    if x == y:
        return True
    if y.startswith(x) and _HALE.match(y[len(x):]):
        return True
    if " " in x and len(x) >= 8 and y.endswith(" " + x):
        return True
    fx, fy = x.split(": ", 1)[0], y.split(": ", 1)[0]                          # 3.21.1: samme navn før kolon ("The Walking Dead: Dead City" / "…: The Ones Who Live")
    return ": " in x and ": " in y and fx == fy and len(fx) >= 3


GRUPPE_FELT = 150                              # lag E ser på så mange af de bedste kandidater, når serierne samles


def uden_gengangere(ud, n, titel=lambda z: z, kilde=None):
    """De første n i ud, hvor ingen hører til samme serie som en, der allerede er med. Returnerer (beholdt, {indeks i beholdt: [titler sprunget over]}).
    3.21.1: de bedste GRUPPE_FELT kandidater samles først i serier (også gennem et mellemled: "Fear the Walking Dead" og "The Walking Dead: Dead City"
    hører sammen, fordi begge hører til "The Walking Dead"), og kilden tæller med – af kildens egen serie kommer også kun den bedste med."""
    felt = [titel(z) for z in ud[:GRUPPE_FELT]]
    alle = felt + ([kilde] if kilde is not None else [])
    far = list(range(len(alle)))

    def rod(i):
        while far[i] != i:
            far[i] = far[far[i]]
            i = far[i]
        return i

    for i in range(len(alle)):
        for j in range(i):
            if rod(i) != rod(j) and samme_serie(alle[i], alle[j]):
                far[rod(i)] = rod(j)
    behold, sprunget, taget = [], {}, {}
    for nr, z in enumerate(ud):
        if nr >= len(felt):
            break
        g = rod(nr)
        if g in taget:
            sprunget.setdefault(taget[g], []).append(felt[nr]["title"])
            continue
        if len(behold) >= n:
            break
        taget[g] = len(behold)
        behold.append(z)
    return behold, sprunget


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
    hit = _PK.get("g")
    if hit and hit[0] is P:
        return hit[1]
    ud = [(g, [i for i, (_, _, pg) in enumerate(P) if pg == g]) for g, _ in GRUPPER]
    _PK["g"] = (P, ud)
    return ud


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


def ligner(kind, tmdb, metode=None, vaegte=None, begge=False, lavt=False, n=10, lag=None, loft=50):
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
            z[0] = z[0] + z[4]                                     # ikke klippet ved 100 her: to titler på 100 skal stadig kunne skilles af nøgleordene
        top.sort(key=lambda z: (-z[0], z[3]["title"].lower()))
        ud[:KAND] = top
    res = []
    n = max(1, min(loft, n))
    vis, sprunget = uden_gengangere(ud, n, lambda z: z[3], kilde) if L["e"] else (ud[:n], {})
    for i, (score, sim, daek, t, till, ordene) in enumerate(vis):
        f, d = _forklar(kilde["v"], t["v"], w)
        res.append({"kind": t["kind"], "tmdb": t["tmdb"], "title": t["title"], "year": t["year"], "score": round(100 * min(1.0, score)), "lighed": round(100 * sim),
                    "daekning": round(100 * daek), "kendskab": t["kendskab"], "faelles": f, "forskel": d, "tillaeg": round(100 * till, 1), "ord": ordene[:6],
                    "har_ord": bool(t["ord"]), "samme_serie": sprunget.get(i, [])})
    return {"metode": S["metode"], "vaegte": S["vaegte"], "lag": L, "kilde": {"maerket": kilde["maerket"], "kendskab": kilde["kendskab"], "ord": len(kilde["ord"]),
                                                                "ord_taeller": sum(1 for o in kilde["ord"] if o in _C["ordk"])},
            "ord_sorteret": bool(_C.get("sorteret")), "sprunget": sum(len(v) for v in sprunget.values()),
            "sammenlignet": len(ud), "titler": res}


# ---------------------------------------------------------------- sammenlign og testrapport

UDGAVER = [("A", "A · som i 3.19.0", {"b": False, "c": False, "d": False, "e": False}),
           ("B", "B · lighed pr. gruppe", {"b": True, "c": False, "d": False, "e": False}),
           ("BC", "B+C · sjældne træk vejer mere", {"b": True, "c": True, "d": False, "e": False}),
           ("BCD", "B+C+D · med sorterede nøgleord", {"b": True, "c": True, "d": True, "e": False}),
           ("BCDE", "B+C+D+E · højst én fra samme serie", {"b": True, "c": True, "d": True, "e": True})]


def sammenlign(kind, tmdb, vaegte=None, begge=False, lavt=False, tillaeg=None, n=10):
    """Samme titel, samme kandidater og samme vægte i de fem udgaver. A bruger altid overlap. Hver titel får sin flytning i forhold til udgaven før."""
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
    pr_genre, serier = {}, 0
    for t in kendte:                                               # serier: højst tre pr. sjældneste genre, de mest kendte først (3.21.0: ca. 25 i stedet for 10)
        if t["kind"] != "tv":
            continue
        sj = _sjaeldneste(t)
        if sj and pr_genre.get(sj["navn"], 0) < SERIER_PR_GENRE and tag(t, "serie · " + sj["navn"]):
            pr_genre[sj["navn"]] = pr_genre.get(sj["navn"], 0) + 1
            serier += 1
        if serier >= SERIER_MAX:
            break
    for key in ("komedie", "dokumentar", "familie"):               # serietyper, den første testrapport manglede: komedie, dokumentar og børn/animation
        i = next((j for j, (k, _, _) in enumerate(P) if k == key), None)
        n = 0
        for t in kendte:
            if i is not None and t["kind"] == "tv" and t["v"][i] == 1 and tag(t, "serie · " + P[i][1]):
                n += 1
                if n == 2:
                    break
    for kind in ("movie", "tv"):                                   # nordisk, med og uden nøgleord
        for med in (True, False):
            n = 0
            for t in kendte:
                if t["kind"] == kind and t["sprog"] in ("da", "sv", "no") and bool(t["ord"]) == med and tag(t, "nordisk " + ("med" if med else "uden") + " nøgleord"):
                    n += 1
                    if n == (3 if kind == "tv" else 2):
                        break
    return ud


PAR = [("tv", "Vikings", "movie", "The Northman"), ("movie", "The Northman", "movie", "The 13th Warrior"), ("movie", "The Northman", "tv", "Vikings"),
       ("tv", "Prison Break", "movie", "The Shawshank Redemption"), ("movie", "Inglourious Basterds", "movie", "Saving Private Ryan")]


def plads(a, b, vaegte=None, tillaeg=5.0):
    """Hvor ligger titel b på listen for titel a (film og serier blandet)? {bc: (nr, score), bcd: (nr, score), ud_af, ord} – eller None."""
    ud = {}
    for navn, d in (("bc", False), ("bcd", True)):
        r = ligner(a[0], a[1], "overlap", vaegte, True, False, 10 ** 6, {"b": True, "c": True, "d": d, "e": False, "tillaeg": tillaeg}, loft=10 ** 6)
        if not r:
            return None
        hit = next(((i + 1, t) for i, t in enumerate(r["titler"]) if (t["kind"], t["tmdb"]) == tuple(b)), None)
        if not hit:
            return None
        ud[navn] = (hit[0], hit[1]["score"])
        ud["ud_af"], ud["ord"], ud["tiende"] = len(r["titler"]), hit[1]["ord"], r["titler"][min(9, len(r["titler"]) - 1)]["score"]
    T = titler()
    ud["mulig"] = round(100 * ord_tillaeg(T[tuple(a)], T[tuple(b)], tillaeg)[0], 1)
    return ud


def _par_linjer(vaegte, till):
    T, L = titler(), []
    navn = {}
    for t in sorted(T.values(), key=lambda t: -t["stemmer"]):
        navn.setdefault((t["kind"], t["title"].lower()), (t["kind"], t["tmdb"]))
    for ka, ta, kb, tb in PAR:
        a, b = navn.get((ka, ta.lower())), navn.get((kb, tb.lower()))
        p = plads(a, b, vaegte, till) if a and b else None
        if not p:
            continue
        L.append("   %s → %s: B+C nr. %d af %d (lighed %d; nr. 10 har %d) · B+C+D nr. %d (%d) · nøgleord ville give +%g%s"
                 % (ta, tb, p["bc"][0], p["ud_af"], p["bc"][1], p["tiende"], p["bcd"][0], p["bcd"][1], p["mulig"], "" if p["bc"][0] <= KAND else " – men ligger uden for de %d, nøgleordene må sortere om" % KAND))
    return L


def rapport(ekstra=(), vaegte=None, tillaeg=None, nu="", version=""):
    """Testrapporten som ren tekst: for hver titel i testsættet de ti forslag i hver udgave, og grove tal, der kan regnes uden at kende titlerne."""
    T = titler()
    S = _ren(None, vaegte)
    till = S["lag"]["tillaeg"] if tillaeg is None else float(tillaeg)
    udg = [("A", {"b": False, "c": False, "d": False, "e": False, "tillaeg": 0}), ("B", {"b": True, "c": False, "d": False, "e": False, "tillaeg": 0}),
           ("B+C", {"b": True, "c": True, "d": False, "e": False, "tillaeg": 0}), ("B+C+D", {"b": True, "c": True, "d": True, "e": False, "tillaeg": till}),
           ("B+C+D+E", {"b": True, "c": True, "d": True, "e": True, "tillaeg": till})]
    bred = max(len(n) for n, _ in udg)
    ov = ordsort.oversigt()
    L = ["BUDDY – TESTRAPPORT FOR MOTOREN", "Fangarr %s · motorversion %d · %s" % (version, MOTOR_VERSION, nu),
         "Titler i kataloget: %d · nøgleord i alt: %d · sorteret: %d · nøgleord, der kan give tillæg: %d" % (len(T), ov["i_alt"], ov["i_alt"] - ov["mangler"], len(_C["ordk"])),
         "Film, hvor filmserien (TMDB's samling) er hentet: %d af %d" % (sum(1 for t in T.values() if t["kind"] == "movie" and t["samling_kendt"]), sum(1 for t in T.values() if t["kind"] == "movie")),
         "Vægte: " + " · ".join("%s %g" % (n, S["vaegte"][g]) for g, n in GRUPPER), "",
         "UDGAVERNE",
         "A        = som i 3.19.0: ét samlet overlap over alle 53 punkter.",
         "B        = overlap regnet pr. gruppe og lagt sammen med de faste gruppevægte.",
         "B+C      = B, og sjældne træk vejer mere i Genrer og Miljø og tid (faktor %g–%g)." % (SJ_MIN, SJ_MAX),
         "B+C+D    = B+C, og et tillæg på højst %g point for fælles nøgleord (kun blandt de %d bedste). NYT i 3.21.0: kun ord i de fire" % (till, KAND),
         "           kategorier herunder tæller, med faste point pr. ord og et loft pr. kategori:",
         "           " + " · ".join("%s %g (loft %g)" % (ordsort.NAVN[k], p, l) for k, (p, l) in ordsort.POINT.items()),
         "B+C+D+E  = det samme, men højst én titel fra samme film- eller serieunivers blandt de ti.", "",
         "TALLENE under hver titel er grove og kan regnes uden at kende filmene (af de 10 forslag):",
         "genre = deler titlens sjældneste tydelige genre · ord = fik tillæg for mindst ét nøgleord · uden = har slet ingen nøgleord ·",
         "serie = hører til samme serie som et forslag højere oppe (gengangere).",
         "De siger ikke, om forslagene er gode – det kan kun et menneske, der kender titlerne.",
         "Under B+C+D står de ord, der gav tillæg, med et bogstav for kategorien: P periode/begivenhed · Å årti/århundrede · M miljø · E emne · S situation.",
         "Et årti eller århundrede (Å) giver 1 point og KUN, når titlerne også deler et andet ord, der tæller. Står der +0, talte ordet ikke.", ""]
    if not _C.get("sorteret"):
        L += ["OBS: Nøgleordene er ikke sorteret endnu, så lag D giver 0 point overalt. Sortér dem under Buddy › Nøgleord.", ""]
    sum_tal = {n: [0, 0, 0, 0, 0] for n, _ in udg}
    saet = testsaet(ekstra)
    for nr, (t, hvorfor) in enumerate(saet, 1):
        sj = _sjaeldneste(t)
        L.append("== %d. %s (%s) · %s · udvalgt som: %s" % (nr, t["title"], t["year"] or "?", "film" if t["kind"] == "movie" else "serie", hvorfor))
        tael = sorted(o for o in t["ord"] if o in _C["ordk"])
        L.append("   sjældneste genre: %s · nøgleord, der kan tælle: %s" % (("%s (%d titler)" % (sj["navn"], sj["titler"])) if sj else "ingen tydelig",
                                                                         ", ".join("%s [%s]" % (o, ordsort.BOGSTAV[_C["ordk"][o]]) for o in tael[:10]) or "ingen"))
        tal = []
        for navn, lag in udg:
            r = ligner(t["kind"], t["tmdb"], "overlap", vaegte, False, False, 10, lag)
            L.append("   %s: %s" % (navn.ljust(bred), " · ".join("%s (%s) %d" % (x["title"], x["year"] or "?", x["score"]) for x in r["titler"])))
            if navn == "B+C+D":
                gav = [(x["title"], [o for o in x["ord"] if o["point"] > 0]) for x in r["titler"]]
                gav = ["%s: %s" % (ti, ", ".join("%s [%s] +%g" % (o["ord"], ordsort.BOGSTAV[o["kategori"]], o["point"]) for o in oo)) for ti, oo in gav if oo]
                if gav:
                    L.append("   %s  tillæg: %s" % (" " * bred, " · ".join(gav)))
            res = [T[(x["kind"], x["tmdb"])] for x in r["titler"]]
            g = sum(1 for x in res if sj and (x["v"][sj["i"]] or 0) >= 0.6)
            o = sum(1 for x in r["titler"] if x["tillaeg"] > 0) if lag["d"] else sum(1 for x in res if faelles_ord(t, x))
            u = sum(1 for x in res if not x["ord"])
            e = sum(1 for i, x in enumerate(res) if any(samme_serie(y, x) for y in res[:i]))
            tal.append("%s %d/%d/%d/%d" % (navn, g, o, u, e))
            for i, v in enumerate((g if sj else 0, o, u, 1 if sj else 0, e)):
                sum_tal[navn][i] += v
        L.append("   genre/ord/uden/serie: " + " · ".join(tal))
        L.append("")
    par = _par_linjer(vaegte, till)
    if par:
        L += ["FASTE PAR – hvor langt nede ligger en titel, der handler om det samme? (film og serier blandet, lagene B+C og B+C+D)"] + par + [""]
    n = len(saet)
    L.append("SAMLET over %d titler (gennemsnit af 10 forslag)" % n)
    for navn, _ in udg:
        g, o, u, ng, e = sum_tal[navn]
        L.append("   %s: deler sjældneste genre %.1f · nøgleord, der tæller %.1f · uden nøgleord %.1f · gengangere fra samme serie %.1f"
                 % (navn.ljust(bred), g / ng if ng else 0, o / n if n else 0, u / n if n else 0, e / n if n else 0))
    return "\n".join(L) + "\n"
