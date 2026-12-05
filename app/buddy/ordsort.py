"""Buddy – sortering af TMDB's nøgleord (Fangarr 3.21.0).

Første testrapport viste, at nøgleordene både hjalp (The Shawshank Redemption fik fængselsfilm via "prison") og skadede
(Vikings fik Peaky Blinders øverst via "historical", "historical drama" og "violence"). Årsagen: ordene rummer stemning,
produktion, genrer og meget brede ord, og "sjældent vejer mest" lod "waitress" veje tungt.

Derfor lægges hvert ord én gang i en fast kategori. Kun ord, der siger, hvad historien handler om, hvor og hvornår den
foregår, eller hvilken konkret situation den bygger på, kan give tillæg i motoren. Ukendt eller tvivlsomt tæller 0.
Til AI'en sendes kun ordene – ingen titler og intet om kunder. Jesper kan rette enhver kategori; hans valg overskrives ikke.
"""
import json
import re

from . import ai

D = {}
# (kode til AI'en, nøgle, navn, point pr. ord, loft for kategorien). Point 0 = tæller ikke i ligheden.
KAT = [("P", "periode", "Periode og begivenhed", 2.5, 2.5),
       ("D", "aarti", "Årti eller århundrede", 1.0, 1.0),
       ("M", "miljoe", "Miljø og sted i fortællingen", 1.5, 3.0),
       ("E", "emne", "Emne eller konflikt", 1.5, 3.0),
       ("S", "situation", "Konkret fortællesituation", 1.0, 2.0),
       ("T", "stemning", "Stemning og følelser", 0, 0),
       ("G", "genre", "Genre", 0, 0),
       ("X", "produktion", "Produktion og format", 0, 0),
       ("A", "advarsel", "Indholdsadvarsel", 0, 0),
       ("R", "rolle", "Relationer og roller", 0, 0),
       ("F", "franchise", "Studie og filmunivers", 0, 0),
       ("L", "geografi", "By eller land alene", 0, 0),
       ("U", "ukendt", "Ukendt eller tvivlsomt", 0, 0)]
KODE = {k: key for k, key, _, _, _ in KAT if key != "aarti"}
NAVN = {key: navn for _, key, navn, _, _ in KAT}
POINT = {key: (p, loft) for _, key, _, p, loft in KAT if p}
BOGSTAV = {"periode": "P", "aarti": "Å", "miljoe": "M", "emne": "E", "situation": "S"}     # til testrapporten
# 3.21.1: et bart årti eller århundrede ("1940s", "19th century") er baggrund, ikke et emne. Første rapport med sorterede ord viste, at "1940s"
# alene hentede The Godfather ind til The Shawshank Redemption. De får derfor deres egen kategori med færre point, og de tæller KUN, når to
# titler også deler et andet ord, der tæller. Opdelingen sker på ordets form – ingen AI. Begivenheder ("world war ii") er stadig Periode.
KRAEVER_ANDET = {"aarti"}
_AARTI = re.compile(r"^(?:\d{2,4}0s|\d{1,2}(?:st|nd|rd|th) century(?: bc)?)$")


def er_aarti(o):
    return bool(_AARTI.match(o))
BATCH = 200                      # ord pr. kald
ORD_NAT = 600                    # natjobbet sorterer højst så mange nye ord
ORD_VERSION = 2
MIN_TITLER = 2                   # et ord på kun én titel kan aldrig være fælles for to – det sorteres ikke (og koster ikke noget)
TOK_SYSTEM, TOK_IND, TOK_UD = 1100, 6, 7     # til prisskønnet: tokens i instruksen pr. kald og pr. ord ind og ud

SYSTEM = """Du sorterer nøgleord fra filmdatabasen TMDB. Ordene bruges til at finde film og serier, der ligner hinanden.
Et ord er kun nyttigt, hvis det siger, HVAD historien handler om, HVOR og HVORNÅR den foregår, eller hvilken KONKRET situation den bygger på.

Giv hvert ord præcis én kode:
P = periode eller historisk begivenhed: world war ii, 1940s, 19th century, middle ages, vietnam war, d-day, cold war, victorian england, american civil war
M = miljø eller sted i fortællingen: prison, hospital, small town, high school, submarine, space station, wild west, courtroom, frontier, boarding school
E = emne eller central konflikt: zombie, time travel, heist, serial killer, artificial intelligence (a.i.), vampire, organized crime, slavery, mafia, espionage, boxing
S = konkret fortællesituation: road trip, prison escape, wrongful imprisonment, kidnapping, bank robbery, missing person, plane crash, undercover, home invasion
T = stemning, tone eller følelse: amused, hilarious, intense, admiring, dark, gritty, nostalgic, melancholy, shocking, suspenseful, feelgood, exciting, violent
G = genre eller undergenre: thriller, romcom, dark comedy, period drama, historical drama, slasher, nordic noir, musical, biography, sitcom, documentary, neo-noir
X = produktion, forlæg eller format: based on novel or book, based on true story, sequel, remake, prequel, spin off, aftercreditsstinger, woman director, 3d animation, miniseries, black and white, short film, found footage, stand-up comedy
A = indholdsadvarsel eller meget ubehageligt motiv, som ikke bør gøre to titler ens: rape, suicide, child abuse, sexual assault, torture, self-harm, gore, incest
R = relation, rolle eller erhverv uden mere: friendship, family, parent child relationship, female protagonist, waitress, doctor, teacher, teenager, best friend, single mother, villain, hero
F = studie, filmunivers eller figur fra et bestemt univers: marvel cinematic universe (mcu), pixar, dc extended universe (dceu), star wars collection, james bond, sherlock holmes
L = by, stat eller land alene: new york city, london, england, denmark, california, paris, france, texas
U = du er i tvivl, ordet er meningsløst eller for bredt til at sige noget: love, death, time, secret, journey, fight, tuwaderalit

Regler:
- Vælg U, hvis du er i tvivl. Et forkert ja er værre end et nej.
- Meget brede ord (love, death, murder, revenge, violence, betrayal) er U – de står på alt for forskellige titler.
- Et sted, der er mere end geografi, er M: "wild west", "victorian england" (også P er i orden), "small town", "alaska wilderness". En by eller et land alene er L.
- Et årti eller århundrede er altid P.
- Dyr, væsner og ting, som historien handler om (dinosaur, shark, dragon, robot), er E. En tilfældig rekvisit (key, letter, mask) er U.

Svar KUN med ét JSON-objekt, hvor nøglen er ordets nummer og værdien er koden, fx {"1":"P","2":"T","3":"E"}. Ingen forklaring."""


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
            con.execute("CREATE TABLE IF NOT EXISTS b_ord (ord TEXT PRIMARY KEY, kategori TEXT NOT NULL, kilde TEXT NOT NULL DEFAULT 'ai', model TEXT, version INTEGER, at TEXT)")
            for r in con.execute("SELECT ord FROM b_ord WHERE kilde='ai' AND kategori='periode'").fetchall():      # 3.21.1: årtier, AI'en allerede har lagt under Periode
                if er_aarti(r[0]):
                    con.execute("UPDATE b_ord SET kategori='aarti', version=? WHERE ord=?", (ORD_VERSION, r[0]))
    finally:
        con.close()


def alle_ord():
    """{ord: antal titler i Plex med ordet}."""
    tael = {}
    for r in _rows("SELECT facts FROM b_title WHERE i_plex=1 AND facts IS NOT NULL"):
        try:
            ordene = json.loads(r["facts"]).get("noegleord") or []
        except (TypeError, ValueError):
            continue
        for o in {str(x).strip().lower() for x in ordene if str(x).strip()}:
            tael[o] = tael.get(o, 0) + 1
    return tael


def kategorier():
    return {r["ord"]: r["kategori"] for r in _rows("SELECT ord, kategori FROM b_ord")}


def mangler(tael=None):
    """De ord, der ikke er sorteret endnu – de mest brugte først."""
    tael = alle_ord() if tael is None else tael
    har = set(kategorier())
    return sorted((o for o in tael if o not in har and tael[o] >= MIN_TITLER), key=lambda o: (-tael[o], o))


def skoen_kr(antal, model, kurs=ai.KURS):
    """Groft prisskøn for at sortere så mange ord. Den rigtige pris står i AI-loggen bagefter."""
    if not antal:
        return 0.0
    kald = -(-antal // BATCH)
    return ai.pris_kr(model, kald * TOK_SYSTEM + antal * TOK_IND, antal * TOK_UD, kurs)


def bruger_tekst(ordene):
    return "Sortér disse nøgleord:\n" + "\n".join(f"{i}. {o}" for i, o in enumerate(ordene, 1))


def valider(tekst, ordene):
    """{ord: kategori} for de numre, AI'en har givet en gyldig kode. Afviser svaret, hvis under halvdelen kan bruges."""
    m = re.search(r"\{.*\}", tekst or "", re.S)
    if not m:
        raise ValueError("intet JSON-objekt i svaret")
    try:
        d = json.loads(m.group(0))
    except ValueError:
        raise ValueError("JSON kan ikke læses")
    if not isinstance(d, dict):
        raise ValueError("svaret er ikke et objekt")
    ud = {}
    for k, v in d.items():
        try:
            i = int(str(k).strip().rstrip("."))
        except ValueError:
            continue
        kode = str(v).strip().upper()[:1]
        if 1 <= i <= len(ordene) and kode in KODE:
            ud[ordene[i - 1]] = KODE[kode]
    if len(ud) * 2 < len(ordene):
        raise ValueError(f"kun {len(ud)} af {len(ordene)} ord fik en gyldig kode")
    return ud


def gem(par, kilde="ai", model="", nu=""):
    """Gem {ord: kategori}. AI'en overskriver aldrig det, Jesper selv har valgt."""
    con = D["db"]()
    try:
        with con:
            for o, kat in par.items():
                if kat not in NAVN:
                    continue
                if kilde == "ai":
                    kat = "aarti" if kat == "periode" and er_aarti(o) else kat
                    con.execute("INSERT INTO b_ord (ord, kategori, kilde, model, version, at) VALUES (?,?,?,?,?,?) "
                                "ON CONFLICT(ord) DO UPDATE SET kategori=excluded.kategori, model=excluded.model, version=excluded.version, at=excluded.at WHERE b_ord.kilde<>'jesper'",
                                (o, kat, kilde, model, ORD_VERSION, nu))
                else:
                    con.execute("INSERT INTO b_ord (ord, kategori, kilde, model, version, at) VALUES (?,?,?,?,?,?) "
                                "ON CONFLICT(ord) DO UPDATE SET kategori=excluded.kategori, kilde=excluded.kilde, at=excluded.at", (o, kat, kilde, "", ORD_VERSION, nu))
    finally:
        con.close()


def sorter(model, kurs=ai.KURS, hoejst=None, stop=None, puls=None, klar=None, nu=lambda: ""):
    """Sortér de ord, der mangler, i bidder af BATCH. Returnerer {sorteret, afvist, kr, tilbage, grund}.
    klar() giver en tekst, hvis AI'en ikke må bruges længere (loft nået) – så stoppes der pænt."""
    ordene = mangler()
    if hoejst is not None:
        ordene = ordene[:hoejst]
    res = {"sorteret": 0, "afvist": 0, "kr": 0.0, "tilbage": 0, "grund": ""}
    for i in range(0, len(ordene), BATCH):
        if stop and stop():
            res["grund"] = "stoppet"
            break
        grund = klar() if klar else ""
        if grund:
            res["grund"] = grund
            break
        bid = ordene[i:i + BATCH]
        try:
            par, kr = ai.spoerg(SYSTEM, bruger_tekst(bid), model, "noegleord", len(bid), lambda t, b=bid: valider(t, b), kurs)
        except ai.AIFejl as e:
            res["afvist"] += len(bid)
            if e.kode in (400, 401, 403, 404):                    # nøgle eller model er forkert: flere kald hjælper ikke
                res["grund"] = str(e)
                break
            continue
        gem(par, "ai", model, nu())
        res["sorteret"] += len(par)
        res["kr"] += kr
        if puls:
            puls(res["sorteret"])
    res["tilbage"] = len(mangler())
    return res


def oversigt(tael=None):
    """Pr. kategori: antal ord og hvor mange gange de står på en titel. Plus hvor mange ord der mangler."""
    tael = alle_ord() if tael is None else tael
    K = kategorier()
    ud = {key: {"key": key, "navn": navn, "taeller": bool(p), "point": p, "loft": loft, "ord": 0, "brug": 0, "rettet": 0, "kraever_andet": key in KRAEVER_ANDET} for _, key, navn, p, loft in KAT}
    for r in _rows("SELECT kategori, COUNT(*) n FROM b_ord WHERE kilde='jesper' GROUP BY kategori"):
        if r["kategori"] in ud:
            ud[r["kategori"]]["rettet"] = r["n"]
    mang = enlige = 0
    for o, n in tael.items():
        k = K.get(o)
        if k in ud:
            ud[k]["ord"] += 1
            ud[k]["brug"] += n
        elif n >= MIN_TITLER:
            mang += 1
        else:
            enlige += 1
    return {"kategorier": list(ud.values()), "mangler": mang, "i_alt": len(tael) - enlige, "enlige": enlige}


def liste(kat="", q="", mindst=1, hoejst=300, tael=None):
    tael = alle_ord() if tael is None else tael
    K = {r["ord"]: r for r in _rows("SELECT ord, kategori, kilde FROM b_ord")}
    q = (q or "").strip().lower()
    ud = []
    for o, n in tael.items():
        r = K.get(o)
        k = r["kategori"] if r else ""
        if n < mindst or (q and q not in o) or (kat == "mangler" and r) or (kat and kat != "mangler" and k != kat):
            continue
        ud.append({"ord": o, "antal": n, "kategori": k, "kilde": r["kilde"] if r else ""})
    ud.sort(key=lambda x: (-x["antal"], x["ord"]))
    return {"antal": len(ud), "ord": ud[:hoejst]}
