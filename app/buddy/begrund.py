"""Buddy, de tre bud trin 2 (3.42.0): AI-skrevne begrundelser – her kun BLINDTESTEN, intet vises i guiden.

Besluttet af Jesper 9. dec. efter Gemini og ChatGPT:
- Fangarr finder grundene, modellen formulerer dem. Modellen får en lukket liste af grunde med numre og må ikke finde på andre.
- Neutral tone (ikke jeg-form). Højst to sætninger i den lange tekst – kun én, når der kun er én god grund.
- Påstande handler om titlen, ikke om kunden. Ingen handling sendes med (så intet kan røbes), ingen navne og ingen konto.
- Blindtest: fem dages bud i træk for kontoens profiler, skrevet af hver model. Jesper vælger uden at se, hvem der skrev hvad.
Testen skriver både en kort linje (til kortet) og en lang tekst (til titelkortet), så begge dele kan ses, før noget vælges.
"""

import datetime
import difflib
import hashlib
import json
import re

from . import bud, guide, mere, motor, profil, selvset, smag

D = {}
KORT_MAX, LANG_MAX, LANG_SAETNINGER = 110, 260, 2
TEST_DAGE, TEST_PROFILER = 5, 4
# Vendinger, der afslører maskintekst, pres eller en undskyldning for Jokeren (Gemini 9. dec.) – tjekkes efter svaret
SORTLISTE = ("byder på", "dykker ned", "dyk ned", "leverer", "fanger essensen", "i humør til", "medrivende", "perfekt match", "du vil elske", "du elsker", "et must",
             "selvom", "selv om", "normalt", "tør du", "måske", "på kanten af sædet", "rutsjebane", "point")
JEG = re.compile(r"\b(jeg|mig|min|mit|mine|vi|vores)\b", re.I)
VALG = ("a", "b", "lige", "ingen")
SVAR_NAVN = {"elsker": "Elsker den", "kan_lide": "Kan lide den"}

SYSTEM = """Du skriver korte begrundelser på dansk til tre daglige anbefalinger i en streamingguide. Systemet har allerede valgt titlerne og fundet grundene. Du formulerer dem kun.

Regler:
1. Brug KUN de grunde, der står under "grunde" for det enkelte bud. Find ikke på andre ligheder, træk, medvirkende eller handling. Du ved ikke mere om titlerne, end der står.
2. Skriv om titlen, ikke om kunden. "Samme tørre humor som i X" er rigtigt. "Du kan lide tør humor" er forkert. Kunden har kun bedømt de titler, der står som reference – gør det ikke til en smag.
3. Neutral, rolig tone som en redaktør. Skriv ikke "jeg", "vi" eller "min". Ingen udråbstegn, ingen superlativer, ingen opfordringer, intet om pris eller point.
4. Titler skrives præcis, som de står. Nævn kun buddets egen titel og dets referencer.
5. "kort": én sætning på højst 100 tegn til kortet. "lang": én eller to sætninger på højst 240 tegn i alt, som siger noget andet eller mere end "kort". Er der kun én grund, så skriv kun én sætning i "lang".
6. Jokeren er en afstikker. Sig roligt, hvad der er anderledes, og hvad forbindelsen er. Undskyld ikke, og skriv ikke "selvom", "normalt" eller "måske".
7. Undgå vendinger som "byder på", "dykker ned i", "leverer", "medrivende", "fanger essensen", "i humør til". Gentag ikke det samme ord i en sætning.
8. De tre bud må ikke have samme formulering.

Eksempler på tonen:
- "Samme mørke stemning og moralske gråzoner som MobLand."
- "Krimi i småbymiljø med roligt tempo – tæt på Broadchurch."
- "En afstikker til western, båret af fokus på dialogen og personerne."
- "Foreslås ofte til dem, der kunne lide Narcos og Ozark."
- "Højt bedømt drama i nordisk miljø. Stemningen er mørk, og tempoet er roligt, som i Broen."

Svar KUN med JSON i denne form, uden anden tekst:
{"bud": [{"rolle": "se", "kort": "...", "lang": "...", "brugt": ["g1", "g2"]}]}
"brugt" er numrene på de grunde, teksten bygger på. Der skal være ét element for hvert bud, du får."""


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
            return con.execute(sql, args).rowcount
    finally:
        con.close()


def init():
    _run("CREATE TABLE IF NOT EXISTS b_begrund_test (id INTEGER PRIMARY KEY, koersel TEXT, uid INTEGER, pid INTEGER, dag TEXT, rolle TEXT, kind TEXT, tmdb INTEGER, title TEXT, year TEXT,"
         " fast TEXT, grundlag TEXT, model TEXT, kort TEXT, lang TEXT, brugt TEXT, brud TEXT, fejl TEXT)")
    _run("CREATE TABLE IF NOT EXISTS b_begrund_dom (pid INTEGER, dag TEXT, rolle TEXT, valg TEXT, at TEXT, PRIMARY KEY (pid, dag, rolle))")


# ---------------------------------------------------------------- grundlaget: den lukkede liste af grunde

def _ord(keys, t, ix):
    """Mærkernes navne, det tydeligste først."""
    return [mere.ORD.get(k, k) for k in sorted(keys, key=lambda k: (-(t["v"][ix[k]] or 0), k))]


def grundlag(d, pid):
    """Dagens bud (fra bud.dagens) → [{rolle, navn, titel, aar, type, fast, grunde: [{id, tekst}], titler: [tilladte titler]}]. Intet om kunden ud over de bedømte referencer."""
    T = motor.titler()
    P, genrer, traek = bud._grupper()
    ix = {k: i for i, k in enumerate(P)}
    svar = selvset.svar_for(pid)
    pos = {T[k]["title"]: (k, v) for k, v in svar.items() if v in smag.VAEGT and k in T}
    ud = []
    for rolle, navn in bud.ROLLER:
        b = (d.get("bud") or {}).get(rolle)
        if not b:
            continue
        key = (b["kind"], b["tmdb"])
        t = T.get(key)
        g, tilladt = [], [b["title"]]

        def grund(tekst):
            g.append({"id": "g%d" % (len(g) + 1), "tekst": tekst})
        if rolle == "se":
            ref = pos.get(b.get("via") or "")
            if ref and t:
                rt = T[ref[0]]
                faelles = _ord((bud._staerke(t, traek, ix, mere.STAERK) & bud._staerke(rt, traek, ix, mere.STAERK)) - {"nordisk", "britisk"} |
                               (bud._staerke(t, {"nordisk", "britisk"}, ix, mere.STAERK) & bud._staerke(rt, {"nordisk", "britisk"}, ix, mere.STAERK)), t, ix)[:4]
                fg = _ord(bud._staerke(t, genrer, ix, mere.STAERK) & bud._staerke(rt, genrer, ix, mere.STAERK), t, ix)[:2]
                tilladt.append(rt["title"])
                grund("Reference: %s (kunden har bedømt den: %s)." % (rt["title"], SVAR_NAVN.get(ref[1], "positivt")))
                if faelles:
                    grund("Fælles træk for %s og %s: %s." % (b["title"], rt["title"], ", ".join(faelles)))
                if fg:
                    grund("Fælles genre: %s." % ", ".join(fg))
        elif rolle == "joker":
            if b.get("genrer"):
                grund("Genre, der er anderledes end kundens sædvanlige: %s." % mere.GENRE.get(b["genrer"][0], b["genrer"][0]))
            bro = [x for x in (b.get("bro") or [])][:3]
            if bro and t:
                grund("Træk hos %s, som går igen i titler, kunden har bedømt positivt: %s." % (b["title"], ", ".join(mere.TRAEK.get(x, x) for x in bro)))
                eks = [tt for tt, (k, _) in sorted(pos.items()) if bud._staerke(T[k], set(bro[:1]), ix, mere.STAERK)]
                eks = eks[datetime.date.fromisoformat(d["dag"]).toordinal() % len(eks):][:1] if eks else []      # skifter dag for dag, så samme titel ikke nævnes hver dag
                if eks:
                    tilladt.append(eks[0])
                    grund("En af dem med %s: %s." % (mere.TRAEK.get(bro[0], bro[0]), eks[0]))
            if b.get("bedoemmelse"):
                grund("Højt bedømt: %s af 10 hos TMDB." % str(round(float(b["bedoemmelse"]), 1)).replace(".", ","))
        else:
            ankre = [a for a in (b.get("ankre") or [])][:2]
            if ankre:
                tilladt += ankre
                grund("TMDB foreslår den til dem, der kunne lide: %s (kunden har bedømt %s positivt)." % (" og ".join(ankre), "dem" if len(ankre) > 1 else "den"))
            grund("Ligger ikke i biblioteket endnu, men kan ønskes.")
            if b.get("dansk"):
                grund("Findes med danske tekster.")
        if t and rolle != "joker":
            egne = _ord(bud._staerke(t, genrer, ix, mere.STAERK), t, ix)[:2]
            if egne and not any("genre" in x["tekst"].lower() for x in g):
                grund("Titlens genre: %s." % ", ".join(egne))
        ud.append({"rolle": rolle, "navn": navn, "kind": b["kind"], "tmdb": b["tmdb"], "titel": b["title"], "aar": str(b.get("year") or ""), "type": "serie" if b["kind"] == "tv" else "film",
                   "fast": b.get("linje") or "", "grunde": g, "titler": tilladt})
    return ud


def bruger_tekst(G):
    return "Skriv begrundelser til disse bud:\n\n" + json.dumps(
        [{"rolle": x["rolle"], "slags": x["navn"], "titel": x["titel"], "aar": x["aar"], "type": x["type"], "grunde": x["grunde"]} for x in G], ensure_ascii=False, indent=1)


# ---------------------------------------------------------------- svaret: form og regler

def parse(tekst, G):
    """Modellens svar → {rolle: {kort, lang, brugt}}. Kaster ValueError, hvis formen er forkert (så prøver ai.spoerg igen). Reglerne tjekkes bagefter af regelbrud()."""
    s = (tekst or "").strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
    try:
        j = json.loads(s[s.index("{"):s.rindex("}") + 1])
    except ValueError:
        raise ValueError("ikke JSON") from None
    ud = {}
    for x in j.get("bud") if isinstance(j, dict) and isinstance(j.get("bud"), list) else []:
        if isinstance(x, dict) and isinstance(x.get("kort"), str) and isinstance(x.get("lang"), str) and x["kort"].strip() and x["lang"].strip():
            ud[str(x.get("rolle"))] = {"kort": " ".join(x["kort"].split()), "lang": " ".join(x["lang"].split()),
                                       "brugt": [str(b) for b in x.get("brugt") or [] if isinstance(b, (str, int))][:8]}
    if set(ud) != {x["rolle"] for x in G}:
        raise ValueError("mangler et bud")
    return ud


def _saetninger(s):
    return [x for x in re.split(r"(?<=[.?!])\s+", s.strip()) if x]


def regelbrud(x, g, andre_titler=()):
    """Hvad bryder teksten? x = {kort, lang, brugt}, g = buddets grundlag, andre_titler = titler, teksten IKKE må nævne. Tom liste = ren."""
    brud = []
    begge = x["kort"] + " " + x["lang"]
    lav = begge.lower()
    if len(x["kort"]) > KORT_MAX:
        brud.append("kort er %d tegn" % len(x["kort"]))
    if len(_saetninger(x["kort"])) > 1:
        brud.append("kort er mere end én sætning")
    if len(x["lang"]) > LANG_MAX:
        brud.append("lang er %d tegn" % len(x["lang"]))
    if len(_saetninger(x["lang"])) > LANG_SAETNINGER:
        brud.append("lang er mere end to sætninger")
    if "!" in begge:
        brud.append("udråbstegn")
    if JEG.search(begge):
        brud.append("jeg-form")
    brud += ["vending: %s" % v for v in SORTLISTE if re.search(r"\b%s\b" % re.escape(v), lav)]
    brud += ["nævner en anden titel: %s" % t for t in andre_titler if len(t) >= 4 and t not in g["titler"] and re.search(r"(?<!\w)%s(?!\w)" % re.escape(t.lower()), lav)]
    ukendt = [b for b in x.get("brugt") or [] if b not in {y["id"] for y in g["grunde"]}]
    if ukendt:
        brud.append("henviser til en grund, der ikke findes: %s" % ", ".join(ukendt))
    for s in _saetninger(begge):
        ordene = [w for w in re.findall(r"[a-zæøå]{7,}", s.lower())]
        dobbelt = sorted({w for w in ordene if ordene.count(w) > 1})
        if dobbelt:
            brud.append("samme ord to gange: %s" % dobbelt[0])
            break
    if difflib.SequenceMatcher(None, x["kort"].lower(), x["lang"].lower()).ratio() >= 0.8 or x["lang"].lower().startswith(x["kort"].lower().rstrip(".")):
        brud.append("lang gentager kort")
    return brud


# ---------------------------------------------------------------- blindtesten

def test_plan(start=None):
    """[{uid, pid, navn, dag, grundlag}] – fem dages bud i træk for de profiler, der har personlige bud (kun konti med Buddy)."""
    plan, n = [], 0
    for uid, ps in sorted(profil.oversigt().items()):
        if not guide.er_til(uid):
            continue
        for p in ps:
            if n >= TEST_PROFILER:
                break
            dage = bud.forloeb(uid, p["id"], TEST_DAGE, start)
            if not dage or dage[0].get("tilstand") != "personlig":
                continue
            n += 1
            for d in dage:
                G = grundlag(d, p["id"])
                if G:
                    plan.append({"uid": uid, "pid": p["id"], "navn": p["navn"], "dag": d["dag"], "grundlag": G})
    return plan


def ny_koersel():
    _run("DELETE FROM b_begrund_test")
    _run("DELETE FROM b_begrund_dom")
    return datetime.datetime.now().isoformat(timespec="seconds")


def gem(koersel, p, model, svar, fejl=""):
    """Læg én models svar for én profil og dag i testtabellen – med de regelbrud, kontrollen fandt."""
    T, sv = motor.titler(), selvset.svar_for(p["pid"])
    alle = [t for g in p["grundlag"] for t in g["titler"]] + [T[k]["title"] for k, v in sv.items() if v in smag.VAEGT and k in T]
    for g in p["grundlag"]:
        x = (svar or {}).get(g["rolle"])
        brud = regelbrud(x, g, alle) if x else []
        _run("INSERT INTO b_begrund_test (koersel, uid, pid, dag, rolle, kind, tmdb, title, year, fast, grundlag, model, kort, lang, brugt, brud, fejl) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
             (koersel, p["uid"], p["pid"], p["dag"], g["rolle"], g["kind"], g["tmdb"], g["titel"], g["aar"], g["fast"], json.dumps(g["grunde"], ensure_ascii=False), model,
              x["kort"] if x else None, x["lang"] if x else None, json.dumps(x["brugt"]) if x else None, json.dumps(brud, ensure_ascii=False), "" if x else (fejl or "intet svar")[:200]))


def _ab(koersel, pid, dag, rolle, modeller):
    """Hvilken model er A, og hvilken er B? Fast for parret, men uden mønster – så den samme model ikke altid står først."""
    h = hashlib.sha256(("%s|%s|%s|%s" % (koersel, pid, dag, rolle)).encode()).digest()[0]
    m = sorted(modeller)
    return (m[0], m[1]) if h % 2 == 0 else (m[1], m[0])


def doem(pid, dag, rolle, valg):
    if valg not in VALG:
        raise ValueError("ukendt valg")
    _run("INSERT INTO b_begrund_dom (pid, dag, rolle, valg, at) VALUES (?,?,?,?,?) ON CONFLICT(pid, dag, rolle) DO UPDATE SET valg=excluded.valg, at=excluded.at",
         (int(pid), str(dag)[:10], str(rolle)[:10], valg, datetime.datetime.now().isoformat(timespec="seconds")))


def resultat(vis=False):
    """Parrene til blindtesten. vis=False: kun A og B. vis=True: også hvilken model der skrev hvad, regelbruddene og optællingen."""
    rk = _rows("SELECT * FROM b_begrund_test ORDER BY pid, dag, CASE rolle WHEN 'se' THEN 0 WHEN 'oensk' THEN 1 ELSE 2 END, model")
    if not rk:
        return {"par": [], "koersel": ""}
    navne = {p["id"]: p["navn"] for ps in profil.oversigt().values() for p in ps}
    dom = {(r["pid"], r["dag"], r["rolle"]): r["valg"] for r in _rows("SELECT * FROM b_begrund_dom")}
    modeller = sorted({r["model"] for r in rk})
    grupper = {}
    for r in rk:
        grupper.setdefault((r["pid"], r["dag"], r["rolle"]), {})[r["model"]] = r
    ROL = dict(bud.ROLLER)
    par, tal = [], {m: 0 for m in modeller}
    tal.update(lige=0, ingen=0)
    brud_tal = {m: 0 for m in modeller}
    for (pid, dag, rolle), ms in grupper.items():
        r0 = next(iter(ms.values()))
        for m, r in ms.items():
            brud_tal[m] += 1 if json.loads(r["brud"] or "[]") else 0
        x = {"pid": pid, "profil": navne.get(pid, "?"), "dag": dag, "rolle": rolle, "rolle_navn": ROL.get(rolle, rolle), "title": r0["title"], "year": r0["year"], "type": r0["kind"],
             "fast": r0["fast"], "grunde": [g["tekst"] for g in json.loads(r0["grundlag"] or "[]")], "dom": dom.get((pid, dag, rolle), "")}
        if len(modeller) == 2 and len(ms) == 2 and all(r["kort"] for r in ms.values()):
            a, b = _ab(r0["koersel"], pid, dag, rolle, modeller)
            for bog, m in (("a", a), ("b", b)):
                x[bog] = {"kort": ms[m]["kort"], "lang": ms[m]["lang"]}
                if vis:
                    x[bog].update(model=m, brud=json.loads(ms[m]["brud"] or "[]"))
            v = x["dom"]
            if v in ("a", "b"):
                tal[a if v == "a" else b] += 1
            elif v in ("lige", "ingen"):
                tal[v] += 1
        else:
            x["mangler"] = "; ".join("%s: %s" % (m, r["fejl"] or "ok") for m, r in sorted(ms.items())) or "kun én model svarede"
        par.append(x)
    ud = {"par": par, "koersel": rk[0]["koersel"], "bedoemt": sum(1 for x in par if x["dom"]), "kan_bedoemmes": sum(1 for x in par if "a" in x)}
    if vis:
        ud["tal"], ud["brud"], ud["modeller"] = tal, brud_tal, modeller
    return ud
