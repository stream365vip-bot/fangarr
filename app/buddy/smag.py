"""Buddy – trin C1d (Fangarr 3.31.0–3.32.0): smagen regnes ud. Kun i Fangarr – guiden viser intet af det endnu.

Regler (Jesper, 5. dec. 2026 – claude/buddy-trin-c-byggeplan.md, efter Gemini og ChatGPT):
- Den låste motor bruges uændret til at sammenligne to titler. Det nye er, hvordan MANGE titler, profilen kan lide, lægges sammen til forslag.
  Det er uafprøvet, så tre måder regnes side om side, og Jesper vælger – på sin egen profil OG på faste testprofiler, så valget ikke
  hviler på én persons smag:
    snit    · "Alt i alt":      den gennemsnitlige lighed med alt, profilen kan lide. Risiko: lunkent, når smagen peger flere veje.
    naer    · "Den nærmeste":   ligheden med den ene titel, kandidaten ligner mest. Risiko: ét enkelt svar kan dominere.
    bedste  · "De bedste match": den nærmeste, plus lidt ekstra, når kandidaten også ligner andre titler, profilen kan lide.
    blandet · "Lidt af det hele" (3.32.0): hver titel, profilen kan lide, leverer fra sin EGEN rangliste – højst 4 pr. Elsker og 2 pr. Kan lide –
              og pladserne fordeles på skift, Elsker først. Bygget, fordi de tre første på Jespers rigtige profil gav næsten kun dokumentar
              (24 af 30 fra én titel), mens House of the Dragon og Klovn stort set ikke gav noget. Der fyldes ikke op: hellere 24 gode end 30.
- Elsker tæller mest, Kan lide lidt mindre, bekræftet set uden bedømmelse svagt. "Har ikke set den" tæller ikke – og kan godt foreslås.
- "Ikke for mig" trækker point fra titler, der ligner den meget – men udelukker dem ikke. Kun et fravalg fjerner titler helt.
- "Hvad foretrækker du?" (film/serier) er en lille skubben – aldrig et filter.
- Titler, profilen selv har set eller sagt nej til, foreslås ikke. Højst én fra samme serie (motorens lag E).
"""
from . import mere, motor, profil, selvset

D = {}
VAEGT = {"elsker": 1.0, "kan_lide": 0.92, "mig": 0.8, "sammen": 0.8}     # hvor meget en lighed med titlen tæller
SNIT_VAEGT = {"elsker": 2.0, "kan_lide": 1.0, "mig": 0.4, "sammen": 0.4}  # i gennemsnittet
BONUS, BONUS_FRA, BONUS_MAX = 3.0, 60.0, 6.0     # "bedste": +3 point for hver ekstra positiv titel, kandidaten ligner på mindst 60 – højst +6
STRAF_FRA, STRAF_PR, STRAF_MAX = 65.0, 0.5, 10.0  # "Ikke for mig": fra lighed 65 trækkes et halvt point pr. point – højst 10
FORM_BONUS = 2.0                 # mest film / mest serier: så mange point til den slags
LOFT = {"elsker": 4, "kan_lide": 2, "mig": 1, "sammen": 1}   # "blandet": så mange forslag må én titel højst levere
BUND, BUND_UNDER = 50.0, 15.0    # "blandet": forslaget skal ligne titlen mindst 50 – og højst ligge 15 point under titlens eget bedste match
RAEKKEFOELGE = {"elsker": 0, "kan_lide": 1, "mig": 2, "sammen": 2}
TOP = 30
MIN_POSITIVE = 3                 # så mange positive svar skal der til, før der regnes
METODER = [("snit", "Alt i alt", "Gennemsnitlig lighed med alt, profilen kan lide."),
           ("naer", "Den nærmeste", "Ligheden med den ene titel, forslaget ligner mest."),
           ("bedste", "De bedste match", "Den nærmeste, plus lidt ekstra, når forslaget også ligner andre titler, profilen kan lide."),
           ("blandet", "Lidt af det hele", "Hver titel, profilen kan lide, giver sine egne bedste match – på skift, Elsker først, og højst nogle få pr. titel.")]


def indst():
    import json
    try:
        s = json.loads(D["kv_get"]("buddy_smag") or "{}")
    except (TypeError, ValueError):
        s = {}
    return {"metode": s.get("metode") if s.get("metode") in {m[0] for m in METODER} else ""}


def gem(metode):
    import json
    if metode not in {m[0] for m in METODER}:
        return indst()
    D["kv_set"]("buddy_smag", json.dumps({"metode": metode}))
    return indst()


def _par(a, t, S, w):
    """Ligheden mellem to titler på 0–100, som motoren regner den (lag B–D): lighed × dækning + nøgleordstillæg for gode match."""
    sim, daek = motor._score(a, t, S, w)
    p = sim * daek
    if S["lag"]["d"] and S["lag"]["tillaeg"] and p >= 0.5:
        p += motor.ord_tillaeg(a, t, S["lag"]["tillaeg"])[0]
    return 100.0 * min(1.0, p)


def regn(svar, fravalg=(), form="begge", top=TOP, med_alle=False, spring=()):
    """svar = {(kind, tmdb): "elsker" | "kan_lide" | "ikke_for_mig" | "mig" | "sammen" | "ikke_set" | "ved_ikke"}.
    Returnerer {"ankre": …, "metoder": {key: [forslag]}, "grund": ""} – eller en grund til, at der ikke kan regnes."""
    T = motor.titler()
    pos = [(T[k], v) for k, v in svar.items() if v in VAEGT and k in T]
    neg = [T[k] for k, v in svar.items() if v == "ikke_for_mig" and k in T]
    ankre = {"elsker": [T[k]["title"] for k, v in svar.items() if v == "elsker" and k in T], "kan_lide": [T[k]["title"] for k, v in svar.items() if v == "kan_lide" and k in T],
             "set": [T[k]["title"] for k, v in svar.items() if v in ("mig", "sammen") and k in T], "ikke_for_mig": [t["title"] for t in neg],
             "uden_maerker": sum(1 for k, v in svar.items() if (v in VAEGT or v == "ikke_for_mig") and k not in T)}
    if sum(1 for _, v in pos if v in ("elsker", "kan_lide")) < MIN_POSITIVE:
        return {"ankre": ankre, "metoder": {}, "grund": "Profilen har under %d titler, den elsker eller kan lide (og som motoren kender)." % MIN_POSITIVE}
    S = motor._ren(None, None, None)
    w = motor._vaegt_pr_punkt(S["vaegte"])
    ude = {k for k, v in svar.items() if v in VAEGT or v in ("ikke_for_mig", "set")}  # set (også "Har set den", 3.39.0) eller sagt nej til: foreslås ikke
    ude |= set(spring or ())                                                         # 3.38.0: set-registeret (de tre bud) – det, profilen eller kontoen har set
    FK = selvset.fravalg_kort()
    fravalg = set(fravalg or ())
    rk = []
    for k, t in T.items():
        if k in ude or not t["maerket"] or (t["kendskab"] is not None and t["kendskab"] < motor.LAVT) or (fravalg and FK.get(k, set()) & fravalg):
            continue
        raa = [_par(a, t, S, w) for a, _ in pos]
        sims = sorted(((raa[i], a["title"], v) for i, (a, v) in enumerate(pos)), reverse=True)
        vaegtet = sorted(((s * VAEGT[v], s, n) for s, n, v in sims), reverse=True)
        naer = vaegtet[0][0]
        snit = sum(s * SNIT_VAEGT[v] for s, _, v in sims) / sum(SNIT_VAEGT[v] for _, _, v in sims)
        flere = sum(1 for _, s, _ in vaegtet[1:] if s >= BONUS_FRA)
        bedste = naer + min(BONUS_MAX, BONUS * flere)
        straf, nej = 0.0, ""
        for d in neg:
            s = _par(d, t, S, w)
            if s >= STRAF_FRA and (s - STRAF_FRA) * STRAF_PR > straf:
                straf, nej = min(STRAF_MAX, (s - STRAF_FRA) * STRAF_PR), d["title"]
        skub = FORM_BONUS if (form == "film" and t["kind"] == "movie") or (form == "serier" and t["kind"] == "tv") else 0.0
        rk.append({"t": t, "snit": snit - straf + skub, "naer": naer - straf + skub, "bedste": bedste - straf + skub, "straf": round(straf, 1), "nej": nej, "skub": skub,
                   "fra": [{"titel": n, "lighed": round(s)} for _, s, n in vaegtet[:3]], "flere": flere, "raa": raa, "ret": skub - straf})
    ud = {}
    blandet, ankre["tal"] = _blandet(pos, rk, top)
    for key, _, _ in METODER:
        if key == "blandet":
            ud[key] = [{"kind": z["t"]["kind"], "tmdb": z["t"]["tmdb"], "title": z["t"]["title"], "year": z["t"]["year"], "score": round(max(0.0, min(100.0, p))), "via": via,
                        "fra": [{"titel": via, "lighed": round(z["raa"][i])}] + [f for f in z["fra"] if f["titel"] != via][:2],
                        "straf": z["straf"], "nej": z["nej"], "skub": z["skub"], "flere": z["flere"]} for z, i, via, p in blandet]
            continue
        rk.sort(key=lambda z: (-round(z[key], 1), -z["t"]["stemmer"], z["t"]["title"].lower()))      # står to lige, kommer den mest kendte først
        vis, _ = motor.uden_gengangere(rk, top, lambda z: z["t"])
        ud[key] = [{"kind": z["t"]["kind"], "tmdb": z["t"]["tmdb"], "title": z["t"]["title"], "year": z["t"]["year"], "score": round(max(0.0, min(100.0, z[key]))),
                    "fra": z["fra"], "straf": z["straf"], "nej": z["nej"], "skub": z["skub"], "flere": z["flere"]} for z in vis]
    alle = {m: {(x["kind"], x["tmdb"]) for x in ud[m]} for m in ud}
    for m in ud:
        andre = set().union(*(alle[o] for o in alle if o != m))
        for x in ud[m]:
            x["kun_her"] = (x["kind"], x["tmdb"]) not in andre
    r = {"ankre": ankre, "metoder": ud, "grund": ""}
    if med_alle:      # 3.34.0: hvor godt hver enkelt titel i kataloget passer til profilen ("den nærmeste") – til "Nyt, som passer til dig"
        r["alle"] = {(z["t"]["kind"], z["t"]["tmdb"]): (z["naer"], z["fra"][0]["titel"] if z["fra"] else "", z["straf"]) for z in rk}
    return r


def _blandet(pos, rk, top):
    """"Lidt af det hele": hver positiv titel har sin egen rangliste over kandidater (ligheden med netop den titel, minus "Ikke for mig", plus film/serie-skub).
    Titlerne vælger på skift – Elsker først – deres bedste ledige kandidat, indtil loftet for titlen er nået, eller den ikke har flere, der er gode nok.
    Returnerer ([(kandidat, titlens nummer, titlens navn, point)], [pr. titel: {"titel", "svar", "gav", "bedste", "gode"}])."""
    lister, tal = {}, {}
    for i in range(len(pos)):
        L = sorted(((z["raa"][i] + z["ret"], -z["t"]["stemmer"], z["t"]["title"].lower(), n) for n, z in enumerate(rk)), key=lambda x: (-round(x[0], 1), x[1], x[2]))
        bedst = L[0][0] if L else 0.0
        graense = max(BUND, bedst - BUND_UNDER)
        lister[i] = [(p, n) for p, _, _, n in L if p >= graense][:200]
        tal[i] = {"titel": pos[i][0]["title"], "svar": pos[i][1], "gav": 0, "bedste": round(bedst), "gode": len(lister[i])}
    # 3.33.0: Elsker før Kan lide – og inden for hver den titel først, der har det bedste match, så listen begynder med det stærkeste (Jesper 6. dec.)
    orden = sorted(range(len(pos)), key=lambda i: (RAEKKEFOELGE[pos[i][1]], -tal[i]["bedste"], i))
    valgt, taget, hvor = [], set(), {i: 0 for i in orden}
    for _ in range(max(LOFT.values())):
        for i in orden:
            if tal[i]["gav"] >= LOFT[pos[i][1]] or len(valgt) >= top:
                continue
            while hvor[i] < len(lister[i]):
                p, n = lister[i][hvor[i]]
                hvor[i] += 1
                z = rk[n]
                if n in taget or any(motor.samme_serie(z["t"], v[0]["t"]) for v in valgt):        # allerede taget af en anden titel, eller samme serie som en, der er med
                    continue
                taget.add(n)
                valgt.append((z, i, pos[i][0]["title"], p))
                tal[i]["gav"] += 1
                break
    return valgt, [tal[i] for i in orden]


# ---------------------------------------------------------------- faste testprofiler (opdigtede smage, bygget af bibliotekets mest kendte titler)

TESTPROFILER = [
    ("action", "Kun action", "Fart på og intet andet", {"action": 1, "haesblaesende": 1}, {"romantik": 1}, "film"),
    ("krimi", "Den nordiske krimiseer", "Mørke krimier, helst serier", {"krimi": 1, "moerk": 1, "nordisk": 1}, {"komedie": 1, "feelgood": 1}, "serier"),
    ("komedie", "Hygge og humor", "Varme komedier", {"komedie": 1, "feelgood": 1}, {"gys": 1}, "begge"),
    ("scifi", "Sci-fi og fantasy", "Andre verdener", {"scifi": 1}, {"romantik": 1}, "begge"),
    ("familie", "Familien", "Noget, alle kan se", {"familie": 1, "feelgood": 1}, {"moerk": 1, "krimi": 1}, "film"),
    ("drama", "Det tunge drama", "Alvor og stærke personer", {"drama": 1, "alvorlig": 1, "karakter": 1}, {"action": 1, "haesblaesende": 1}, "begge"),
    ("bred", "Den brede seer", "Lidt af det hele – de mest kendte titler", {}, {}, "begge"),
    ("delt", "To smage i én", "Elsker både mørke krimier og varme komedier", {"krimi": 1, "moerk": 1}, {"gys": 1}, "begge"),
]
TEST_ELSKER, TEST_KAN_LIDE, TEST_NEJ = 4, 4, 2


def _mest_kendte(krav, n, ude=(), kind=None):
    """De n mest kendte mærkede titler (flest stemmer), der har alle kravets mærker på mindst 0,6 – højst én pr. filmserie."""
    T = motor.titler()
    P = [key for key, _, _ in motor._punkter()]
    ix = [P.index(k) for k in krav if k in P]
    ud, samlinger = [], set()
    for t in sorted(T.values(), key=lambda t: (-t["stemmer"], t["tmdb"])):
        k = (t["kind"], t["tmdb"])
        if len(ud) >= n:
            break
        if k in ude or not t["maerket"] or (kind and t["kind"] != kind) or (t["samling"] and t["samling"] in samlinger):
            continue
        if all((t["v"][i] or 0) >= mere.STAERK for i in ix):
            ud.append(k)
            if t["samling"]:
                samlinger.add(t["samling"])
    return ud


def testprofil(key):
    """En opdigtet profils svar, bygget af bibliotekets egne titler: {"navn", "tekst", "svar": {…}, "form"}. None, hvis nøglen er ukendt."""
    for k, navn, tekst, kan, nej, form in TESTPROFILER:
        if k != key:
            continue
        svar = {}
        if k == "bred":
            pos = [(x["type"], x["id"]) for x in selvset.kendte({}, set(), TEST_ELSKER + TEST_KAN_LIDE)]
        elif k == "delt":
            pos = []
            a, b = _mest_kendte(kan, 4), _mest_kendte({"komedie": 1, "feelgood": 1}, 4)
            for x, y in zip(a, b):
                pos += [x, y]
        else:
            pos = _mest_kendte(kan, TEST_ELSKER + TEST_KAN_LIDE)
        for i, p in enumerate(pos):
            svar[p] = "elsker" if i < TEST_ELSKER else "kan_lide"
        for p in (_mest_kendte(nej, TEST_NEJ, ude=set(svar)) if nej else []):
            svar[p] = "ikke_for_mig"
        return {"navn": navn, "tekst": tekst, "svar": svar, "form": form}
    return None


def for_fangarr(pid=None, test=""):
    """Sammenligningen til fanen Smag: måderne side om side for en rigtig profil eller en testprofil."""
    valg = {"profiler": [{"pid": p["id"], "navn": p["navn"], "konto": uid} for uid, ps in profil.oversigt().items() for p in ps],
            "testprofiler": [{"key": k, "navn": n, "tekst": t} for k, n, t, _, _, _ in TESTPROFILER],
            "metoder_liste": [{"key": k, "navn": n, "tekst": t} for k, n, t in METODER], "valgt_metode": indst()["metode"],
            "regler": {"bonus": BONUS, "bonus_fra": BONUS_FRA, "bonus_max": BONUS_MAX, "straf_fra": STRAF_FRA, "straf_max": STRAF_MAX, "form_bonus": FORM_BONUS, "top": TOP,
                       "loft_elsker": LOFT["elsker"], "loft_kan_lide": LOFT["kan_lide"], "bund": BUND, "bund_under": BUND_UNDER}}
    if test:
        tp = testprofil(test)
        if not tp:
            return {**valg, "grund": "Ukendt testprofil"}
        r = regn(tp["svar"], (), tp["form"])
        return {**valg, **r, "hvem": {"test": test, "navn": tp["navn"], "tekst": tp["tekst"], "form": tp["form"], "fravalg": [], "laert": ""}}
    if pid is None:
        return valg
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return {**valg, "grund": "Ukendt profil"}
    p = next((x for x in valg["profiler"] if x["pid"] == pid), None)
    if not p:
        return {**valg, "grund": "Ukendt profil"}
    q = selvset.spoergsmaal(int(p["konto"]), pid)
    r = regn(selvset.svar_for(pid), q["fravalg"], q["form"] or "begge")
    navne = dict(selvset.FRAVALG)
    return {**valg, **r, "hvem": {"pid": pid, "navn": p["navn"], "tekst": "", "form": q["form"] or "begge", "fravalg": [navne[k] for k in q["fravalg"]], "laert": selvset.laert(pid)}}
