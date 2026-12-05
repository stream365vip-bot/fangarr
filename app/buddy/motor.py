"""Buddys motor (trin A, Fangarr 3.19.0): én fælles beregning, som alle Buddys funktioner skal bruge.

Trin A bruger kun ligheden mellem to titler ("Ligner" under Guide › Buddy › Titler, kun for Jesper), så det kan ses på rigtige titler,
om mærkerne holder, og hvilken regnemetode og hvilke vægte der giver de bedste forslag. Ingen AI, ingen udgift, intet i guiden.

- En titels værdi på et punkt: TMDB's værdi går forud, ellers AI'ens (samme regel som på titelsiden).
- "Ved ikke" (None) springes over. Ligheden ganges med dækningen: hvor stor en del af vægten der kunne sammenlignes.
- Grænserne (Grafisk vold osv.) tæller ikke i ligheden – de er krav. Familievenlig tæller med som smag (under Stemning).
- Film/serie er et krav, ikke et lighedspunkt.
- Hver gruppes vægt deles ligeligt mellem gruppens punkter, så en gruppe med mange punkter ikke fylder mere.
"""
import json
import math

from . import katalog

D = {}
MOTOR_VERSION = 1
METODER = [
    {"key": "overlap", "navn": "Overlap", "tekst": "Hvor meget de to titler har til fælles af det, de tilsammen har. Fælles nuller giver ingen bonus."},
    {"key": "afstand_uden_nul", "navn": "Afstand uden fælles nuller", "tekst": "Hvor tæt de ligger på hvert punkt – men kun punkter, hvor mindst én af dem har en værdi."},
    {"key": "faelles", "navn": "Fælles træk", "tekst": "Hvor meget de to titler har de samme stærke træk (cosinus)."},
    {"key": "afstand", "navn": "Afstand på alle punkter", "tekst": "Hvor tæt de ligger på alle punkter, også dem hvor begge står på 0. Med som reference."},
]
GRUPPER = [("stemning", "Stemning og tone"), ("tempo", "Tempo og oplevelse"), ("genrer", "Genrer"), ("miljo", "Miljø og tid"), ("form", "Form og sprog")]
STD = {"metode": "overlap", "vaegte": {"stemning": 30, "tempo": 30, "genrer": 20, "miljo": 15, "form": 5}}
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
    return {"metode": m, "vaegte": vg, "valgt": bool(v.get("valgt")), "valgt_at": v.get("valgt_at") or ""}


def gem_indst(metode, vaegte, nu=""):
    cur = _ren(metode, vaegte)
    D["kv_set"]("buddy_motor", json.dumps({**cur, "valgt": True, "valgt_at": nu, "version": MOTOR_VERSION}))
    return indst()


def _ren(metode, vaegte):
    s = indst()
    m = metode if metode in [x["key"] for x in METODER] else s["metode"]
    vg = dict(s["vaegte"])
    for g, _ in GRUPPER:
        if isinstance(vaegte, dict) and g in vaegte:
            try:
                vg[g] = max(0.0, min(100.0, float(str(vaegte[g]).replace(",", "."))))
            except (TypeError, ValueError):
                pass
    return {"metode": m, "vaegte": vg}


# ---------------------------------------------------------------- titlerne i hukommelsen

_C = {"stempel": None, "T": {}}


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
                                     "afsluttet": (f.get("serie_status") or "") in ("Ended", "Canceled"), "graenser": {k: am.get(k) for k in SPAER}}
    _C.update(stempel=stempel, T=T)
    return T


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


def ligner(kind, tmdb, metode=None, vaegte=None, begge=False, lavt=False, n=10):
    """De n titler, der ligner mest. Returnerer None, hvis titlen ikke findes eller mangler fakta."""
    T = titler()
    kilde = T.get((kind, tmdb))
    if not kilde:
        return None
    S = _ren(metode, vaegte)
    w = _vaegt_pr_punkt(S["vaegte"])
    krav = {"kind": None if begge else kind, "udeluk": {(kind, tmdb)}}
    ud = []
    for t in T.values():
        if not krav_ok(t, krav):
            continue
        if kilde["maerket"] and not t["maerket"]:                 # en mærket titel sammenlignes kun med mærkede
            continue
        if not lavt and t["kendskab"] is not None and t["kendskab"] < LAVT:
            continue
        sim, daek = lighed(kilde["v"], t["v"], w, S["metode"])
        ud.append((sim * daek, sim, daek, t))
    ud.sort(key=lambda z: (-z[0], z[3]["title"].lower()))
    res = []
    for score, sim, daek, t in ud[:max(1, min(50, n))]:
        f, d = _forklar(kilde["v"], t["v"], w)
        res.append({"kind": t["kind"], "tmdb": t["tmdb"], "title": t["title"], "year": t["year"], "score": round(100 * score), "lighed": round(100 * sim),
                    "daekning": round(100 * daek), "kendskab": t["kendskab"], "faelles": f, "forskel": d})
    return {"metode": S["metode"], "vaegte": S["vaegte"], "kilde": {"maerket": kilde["maerket"], "kendskab": kilde["kendskab"]},
            "sammenlignet": len(ud), "titler": res}
