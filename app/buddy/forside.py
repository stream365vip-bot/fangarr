"""Buddy – trin C1e, første del (Fangarr 3.33.0): de personlige hylder på guidens forside. Kun for konti med Buddy – alle andre ser forsiden som før.

Regler (Jesper, 5.–6. dec. 2026 – claude/buddy-trin-c-byggeplan.md):
- Hylderne bygges på DEN ENKELTE PROFILS svar – aldrig på hele kontoens historik, som blander husstanden.
- "Rammer din smag": den måde, Jesper har valgt i Fangarr › Guide › Buddy › Smag ("Lidt af det hele"). Er ingen måde valgt, eller har profilen
  under tre positive svar, vises hylden ikke.
- "Fordi du kunne lide [titel]" (bedømt positivt) / "Mere som [titel]" (kun bekræftet set): motorens forslag ud fra én titel – de samme som på
  titelkortet. Højst tre rækker, mindst fire forslag i hver, og titlerne skifter fra dag til dag. En titel står kun i én af Buddys hylder.
- Profiler uden nok svar og "Hele familien" får neutrale hylder: kendte film og serier uden tydelig vold, uhygge eller sex. Det er IKKE en børnesikring.
- Titler, profilen selv har set eller sagt nej til, og profilens fravalg vises aldrig i Buddys hylder.
- For konti med Buddy skjules de gamle hylder, som ikke bygger på profilen: Nyt på Stream365, MDBList-hylderne (tjenesterne), den gamle
  "Fordi du så …", skuespiller-hylden og Klassikere. "Kan ønskes", "Gør serien færdig", "Gør din filmserie færdig" og håndplukkede hylder bliver.
- Går noget galt i Buddy, får kontoen forsiden, som den var – aldrig en tom forside.
- Kunden ser aldrig tal, mærker eller nøgleord. "Minder om [titel]" på kortet nævner kun en titel, profilen selv har bedømt.
"""
import datetime
import random
import threading
import time

from . import guide, mere, motor, profil, selvset, smag

D = {}
SKJUL = ("plex_nyt", "mdblist", "forslag_plex", "actor", "klassik")     # hyldekilder, der skjules for konti med Buddy
FORDI_RAEKKER, FORDI_MIN = 3, 4          # højst tre rækker pr. titel – og mindst fire forslag, ellers ingen række
SMAG_MIN = 4                             # "Rammer din smag" vises først ved så mange forslag
NEUTRAL_FELT, NEUTRAL_ANTAL, NEUTRAL_GRAENSE = 200, 20, 0.6     # de 200 mest kendte, 20 tilfældige pr. dag, uden vold/uhygge/sex på mindst 0,6
HUSK = 900                               # sekunder, en profils "Rammer din smag" huskes (uændrede svar)
STANDARD = "blandet"
_C, _L = {}, threading.Lock()


def _kort(kind, tmdb, titel, aar, plakat, sub=""):
    c = {"type": kind, "id": int(tmdb), "title": titel, "year": aar, "poster": plakat, "badge": "SE NU"}
    if sub:
        c["sub"] = sub
    return c


def _hylde(nr, gruppe, navn, titel, items, ikon="stjerne"):
    return {"id": "b:" + nr, "shelf": "b-" + gruppe, "title": titel, "name": navn, "view": "row", "head": "text", "icon": ikon, "items": items, "buddy": True}


def _laeselige(par):
    """{(kind, tmdb): (titel, år)} for de titler, der ligger i Plex og har en titel, en dansk kunde kan læse."""
    ud = {}
    for p, (titel, aar, fakta) in mere._fakta(par).items():
        t = mere.laeselig(titel, fakta)
        if t:
            ud[p] = (t, aar or "")
    return ud


def _smag(pid, svar, fravalg, form):
    """Profilens "Rammer din smag" – [(kind, tmdb, via)] – husket i et kvarter, så længe svarene er de samme. [] hvis ingen måde er valgt eller for få svar."""
    metode = smag.indst()["metode"]
    if not metode:
        return []
    motor.titler()
    noegle = (metode, motor._C.get("stempel"), frozenset(svar.items()), tuple(sorted(fravalg)), form)
    with _L:
        hit = _C.get(pid)
        if hit and hit[1] == noegle and time.time() - hit[0] < HUSK:
            return hit[2]
    r = smag.regn(svar, fravalg, form)
    ud = [(x["kind"], x["tmdb"], x.get("via") or (x["fra"][0]["titel"] if x["fra"] else "")) for x in (r["metoder"].get(metode) or [])] if not r["grund"] else []
    with _L:
        _C[pid] = (time.time(), noegle, ud)
    return ud


def _personlige(uid, pid, dag):
    """Hylderne til en personlig profil: (hylder, har "Rammer din smag", titler der er brugt)."""
    svar = selvset.svar_for(pid)
    q = selvset.spoergsmaal(uid, pid)
    fravalg = set(q["fravalg"])
    T = motor.titler()
    FK = selvset.fravalg_kort() if fravalg else {}
    ude = {k for k, v in svar.items() if v in smag.VAEGT or v == "ikke_for_mig"}
    ud, brugt = [], set()
    liste = _smag(pid, svar, fravalg, q["form"] or "begge")
    if liste:
        L = _laeselige([(k, m) for k, m, _ in liste])
        P = mere._plakater([p for p in L])
        items = [_kort(k, m, L[(k, m)][0], L[(k, m)][1], P.get((k, m), ""), ("Minder om " + via) if via else "") for k, m, via in liste if (k, m) in L]
        if len(items) >= SMAG_MIN:
            ud.append(_hylde("smag", "smag", "Rammer din smag", "Rammer din smag", items))
            brugt |= {(x["type"], x["id"]) for x in items}
    har_smag = bool(ud)
    # én række pr. titel: to af dem, profilen elsker, og én af de andre – i en rækkefølge, der skifter fra dag til dag
    rnd = random.Random("%s:%s" % (dag, pid))
    grupper = [[k for k, v in sorted(svar.items()) if v == "elsker" and k in T], [k for k, v in sorted(svar.items()) if v in smag.VAEGT and v != "elsker" and k in T]]
    for g in grupper:
        rnd.shuffle(g)
    koe = grupper[0][:2] + grupper[1][:1] + grupper[0][2:] + grupper[1][1:]
    navne = _laeselige(koe)
    raekker = 0
    for k in koe:
        if raekker >= FORDI_RAEKKER:
            break
        if k not in navne:
            continue
        r = mere._husket(k[0], k[1])
        if not r:
            continue
        items = [_kort(z["type"], z["id"], z["title"], z["year"], z.get("poster", ""), z.get("grund") or "") for z in r["titler"]
                 if (z["type"], z["id"]) not in ude and (z["type"], z["id"]) not in brugt and not (fravalg and FK.get((z["type"], z["id"]), set()) & fravalg)]
        if len(items) < FORDI_MIN:
            continue
        titel = ("Fordi du kunne lide %s" if svar[k] in ("elsker", "kan_lide") else "Mere som %s") % navne[k][0]
        ud.append(_hylde("fordi:%s:%d" % k, "fordi", "Fordi du kunne lide …", titel, items, "hjerte"))
        brugt |= {(x["type"], x["id"]) for x in items}
        raekker += 1
    return ud, har_smag, brugt


def _neutrale(uid, dag, sete=(), brugt=()):
    """"Film, du kan se nu" og "Serier, du kan se nu": kendte titler uden tydelig vold, uhygge eller sex – 20 tilfældige pr. dag."""
    T = motor.titler()
    ud = []
    for kind, navn, ikon in (("movie", "Film, du kan se nu", "film"), ("tv", "Serier, du kan se nu", "tv")):
        felt, samlinger = [], set()
        for t in sorted((t for t in T.values() if t["kind"] == kind and t["maerket"]), key=lambda t: (-t["stemmer"], t["tmdb"])):
            if len(felt) >= NEUTRAL_FELT:
                break
            k = (t["kind"], t["tmdb"])
            if k in sete or k in brugt or any(((t.get("graenser") or {}).get(g) or 0) >= NEUTRAL_GRAENSE for g in ("vold", "uhygge", "sex")) or (t["samling"] and t["samling"] in samlinger):
                continue
            felt.append(k)
            if t["samling"]:
                samlinger.add(t["samling"])
        random.Random("%s:%s:%s" % (dag, uid, kind)).shuffle(felt)
        L = _laeselige(felt[:NEUTRAL_ANTAL * 2])
        valgt = [k for k in felt[:NEUTRAL_ANTAL * 2] if k in L][:NEUTRAL_ANTAL]
        PL = mere._plakater(valgt)
        if len(valgt) >= FORDI_MIN:
            ud.append(_hylde("nu:" + kind, "nu-" + kind, navn, navn, [_kort(k[0], k[1], L[k][0], L[k][1], PL.get(k, "")) for k in valgt], ikon))
    return ud


def for_guiden(uid, pid, svar, kilder, sete=None, dag=None):
    """Forsidens hylder for en konto med Buddy: svar = det, hylder.for_guide gav ({"shelves": [...]}), kilder = {hylde-id: kilde}.
    Uden Buddy, uden valgt profil eller ved fejl returneres svar uændret."""
    try:
        if pid is None or not guide.er_til(uid) or not profil.findes(uid, pid):
            return svar
        pid = int(pid)
        dag = dag or datetime.date.today().isoformat()
        behold = [r for r in svar.get("shelves") or [] if kilder.get(r.get("shelf")) not in SKJUL]
        nye, har_smag, brugt = _personlige(int(uid), pid, dag) if pid else ([], False, set())
        if not har_smag:
            # "Hele familien": det, kontoen har set, kommer ikke med. En personlig profil: kun det, profilen selv har svaret på
            ude = {k for k, v in selvset.svar_for(pid).items() if v in smag.VAEGT or v == "ikke_for_mig"} if pid else set(sete(uid) or ()) if sete else set()
            nye += _neutrale(uid, dag, ude, brugt)
        return {**svar, "shelves": nye + behold, "buddy": True}
    except Exception as e:
        if D.get("log"):
            D["log"].warning("Buddy: forsidens hylder kunne ikke bygges (%s)", e.__class__.__name__)
        return svar
