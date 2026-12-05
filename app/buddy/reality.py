"""Buddy – reality-serierne sorteres i undertyper (Fangarr 3.30.0).

Hvorfor (Jesper, 5. dec. 2026): fravalget "Reality" ramte alle 186 serier med TMDB's genre Reality – også Top Gear, Hell's Kitchen og
Gold Rush. Jesper mener programmer som Paradise Hotel, Ex on the Beach og The Kardashians. TMDB's data kan ikke skille dem ad: netop
de danske dating- og festprogrammer har ingen nøgleord, og de øvrige genrer hjælper ikke. Derfor sorterer AI'en serierne én gang
(samme fremgangsmåde som nøgleordene i 3.21.0), nye serier sorteres af natjobbet, og Jesper kan rette hver enkelt.

Til AI'en sendes kun titel, år, land og TMDB's nøgleord – intet om kunder.
"""
import json
import re

from . import ai

D = {}
GENRE = 10764                    # TMDB's genre "Reality"
TYPER = [("D", "dating", "Dating og fest"), ("K", "kendis", "Kendis- og familiedrama"), ("V", "konkurrence", "Konkurrencer og gameshows"),
         ("M", "mad", "Mad og bagning"), ("A", "arbejde", "Biler, håndværk og hårdt arbejde"), ("L", "livsstil", "Bolig, økonomi og livsstil"),
         ("N", "natur", "Natur, rejser og overlevelse"), ("X", "andet", "Andet")]
KODE = {k: key for k, key, _ in TYPER}
NAVN = {key: navn for _, key, navn in TYPER}
FRAVALG_TYPER = ("dating", "kendis")          # det, fravalget "Dating- og kendisreality" rammer (Jesper: dating, fest og Kardashians)
BATCH = 60
NAT = 40                         # natjobbet sorterer højst så mange nye serier
TOK_SYSTEM, TOK_IND, TOK_UD = 700, 45, 7

SYSTEM = """Du sorterer reality-serier i undertyper for en dansk streamingtjeneste. Brug det, du ved om serien; titlen er ofte nok.

Giv hver serie præcis ét bogstav:
D = dating, fest og parforhold som underholdning: Paradise Hotel, Ex on the Beach, Love Island, Love is Blind, The Bachelor, Too Hot to Handle, 90 Day Fiancé, Sommer i Magaluf, Gift ved første blik
K = kendis- og familiedrama, hverdagsliv og konflikter hos kendte eller særlige familier: The Kardashians, The Real Housewives, Selling Sunset, Dance Moms, 1000-lb Sisters, Welcome to Plathville, Familien fra Bryggen
V = konkurrencer, gameshows, talentshows og spil uden dating: The Traitors, Forræder, Robinson Ekspeditionen, Survivor, Britain's Got Talent, Beast Games, LEGO Masters, Stormester, Squid Game: The Challenge
M = mad og bagning: MasterChef, Hell's Kitchen, Den store bagedyst, The Great British Bake Off
A = biler, håndværk, maskiner og hårdt arbejde: Top Gear, The Grand Tour, Clarkson's Farm, Wheeler Dealers, Gold Rush, Deadliest Catch
L = bolig, økonomi, mode og livsstil: Luksusfælden, Hammerslag, Queer Eye, Fra 1-værelses til Strandvejsvilla
N = natur, rejser og overlevelse uden konkurrence: Alene i vildmarken, Nak & Æd, Verdensmænd, Bear Grylls
X = andet, eller du kender ikke serien og kan ikke se typen af titlen

Er du i tvivl mellem D og K, så vælg den, der fylder mest i serien. Kender du ikke serien, og siger titlen og nøgleordene ikke noget: X.

Svar KUN med ét JSON-objekt, hvor nøglen er seriens nummer og værdien er bogstavet: {"1": "D", "2": "A"}"""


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
            con.execute("CREATE TABLE IF NOT EXISTS b_reality (kind TEXT NOT NULL, tmdb INTEGER NOT NULL, type TEXT NOT NULL, kilde TEXT NOT NULL DEFAULT 'ai',"
                        " model TEXT, at TEXT, PRIMARY KEY (kind, tmdb))")
    finally:
        con.close()


def serier():
    """Alle titler i Plex med TMDB's genre Reality: [{kind, tmdb, title, year, stemmer, lande, ord}] – de mest kendte først."""
    ud = []
    for r in _rows("SELECT kind, tmdb, title, year, facts FROM b_title WHERE i_plex=1"):
        try:
            f = json.loads(r["facts"] or "{}")
        except ValueError:
            continue
        if GENRE in (f.get("genrer") or []):
            ud.append({"kind": r["kind"], "tmdb": r["tmdb"], "title": r["title"] or f.get("titel") or "", "year": r["year"] or "", "stemmer": f.get("stemmer") or 0,
                       "lande": [str(x) for x in (f.get("lande") or [])][:2], "ord": [str(o) for o in (f.get("noegleord") or [])][:8]})
    ud.sort(key=lambda x: (-x["stemmer"], x["title"].lower(), x["tmdb"]))
    return ud


def typer():
    return {(r["kind"], r["tmdb"]): r for r in _rows("SELECT kind, tmdb, type, kilde FROM b_reality")}


def mangler():
    T = typer()
    return [x for x in serier() if (x["kind"], x["tmdb"]) not in T]


def ramte():
    """{(kind, tmdb)} – det, fravalget rammer: serier sorteret som dating/fest eller kendis-/familiedrama. Usorterede serier rammes ikke."""
    return {k for k, r in typer().items() if r["type"] in FRAVALG_TYPER}


def skoen_kr(antal, model, kurs=ai.KURS):
    if not antal:
        return 0.0
    kald = -(-antal // BATCH)
    return ai.pris_kr(model, kald * TOK_SYSTEM + antal * TOK_IND, antal * TOK_UD, kurs)


def bruger_tekst(bid):
    linjer = []
    for i, x in enumerate(bid, 1):
        ekstra = " · ".join(p for p in (", ".join(x["lande"]), ", ".join(x["ord"])) if p)
        linjer.append(f"{i}. {x['title']} ({x['year'] or '?'})" + (f" – {ekstra}" if ekstra else ""))
    return "Sortér disse reality-serier:\n" + "\n".join(linjer)


def valider(tekst, bid):
    """{(kind, tmdb): type} for de numre, AI'en har givet et gyldigt bogstav. Afviser svaret, hvis under halvdelen kan bruges."""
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
        if 1 <= i <= len(bid) and kode in KODE:
            ud[(bid[i - 1]["kind"], bid[i - 1]["tmdb"])] = KODE[kode]
    if len(ud) * 2 < len(bid):
        raise ValueError(f"kun {len(ud)} af {len(bid)} serier fik et gyldigt bogstav")
    return ud


def gem(par, kilde="ai", model="", nu=""):
    """Gem {(kind, tmdb): type}. AI'en overskriver aldrig det, Jesper selv har valgt."""
    con = D["db"]()
    try:
        with con:
            for (kind, tmdb), typ in par.items():
                if typ not in NAVN:
                    continue
                if kilde == "ai":
                    con.execute("INSERT INTO b_reality (kind, tmdb, type, kilde, model, at) VALUES (?,?,?,?,?,?) ON CONFLICT(kind, tmdb) DO UPDATE SET "
                                "type=excluded.type, model=excluded.model, at=excluded.at WHERE b_reality.kilde='ai'", (kind, int(tmdb), typ, kilde, model, nu))
                else:
                    con.execute("INSERT OR REPLACE INTO b_reality (kind, tmdb, type, kilde, model, at) VALUES (?,?,?,?,?,?)", (kind, int(tmdb), typ, kilde, model, nu))
    finally:
        con.close()


def sorter(model, kurs=ai.KURS, hoejst=None, stop=None, puls=None, klar=None, nu=lambda: ""):
    """Sortér de serier, der mangler, i bidder af BATCH. Returnerer {sorteret, afvist, kr, tilbage, grund}."""
    alle = mangler()
    if hoejst is not None:
        alle = alle[:hoejst]
    res = {"sorteret": 0, "afvist": 0, "kr": 0.0, "tilbage": 0, "grund": ""}
    for i in range(0, len(alle), BATCH):
        if stop and stop():
            res["grund"] = "stoppet"
            break
        grund = klar() if klar else ""
        if grund:
            res["grund"] = grund
            break
        bid = alle[i:i + BATCH]
        try:
            par, kr = ai.spoerg(SYSTEM, bruger_tekst(bid), model, "reality", len(bid), lambda t, b=bid: valider(t, b), kurs)
        except ai.AIFejl as e:
            res["afvist"] += len(bid)
            if e.kode in (400, 401, 403, 404):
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


def oversigt():
    """Til Fangarr: alle reality-serier med deres type, og hvor mange der mangler."""
    T = typer()
    S = serier()
    ud = [{"kind": x["kind"], "tmdb": x["tmdb"], "title": x["title"], "year": x["year"], "type": (T.get((x["kind"], x["tmdb"])) or {}).get("type") or "",
           "rettet": (T.get((x["kind"], x["tmdb"])) or {}).get("kilde") == "jesper"} for x in S]
    tal = {key: sum(1 for x in ud if x["type"] == key) for _, key, _ in TYPER}
    return {"serier": ud, "typer": [{"key": key, "navn": navn, "antal": tal[key], "fravalg": key in FRAVALG_TYPER} for _, key, navn in TYPER],
            "mangler": sum(1 for x in ud if not x["type"]), "i_alt": len(ud)}
