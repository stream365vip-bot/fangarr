"""Buddy – trin C1b og C1c (Fangarr 3.26.0–3.28.0): "Hvad syntes du?", kendte titler som fyld og to korte spørgsmål.

Regler (Jesper, 5. dec. 2026 – claude/buddy-trin-c-byggeplan.md):
- Tautulli kender kun kontoen, ikke personen. En titel bliver først til en profils egen historik, når profilen selv siger det.
  Fra 3.27.0 svarer profilen med ét tryk: "Elsker den", "Kan lide den" og "Ikke for mig" er BEKRÆFTET set – og siger samtidig, hvad
  profilen syntes. "Har ikke set den" og "Ved ikke" er ikke bekræftet – og alt andet på kontoen er ukendt.
  Ukendt påvirker aldrig en personlig profil. Et svar gælder kun for den profil, der svarer.
- Højst ANTAL titler ad gangen: kun titler, der er set færdige (film mindst 85 %, serier mindst 2 afsnit), højst én pr. filmserie,
  en blanding af film og serier, nyere først, men med et par ældre.
- Trinnet kan forlades når som helst. Er det ikke gjort færdigt, eller er der set noget nyt på kontoen siden, viser guiden et lille kort.
- "Hele familien" (profil 0) bliver ikke spurgt.
- Svarene bruges ikke til forslag endnu (det kommer i C1d og C1e) – de gemmes kun.
"""
import datetime
import json
import threading
import time

from . import guide, mere, motor, profil, reality

D = {}
ANTAL = 15                           # Jesper 5. dec. kl. 17:21 (Gemini og ChatGPT anbefalede 10, Jesper ville have 20)
NYE_ANTAL = 10                       # så mange af de ANTAL tages fra de nyeste …
AELDRE_DAGE = 90                     # … og resten fra titler, der er set for mere end så mange dage siden (hvis der er nogen)
SAMME_SLAGS_MAX = 7                  # blandt de nyeste: højst så mange film eller så mange serier
# 3.27.0: ét tryk giver både "har set" og smag (Gemini). De tre første betyder, at profilen selv har set titlen.
SMAG = ("elsker", "kan_lide", "ikke_for_mig")
SVAR = SMAG + ("ikke_set", "ved_ikke", "mig", "sammen", "ikke")          # de tre sidste er svar fra 3.26.0 (set uden bedømmelse / ikke mig)
BEKRAEFTET = SMAG + ("mig", "sammen")
# 3.28.0 (trin C1c): en profil med for lidt historik – fx en helt ny kunde – får kendte titler som fyld, og alle får to korte spørgsmål.
MIN_RUNDE = 8                        # første runde har mindst så mange titler; mangler der historik, fyldes der op med kendte titler
KENDTE_FELT = 250                    # fyldet vælges blandt de så mange titler i Plex, flest har stemt på hos TMDB
KENDTE_DANSKE = 2                    # heraf mindst så mange danske, hvis der er nogen
# Hårde fravalg (3.29.0, efter Gemini og ChatGPT): kun SMALLE ting, man reelt aldrig vil se. Titler, der rammes, foreslås aldrig for profilen.
# De brede genrer (romantik, animation, dokumentar, science fiction, krig) er ikke fravalg – dem lærer Buddy af svarene på titlerne.
# Kun det, profilen selv vælger, er et fravalg; ét "Ikke for mig" er det ikke.
FRAVALG = (("gys", "Gys"), ("vold", "Meget vold"), ("reality", "Dating- og kendisreality"), ("anime", "Anime"), ("superhelte", "Superhelte"),
           ("western", "Western"), ("musical", "Musicals"))
VOLD_FRA = 0.95                      # 3.30.0: "Meget vold" er kun gennemgående grafisk vold (mærket 1) – ved 0,6 ramte det 1.380 titler, bl.a. The Dark Knight
ANIME_ORD = {"anime"}
SUPERHELTE_ORD = {"superhero", "superhero team", "masked superhero", "marvel cinematic universe (mcu)", "dc extended universe (dceu)", "dc universe (dcu)"}
MUSICAL_ORD = {"musical", "jukebox musical"}
FORM = ("film", "serier", "begge")   # en præference – vægter kun, fjerner intet
LAERT_MIN = 3                        # så mange positive svar skal der til, før Buddy siger, hvad han har lært
HUSK = 600                           # sekunder – kontoens historik hentes højst så tit hos Tautulli
_H, _L = {}, threading.Lock()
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
    return (D.get("nu") or datetime.datetime.now)()


def init():
    _run("CREATE TABLE IF NOT EXISTS b_set (pid INTEGER NOT NULL, uid INTEGER NOT NULL, kind TEXT NOT NULL, tmdb INTEGER NOT NULL, svar TEXT NOT NULL,"
         " set_dato TEXT, at TEXT NOT NULL, PRIMARY KEY (pid, kind, tmdb))")
    cols = {r["name"] for r in _rows("PRAGMA table_info(b_profile)")}
    if cols and "set_at" not in cols:
        _run("ALTER TABLE b_profile ADD COLUMN set_at TEXT")                 # hvornår profilen sidst forlod "Hvad har du selv set?"
        _run("ALTER TABLE b_profile ADD COLUMN set_faerdig INTEGER DEFAULT 0")    # 1 = den kom hele vejen igennem de titler, den blev vist
    if cols and "smag_at" not in cols:
        _run("ALTER TABLE b_profile ADD COLUMN smag_at TEXT")                # hvornår profilen svarede på de to spørgsmål (tom = ikke spurgt endnu)
        _run("ALTER TABLE b_profile ADD COLUMN fravalg TEXT")                # JSON-liste med nøgler fra FRAVALG
        _run("ALTER TABLE b_profile ADD COLUMN form TEXT")                   # film · serier · begge


def faerdige(uid):
    """{(kind, tmdb): dato} for de titler, kontoen har set færdige (film: mindst én afspilning på 85 %; serie: mindst 2 afsnit på 85 %).
    Datoen er den seneste afspilning. Huskes i HUSK sekunder. Svarer Tautulli ikke, kastes fejlen videre."""
    uid = int(uid)
    with _L:
        hit = _H.get(uid)
        if hit and time.time() - hit[0] < HUSK:
            return hit[1]
    ud = {}
    for (kind, tmdb), spil in guide._historik(uid).items():
        if kind == "movie":
            ok = any(x[1] >= guide.FAERDIG_PCT for x in spil)
        else:
            ok = len({x[2] for x in spil if x[1] >= guide.FAERDIG_PCT}) >= guide.I_GANG_AFSNIT
        if ok:
            ud[(kind, tmdb)] = max(x[0] for x in spil)
    with _L:
        _H[uid] = (time.time(), ud)
    return ud


def svar_for(pid):
    return {(r["kind"], r["tmdb"]): r["svar"] for r in _rows("SELECT kind, tmdb, svar FROM b_set WHERE pid=?", (int(pid),))}


def bekraeftet(pid):
    """Profilens egen, bekræftede historik: {(kind, tmdb)}. Det er den, C1d og C1e må bruge."""
    return {k for k, v in svar_for(pid).items() if v in BEKRAEFTET}


def smag(pid):
    """Hvad profilen syntes om det, den har set: {(kind, tmdb): "elsker" | "kan_lide" | "ikke_for_mig"}. Bruges i C1d."""
    return {k: v for k, v in svar_for(pid).items() if v in SMAG}


def _stand(uid, pid):
    r = _rows("SELECT set_at, set_faerdig FROM b_profile WHERE id=? AND plex_user_id=? AND status='aktiv'", (int(pid), int(uid)))
    return (r[0]["set_at"], bool(r[0]["set_faerdig"])) if r else (None, False)


def udvalg(uid, pid, alle=False):
    """De titler, profilen skal spørges om nu – højst ANTAL, i den rækkefølge de vises: [{type, id, title, year, set}].
    Har profilen været hele vejen igennem før, er det kun det, der er set på kontoen siden – medmindre den selv beder om flere (alle=True)."""
    F = faerdige(uid)
    har = svar_for(pid)
    set_at, faerdig = _stand(uid, pid)
    T = motor.titler()
    pulje = []
    for (kind, tmdb), dato in F.items():
        if (kind, tmdb) in har or (not alle and faerdig and set_at and dato <= set_at):
            continue
        fakta = mere._fakta([(kind, tmdb)]).get((kind, tmdb))
        if not fakta:
            continue                                                         # ligger ikke i Plex længere, eller er ikke i kataloget
        titel = mere.laeselig(fakta[0], fakta[2])
        if titel:
            pulje.append({"type": kind, "id": tmdb, "title": titel, "year": fakta[1] or "", "set": dato[:10], "_samling": (T.get((kind, tmdb)) or {}).get("samling")})
    pulje.sort(key=lambda x: (x["set"], x["id"]), reverse=True)
    graense = (_nu() - datetime.timedelta(days=AELDRE_DAGE)).date().isoformat()
    valgt, samlinger, slags = [], set(), {"movie": 0, "tv": 0}

    def tag(x, loft=True):
        if x in valgt or (x["_samling"] and x["_samling"] in samlinger):
            return
        if loft and slags[x["type"]] >= SAMME_SLAGS_MAX:
            return
        valgt.append(x)
        slags[x["type"]] += 1
        if x["_samling"]:
            samlinger.add(x["_samling"])
    for x in pulje:                                                          # de nyeste – en blanding af film og serier
        if len(valgt) >= NYE_ANTAL:
            break
        tag(x)
    for x in pulje:                                                          # et par ældre
        if len(valgt) >= ANTAL:
            break
        if x["set"] < graense:
            tag(x, loft=False)
    for x in pulje:                                                          # fyld op, hvis der mangler
        if len(valgt) >= ANTAL:
            break
        tag(x, loft=False)
    valgt.sort(key=lambda x: (x["set"], x["id"]), reverse=True)
    ud = [{k: v for k, v in x.items() if not k.startswith("_")} for x in valgt]
    if not alle and not faerdig and len(ud) < MIN_RUNDE:                     # for lidt historik: fyld op med kendte titler
        ud += kendte(har, {(x["type"], x["id"]) for x in ud}, MIN_RUNDE - len(ud))
    return ud


def kendte(har, valgte, n):
    """n kendte titler i Plex, som profilen ikke har svaret på: flest stemmer hos TMDB (genkendelighed – ikke bedømmelse), højst én pr. genre
    og én pr. filmserie, film og serier blandet, og et par danske. [{type, id, title, year, kendt: True}]"""
    if n <= 0:
        return []
    T = motor.titler()
    P = [key for key, _, _ in motor._punkter()]
    df = dict(zip(P, motor._C["df"]))
    felt = sorted((t for k, t in T.items() if k not in har and k not in valgte and t["maerket"]), key=lambda t: (-t["stemmer"], t["tmdb"]))[:KENDTE_FELT]

    def genre(t):
        g = [k for i, k in enumerate(P) if k in mere.GENRE and t["v"][i] is not None and t["v"][i] >= mere.STAERK]
        return min(g, key=lambda k: (df.get(k, 0), k)) if g else ""
    ud, genrer, samlinger, slags = [], set(), set(), {"movie": 0, "tv": 0}
    loft = n // 2 + 1

    def tag(t, fri=False, saet=None):
        g = genre(t)
        saet = genrer if saet is None else saet                              # de danske har deres eget regnskab, så de ikke spærrer for genren
        if len(ud) >= n or (t["samling"] and t["samling"] in samlinger) or any(x["id"] == t["tmdb"] and x["type"] == t["kind"] for x in ud):
            return
        if not fri and (g in saet or slags[t["kind"]] >= loft):
            return
        fakta = mere._fakta([(t["kind"], t["tmdb"])]).get((t["kind"], t["tmdb"]))
        titel = mere.laeselig(fakta[0], fakta[2]) if fakta else None
        if not titel:
            return
        ud.append({"type": t["kind"], "id": t["tmdb"], "title": titel, "year": fakta[1] or "", "kendt": True})
        saet.add(g)
        slags[t["kind"]] += 1
        if t["samling"]:
            samlinger.add(t["samling"])
    danske = set()
    for t in [t for t in felt if t["sprog"] == "da"][:KENDTE_DANSKE * 4]:
        if len(ud) >= min(KENDTE_DANSKE, n):
            break
        tag(t, saet=danske)
    for t in felt:
        tag(t)
    for t in felt:                                                           # fyld op, hvis genrerne slap op
        tag(t, fri=True)
    return ud


def _rate_ok(uid, n=120, secs=600):
    now = time.time()
    with _rate_lock:
        ts = [t for t in _rate.get(uid, []) if now - t < secs]
        ok = len(ts) < n
        if ok:
            ts.append(now)
        _rate[uid] = ts
        return ok


def gem_svar(uid, pid, kind, tmdb, svar):
    """Gem profilens svar for én titel. Kun titler, kontoen faktisk har set færdige, kan besvares. Returnerer True, hvis det blev gemt."""
    try:
        uid, pid, tmdb = int(uid), int(pid), int(tmdb)
    except (TypeError, ValueError):
        return False
    if svar not in SVAR or kind not in ("movie", "tv") or pid == 0 or not profil.findes(uid, pid) or not _rate_ok(uid):
        return False
    try:
        dato = faerdige(uid).get((kind, tmdb))
    except Exception:
        dato = None
    if not dato and not _rows("SELECT 1 x FROM b_title WHERE kind=? AND tmdb=? AND i_plex=1", (kind, tmdb)):
        return False                                             # kun titler fra kontoens historik eller fra Plex (det kendte fyld) kan besvares
    _run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, set_dato, at) VALUES (?,?,?,?,?,?,?) "
         "ON CONFLICT(pid, kind, tmdb) DO UPDATE SET svar=excluded.svar, set_dato=excluded.set_dato, at=excluded.at",
         (pid, uid, kind, tmdb, svar, dato, _nu().isoformat(timespec="seconds")))
    return True


def slut(uid, pid, faerdig):
    """Profilen forlod trinnet. faerdig=True: den kom igennem alle de viste titler."""
    if int(pid) == 0 or not profil.findes(uid, pid):
        return False
    _run("UPDATE b_profile SET set_at=?, set_faerdig=? WHERE id=? AND plex_user_id=?", (_nu().isoformat(timespec="seconds"), 1 if faerdig else 0, int(pid), int(uid)))
    return True


def spoergsmaal(uid, pid):
    r = _rows("SELECT smag_at, fravalg, form FROM b_profile WHERE id=? AND plex_user_id=? AND status='aktiv'", (int(pid), int(uid)))
    if not r:
        return {"spurgt": True, "fravalg": [], "form": ""}
    try:
        fv = [k for k in json.loads(r[0]["fravalg"] or "[]") if k in dict(FRAVALG)]
    except ValueError:
        fv = []
    return {"spurgt": bool(r[0]["smag_at"]), "fravalg": fv, "form": r[0]["form"] or ""}


def gem_spoergsmaal(uid, pid, fravalg, form):
    """Profilens fravalg (kun kendte nøgler) og om den ser mest film eller serier. Tomt svar er også et svar."""
    if int(pid) == 0 or not profil.findes(uid, pid):
        return False
    fv = [k for k, _ in FRAVALG if isinstance(fravalg, (list, tuple)) and k in fravalg]
    _run("UPDATE b_profile SET smag_at=?, fravalg=?, form=? WHERE id=? AND plex_user_id=?",
         (_nu().isoformat(timespec="seconds"), json.dumps(fv), form if form in FORM else "begge", int(pid), int(uid)))
    return True


def fravalgt(pid):
    """Nøglerne for det, profilen aldrig vil se – til C1d og C1e."""
    r = _rows("SELECT fravalg FROM b_profile WHERE id=? AND status='aktiv'", (int(pid),))
    try:
        return {k for k in json.loads((r[0]["fravalg"] if r else None) or "[]") if k in dict(FRAVALG)}
    except ValueError:
        return set()


_FV = {"stempel": None, "kort": {}}


def fravalg_kort():
    """{(kind, tmdb): {nøgler}} – hvilke fravalg hver titel i kataloget rammes af. Gys, vold og western kommer fra mærkerne;
    reality, anime, superhelte og musicals fra TMDB's genre og nøgleord (kataloget har ingen mærker for dem). Huskes, til kataloget ændres."""
    T = motor.titler()
    real = reality.ramte()
    st = (motor._C["stempel"], frozenset(real))                  # regnes om, når kataloget eller sorteringen af reality-serierne ændres
    with _L:
        if _FV["stempel"] == st:
            return _FV["kort"]
    P = [key for key, _, _ in motor._punkter()]
    ix = {k: P.index(k) for k in ("gys", "western", "animation") if k in P}
    kort = {}
    for k, t in T.items():
        v = lambda key: (t["v"][ix[key]] or 0) if key in ix else 0
        ramt = set()
        if v("gys") >= mere.STAERK:
            ramt.add("gys")
        if v("western") >= mere.STAERK:
            ramt.add("western")
        if ((t.get("graenser") or {}).get("vold") or 0) >= VOLD_FRA:
            ramt.add("vold")
        if k in real:                                            # 3.30.0: kun dating, fest og kendisdrama – sorteret af AI'en, rettet af Jesper
            ramt.add("reality")
        if t["ord"] & ANIME_ORD or (v("animation") >= mere.STAERK and t["sprog"] == "ja"):
            ramt.add("anime")
        if t["ord"] & SUPERHELTE_ORD:
            ramt.add("superhelte")
        if t["ord"] & MUSICAL_ORD:
            ramt.add("musical")
        if ramt:
            kort[k] = ramt
    for k in real:                                               # også reality-serier, motoren ikke kender (uden mærker)
        kort.setdefault(k, set()).add("reality")
    with _L:
        _FV.update(stempel=st, kort=kort)
    return kort


def fravalg_tal(eksempler=4):
    """Til Fangarr: hvor mange titler i Plex hvert fravalg rammer, med et par kendte eksempler – så det kan ses, om genkendelsen holder."""
    T = motor.titler()
    K = fravalg_kort()
    ud = []
    for key, navn in FRAVALG:
        noegler = [k for k, v in K.items() if key in v]
        ramte = sorted((T[k] for k in noegler if k in T), key=lambda t: -t["stemmer"])
        navne = [t["title"] for t in ramte[:eksempler]]
        if key == "reality" and len(navne) < eksempler:          # reality-serier uden mærker står ikke i motorens katalog
            navne = [x["title"] for x in reality.serier() if (x["kind"], x["tmdb"]) in set(noegler)][:eksempler]
        ud.append({"key": key, "navn": navn, "antal": len(noegler), "eksempler": navne})
    return ud


# Hverdagssprog til "Det har jeg lært" (3.29.0): genre og stemning smelter sammen ("mørke krimier"), og trækkene siges, som man selv ville sige dem.
L_GENRE = {"action": ("actionfilm", 1), "eventyr": ("eventyr", 1), "komedie": ("komedier", 1), "drama": ("dramaer", 1), "scifi": ("science fiction", 0), "fantasy": ("fantasy", 0),
           "krimi": ("krimier", 1), "mysterie": ("mysterier", 1), "thriller": ("thrillere", 1), "gys": ("gys", 0), "romantik": ("kærlighedshistorier", 1),
           "historisk": ("historiske dramaer", 1), "krig": ("krigsfilm", 1), "western": ("westerns", 1), "musik": ("musikfilm", 1), "dokumentar": ("dokumentarer", 1),
           "animation": ("animation", 0)}
L_TILLAEG = {"moerk": ("mørk", "mørke"), "feelgood": ("varm", "varme"), "spaending": ("spændende", "spændende"), "alvorlig": ("alvorlig", "alvorlige"), "let": ("let", "lette"),
             "roerende": ("rørende", "rørende"), "absurd": ("skæv", "skæve"), "romantisk": ("romantisk", "romantiske"), "langsom": ("rolig", "rolige"),
             "haesblaesende": ("hæsblæsende", "hæsblæsende")}
L_TRAEK = {"moerk": "mørk stemning", "feelgood": "varme historier", "spaending": "spænding", "roerende": "historier, der rører", "alvorlig": "alvorlige historier", "satire": "skarp humor",
           "absurd": "skæv humor", "romantisk": "romantik", "langsom": "roligt tempo", "haesblaesende": "fart på", "overraskelser": "overraskelser undervejs", "dialog": "gode dialoger",
           "jordnaer": "realistiske historier", "visuel": "flotte billeder", "kraevende": "noget at tænke over", "let": "noget let", "karakter": "stærke personer",
           "antihelt": "personer med kant", "nordisk": "nordiske historier", "britisk": "britiske historier", "storby": "storbyen", "smaaby": "livet i en lille by", "natur": "naturen",
           "historisk_tid": "historiske fortællinger", "fremtid": "fremtiden", "sand_historie": "virkelige historier"}
LAERT_GENRE = 0.4                    # en genre nævnes, når den står på mindst så stor en del af de titler, profilen kan lide – også selv om den er almindelig i biblioteket
LAERT_ANDEL = 0.5                    # et træk skal gå igen i mindst så stor en del af de titler, profilen kan lide …
LAERT_LOEFT = 0.1                    # … og være så meget mere almindeligt dér end i biblioteket som helhed


def laert(pid):
    """Hvad Buddy har lært af profilens positive svar – i hverdagssprog, uden tal: "mørke krimier, realistiske historier og roligt tempo".
    "" ved for få svar. Kun træk, der tydeligt går igen i det, profilen kan lide, og som er mere almindelige dér end i biblioteket. Elsker tæller dobbelt."""
    T = motor.titler()
    pos = [(T[k], 2.0 if v == "elsker" else 1.0) for k, v in smag(pid).items() if v in ("elsker", "kan_lide") and k in T]
    if len(pos) < LAERT_MIN:
        return ""
    P = [key for key, _, _ in motor._punkter()]
    alle = list(T.values())
    vaegt = sum(w for _, w in pos)
    kand, genrer = [], []
    for i, key in enumerate(P):
        if key not in L_GENRE and key not in L_TRAEK:
            continue
        har = [w for t, w in pos if t["v"][i] is not None and t["v"][i] >= mere.STAERK]
        if len(har) < 2:
            continue
        andel = sum(har) / vaegt
        bib = sum(1 for t in alle if t["v"][i] is not None and t["v"][i] >= mere.STAERK) / max(1, len(alle))
        if key in L_GENRE and andel >= LAERT_GENRE:
            genrer.append((andel - bib >= LAERT_LOEFT, andel - bib, andel, key))
        if key in L_TRAEK and andel >= LAERT_ANDEL and andel - bib >= LAERT_LOEFT:
            kand.append((andel - bib, key))
    kand.sort(reverse=True)
    g = max(genrer)[3] if genrer else None                       # helst en genre, profilen har mere af end biblioteket – ellers den, der går mest igen
    traek = [k for _, k in kand]
    dele = []
    if g:
        navn, flertal = L_GENRE[g]
        t = next((k for k in traek if k in L_TILLAEG), None)
        if t:
            traek.remove(t)
            navn = L_TILLAEG[t][flertal] + " " + navn
        dele.append(navn)
    for k in traek:
        if len(dele) >= 3:
            break
        ny = L_TRAEK[k]
        if "humor" in ny and any("humor" in d or "komedier" in d for d in dele):
            continue
        if any(d.split()[-1] == ny.split()[-1] for d in dele):   # ikke "alvorlige historier og realistiske historier"
            continue
        dele.append(ny)
    if not dele:
        return ""
    return dele[0] if len(dele) == 1 else ", ".join(dele[:-1]) + " og " + dele[-1]


def for_guiden(uid, pid, hvad="", kind=None, tmdb=None, svar=None, faerdig=False, fravalg=None, form=None):
    """Svaret til guiden. hvad: "" (hvad skal profilen spørges om?), "flere" (profilen vil selv bekræfte flere), "svar" eller "slut".
    vis = åbn trinnet nu (profilen har aldrig været der) · kort = vis det lille kort på forsiden (ikke færdig, eller noget nyt er set)."""
    if not guide.er_til(uid):
        return {"on": False}
    tom = {"on": True, "vis": False, "kort": False, "titler": [], "bekraeftet": 0, "faerdig": False, "rest": 0, "spm": False}
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return tom
    if pid == 0 or not profil.findes(uid, pid):
        return tom
    if hvad == "svar":
        return {"on": True, "ok": gem_svar(uid, pid, kind, tmdb, svar), "bekraeftet": len(bekraeftet(pid))}
    if hvad == "slut":
        return {"on": True, "ok": slut(uid, pid, bool(faerdig)), "bekraeftet": len(bekraeftet(pid))}
    if hvad == "smag":
        return {"on": True, "ok": gem_spoergsmaal(uid, pid, fravalg, form), "laert": laert(pid)}
    if hvad == "laert":
        return {"on": True, "laert": laert(pid)}
    if hvad == "ret":                                            # profilen vil rette sine fravalg og sit svar på film/serier
        q = spoergsmaal(uid, pid)
        return {"on": True, "fravalg_valg": [{"key": k, "navn": n} for k, n in FRAVALG], "fravalg": q["fravalg"], "form": q["form"]}
    try:
        titler = udvalg(uid, pid, alle=hvad == "flere")
        rest = max(0, len([k for k in faerdige(uid) if k not in svar_for(pid)]) - len(titler))
    except Exception as e:                                       # Tautulli svarer ikke: guiden skal bare lade være med at spørge
        D["log"].warning("Buddy: Hvad syntes du? kunne ikke hente historikken (%s)", e.__class__.__name__)
        return tom
    q = spoergsmaal(uid, pid)
    spm = not q["spurgt"] and hvad != "flere"
    P = mere._plakater([(x["type"], x["id"]) for x in titler])
    for x in titler:
        x["poster"] = P.get((x["type"], x["id"]), "")
    set_at, faerdig_foer = _stand(uid, pid)
    noget = bool(titler) or spm
    return {"on": True, "vis": noget and not set_at, "kort": noget and bool(set_at) and hvad != "flere", "titler": titler, "bekraeftet": len(bekraeftet(pid)),
            "faerdig": faerdig_foer, "rest": rest, "spm": spm, "fravalg_valg": [{"key": k, "navn": n} for k, n in FRAVALG] if spm else []}


def ryd_profil(pid):
    _run("DELETE FROM b_set WHERE pid=?", (int(pid),))


def ryd_konto(uid):
    _run("DELETE FROM b_set WHERE uid=?", (int(uid),))
    with _L:
        _H.pop(int(uid), None)


def tal():
    """{pid: {"set": antal bekræftede, "elsker": n, "kan_lide": n, "ikke_for_mig": n, "fravalg": [navne], "form": …, "laert": …}} – til Fangarr."""
    ud = {}
    navne = dict(FRAVALG)
    for r in _rows("SELECT id, fravalg, form FROM b_profile WHERE status='aktiv'"):
        try:
            fv = [navne[k] for k in json.loads(r["fravalg"] or "[]") if k in navne]
        except ValueError:
            fv = []
        ud[r["id"]] = {"set": 0, "elsker": 0, "kan_lide": 0, "ikke_for_mig": 0, "fravalg": fv, "form": r["form"] or "", "laert": laert(r["id"])}
    for r in _rows("SELECT pid, svar, COUNT(*) n FROM b_set GROUP BY pid, svar"):
        t = ud.setdefault(r["pid"], {"set": 0, "elsker": 0, "kan_lide": 0, "ikke_for_mig": 0, "fravalg": [], "form": "", "laert": ""})
        if r["svar"] in BEKRAEFTET:
            t["set"] += r["n"]
        if r["svar"] in SMAG:
            t[r["svar"]] += r["n"]
    return ud
