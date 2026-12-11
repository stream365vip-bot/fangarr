"""Buddy – trin C1e og siden Nyt (Fangarr 3.33.0–3.36.0): de personlige hylder på guidens forside. Kun for konti med Buddy – alle andre ser forsiden som før.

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
- 3.34.0: "Nyt, som passer til dig": det, der er kommet i Plex de seneste 30 dage, og som passer til profilen – bedste match først. Vises den,
  skjules "Nyt på Stream365"; ellers bliver "Nyt på Stream365" stående, så ingen mister overblikket over nyt.
- 3.34.0: "Kan ønskes – fordi du så [titel]" vises kun for en personlig profil, når profilen selv har bekræftet titlen. "Hele familien" ser dem alle.
- 3.34.0: hver af Buddys hylder måles for sig og pr. profil (vist, åbnet, åbnet i Plex, lagt på watchlisten) – som "Mere som denne".
- 3.34.0: de tre første forslag vises på opstartens slutskærm – kun når de er gode nok.
- 3.35.0 (Jesper 6. dec.): "Nyt, som passer til dig" ser 90 dage tilbage (kravet er stadig fire titler). "Gør serien færdig" og
  "Gør din filmserie færdig" vises ikke for konti med Buddy – de bygger på hele kontoens historik.
- 3.36.0 (Jesper 6. dec., vej A): siden "Nyt". "Nyt på Stream365" og tjenesternes hylder (MDBList) står ikke længere på forsiden for konti
  med Buddy – de sendes med for sig ("nyt") og vises på deres egen side i guiden. Forsiden får et kort med, hvor mange der er nye i denne uge.
  "Nyt, som passer til dig" bliver på forsiden.
- Går noget galt i Buddy, får kontoen forsiden, som den var – aldrig en tom forside.
- Kunden ser aldrig tal, mærker eller nøgleord. "Minder om [titel]" på kortet nævner kun en titel, profilen selv har bedømt.
"""
import datetime
import random
import threading
import time

from . import guide, mere, motor, profil, selvset, smag

D = {}
SKJUL = ("forslag_plex", "actor", "klassik", "serie", "fs")
NYT_SIDE = ("plex_nyt", "mdblist")       # 3.36.0: disse hylder flytter til siden "Nyt"
NYT_UGE = 7                              # "nye i denne uge"     # hyldekilder, der skjules for konti med Buddy ("plex_nyt" kun, når profilen har sin egen)
NYT_DAGE, NYT_MIN, NYT_ANTAL, NYT_HUSK = 90, 60.0, 15, 3 * 3600   # "Nyt, som passer til dig": 90 dage, lighed mindst 60, højst 15 – Plex spørges højst hver 3. time
NYT_HENT = 400                           # så mange af de nyeste hentes pr. bibliotek i Plex
FOERSTE_ANTAL, FOERSTE_MIN = 3, 70      # slutskærmen: tre forslag, og kun når alle tre ligner mindst 70
FORDI_RAEKKER, FORDI_MIN = 3, 4          # højst tre rækker pr. titel – og mindst fire forslag, ellers ingen række
SMAG_MIN = 4                             # "Rammer din smag" vises først ved så mange forslag
NEUTRAL_FELT, NEUTRAL_ANTAL, NEUTRAL_GRAENSE = 200, 20, 0.6     # de 200 mest kendte, 20 tilfældige pr. dag, uden vold/uhygge/sex på mindst 0,6
HUSK = 6 * 3600                          # sekunder, en profils smag huskes, så længe bedømmelserne er de samme (3.40.0: 6 timer – før et kvarter, og
                                         # første visning efter en pause tog 5 sekunder, målt 9. dec.). Ændres kataloget eller svarene, regnes der om med det samme
STANDARD = "blandet"
_C, _L = {}, threading.Lock()
_NYT = {"at": 0.0, "par": []}


def _kort(kind, tmdb, titel, aar, plakat, sub=""):
    c = {"type": kind, "id": int(tmdb), "title": titel, "year": aar, "poster": plakat, "badge": "SE NU"}
    if sub:
        c["sub"] = sub
    return c


def _hylde(nr, gruppe, navn, titel, items, ikon="stjerne", maal=None):
    """maal = (uid, pid, sted, anker eller None): hylden får et listenummer til målingen."""
    h = {"id": "b:" + nr, "shelf": "b-" + gruppe, "title": titel, "name": navn, "view": "row", "head": "text", "icon": ikon, "items": items, "buddy": True}
    if maal:
        try:
            h["liste"] = guide.ny_liste(maal[0], maal[2], [(x["type"], x["id"]) for x in items], anker=maal[3], motor=motor.MOTOR_VERSION, pid=maal[1])
        except Exception:
            h["liste"] = 0
    return h


def _norm(t):
    """Titel til sammenligning: små bogstaver, uden "(2012)" til sidst og uden tegn."""
    import re
    return re.sub(r"[^a-z0-9æøåäöü]+", " ", re.sub(r"\s*\(\d{4}\)\s*$", "", str(t or "").lower())).strip()


def _nyt_i_plex(hent):
    """[(kind, tmdb)] – det nyeste i Plex, nyeste først. Huskes i tre timer; svarer Plex ikke, bruges det gamle svar (eller intet)."""
    if not hent:
        return []
    with _L:
        if time.time() - _NYT["at"] < NYT_HUSK:
            return _NYT["par"]
    try:
        par = [(x[0], int(x[1])) for x in hent() or [] if x[0] in ("movie", "tv")]
    except Exception:
        par = None
    with _L:
        if par is not None:
            _NYT.update(at=time.time(), par=par)
        else:
            _NYT["at"] = time.time() - NYT_HUSK + 300      # Plex svarede ikke: prøv igen om fem minutter – ikke ved hver visning
        return _NYT["par"]


def _laeselige(par):
    """{(kind, tmdb): (titel, år)} for de titler, der ligger i Plex og har en titel, en dansk kunde kan læse."""
    ud = {}
    for p, (titel, aar, fakta) in mere._fakta(par).items():
        t = mere.laeselig(titel, fakta)
        if t:
            ud[p] = (t, aar or "")
    return ud


def _smag(pid, svar, fravalg, form):
    """Profilens smag, husket i et kvarter, så længe svarene er de samme: ([(kind, tmdb, via, point)] til "Rammer din smag",
    {(kind, tmdb): (point, via)} for hele kataloget). ([], {}) hvis ingen måde er valgt eller for få svar."""
    metode = smag.indst()["metode"]
    if not metode:
        return [], {}
    motor.titler()
    # 3.40.0: kun de svar, der tæller i smagen, er med i nøglen. "Har set den" (og Ikke set) ændrer ikke smagen – før regnede hvert tryk det hele om.
    # Det, profilen har set siden, sorteres fra i _personlige.
    noegle = (metode, motor._C.get("stempel"), frozenset((k, v) for k, v in svar.items() if v in smag.VAEGT or v == "ikke_for_mig"), tuple(sorted(fravalg)), form)
    with _L:
        hit = _C.get(pid)
        if hit and hit[1] == noegle and time.time() - hit[0] < HUSK:
            return hit[2]
    r = smag.regn(svar, fravalg, form, med_alle=True)
    if r["grund"]:
        ud = ([], {})
    else:
        ud = ([(x["kind"], x["tmdb"], x.get("via") or (x["fra"][0]["titel"] if x["fra"] else ""), x["score"]) for x in (r["metoder"].get(metode) or [])], r.get("alle") or {})
    with _L:
        _C[pid] = (time.time(), noegle, ud)
    return ud


VARM = {}


def varm_tal():
    """Til loggen: "9,4 s · 28 + 30 forslag · måden blandet · 7621 titler · 616 nye i Plex"."""
    if not VARM:
        return ""
    return "%s s · %s forslag · måden %s · %d titler%s" % (("%.1f" % VARM.get("sek", 0)).replace(".", ","), " + ".join(str(x) for x in VARM.get("forslag") or []) or "0",
                                                         VARM.get("metode") or "ikke valgt", VARM.get("titler") or 0,
                                                         "" if VARM.get("nyt") is None else (" · %d nye i Plex" % VARM["nyt"] if VARM["nyt"] >= 0 else " · Plex svarede ikke"))


def varm_op(dage=14, pause=1.0, stop=None):
    """3.40.1: regn smagen ud i baggrunden for de profiler, der har brugt guiden de seneste dage – lige efter en genstart og efter natjobbet.
    Ellers ventede den første, der åbnede forsiden, 4–5 sekunder (målt 9. dec.). Én profil ad gangen med en pause imellem, så siderne ikke bliver langsomme imens.
    Der gemmes intet og måles intet – kun hukommelsen fyldes. Returnerer antallet af profiler.
    3.40.3: varm_tal() fortæller bagefter, hvor lang tid det tog, og hvor mange forslag hver profil fik – første udgave meldte "2 profiler" på
    0,03 sekunder på feeder, og forsiden var lige langsom bagefter, uden at loggen kunne vise hvorfor. Listen over nyt i Plex hentes også."""
    fra = (datetime.datetime.now() - datetime.timedelta(days=dage)).isoformat(timespec="seconds")
    con = D["db"]()
    try:
        par = [(r[0], r[1]) for r in con.execute("SELECT DISTINCT uid, pid FROM b_liste WHERE pid IS NOT NULL AND pid>0 AND at>=?", (fra,)).fetchall()]
    finally:
        con.close()
    n = 0
    VARM.update(sek=0.0, forslag=[], nyt=None, metode=smag.indst()["metode"] or "", titler=len(motor.titler()))
    t0 = time.time()
    if D.get("plex_nyt"):
        try:
            VARM["nyt"] = len(_nyt_i_plex(D["plex_nyt"]))
        except Exception:
            VARM["nyt"] = -1
    for uid, pid in par:
        if stop and stop():
            break
        try:
            if not guide.er_til(uid) or not profil.findes(uid, pid):
                continue
            q = selvset.spoergsmaal(uid, pid)
            liste, _ = _smag(pid, selvset.svar_for(pid), set(q["fravalg"]), q["form"] or "begge")
            VARM["forslag"].append(len(liste))
            VARM["sek"] = time.time() - t0
            n += 1
        except Exception as e:
            if D.get("log"):
                D["log"].warning("Buddy: smagen kunne ikke regnes ud på forhånd (%s)", e.__class__.__name__)
        time.sleep(pause)
    return n


def _paa_skift(par):
    """3.35.1: [(titel, den af profilens titler den ligner mest)] i bedste-match-rækkefølge → titlerne på skift mellem profilens titler, så én smag
    ikke fylder hele rækken (på Jespers profil byggede 8 af de 10 bedste nye på samme dokumentarserie). Intet falder fra – kun rækkefølgen ændres."""
    grupper = {}
    for k, via in par:
        grupper.setdefault(via, []).append(k)
    ud, lister = [], list(grupper.values())          # grupperne står i den rækkefølge, deres bedste titel kom
    i = 0
    while any(i < len(g) for g in lister):
        ud += [g[i] for g in lister if i < len(g)]
        i += 1
    return ud


def _personlige(uid, pid, dag, nyt=None):
    """Hylderne til en personlig profil: (hylder, har "Rammer din smag", titler der er brugt, har "Nyt, som passer til dig")."""
    svar = selvset.svar_for(pid)
    q = selvset.spoergsmaal(uid, pid)
    fravalg = set(q["fravalg"])
    T = motor.titler()
    FK = selvset.fravalg_kort() if fravalg else {}
    ude = {k for k, v in svar.items() if v in smag.VAEGT or v in ("ikke_for_mig", "set")}
    ud, brugt = [], set()
    liste, alle = _smag(pid, svar, fravalg, q["form"] or "begge")
    if liste:
        L = _laeselige([(k, m) for k, m, _, _ in liste])
        P = mere._plakater([p for p in L])
        items = [_kort(k, m, L[(k, m)][0], L[(k, m)][1], P.get((k, m), ""), ("Minder om " + via) if via else "") for k, m, via, _ in liste if (k, m) in L and (k, m) not in ude]
        if len(items) >= SMAG_MIN:
            ud.append(_hylde("smag", "smag", "Rammer din smag", "Rammer din smag", items, maal=(uid, pid, "smag", None)))
            brugt |= {(x["type"], x["id"]) for x in items}
    har_smag = bool(ud)
    har_nyt = False
    if har_smag:      # det nye i Plex, der passer til profilen – bedste match først
        kand = sorted(((alle[k][0], n, k) for n, k in enumerate(dict.fromkeys(_nyt_i_plex(nyt))) if k in alle and k not in brugt and k not in ude and alle[k][0] >= NYT_MIN), key=lambda x: (-round(x[0]), x[1]))
        par = _paa_skift([(k, alle[k][1]) for _, _, k in kand])[:NYT_ANTAL * 2]
        L = _laeselige(par)
        par = [k for k in par if k in L][:NYT_ANTAL]
        if len(par) >= FORDI_MIN:
            P = mere._plakater(par)
            items = [_kort(k[0], k[1], L[k][0], L[k][1], P.get(k, ""), ("Minder om " + alle[k][1]) if alle[k][1] else "") for k in par]
            ud.append(_hylde("nyt", "nyt", "Nyt, som passer til dig", "Nyt, som passer til dig", items, "lyn", maal=(uid, pid, "nytdig", None)))
            brugt |= set(par)
            har_nyt = True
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
        ud.append(_hylde("fordi:%s:%d" % k, "fordi", "Fordi du kunne lide …", titel, items, "hjerte", maal=(uid, pid, "hylde", k)))
        brugt |= {(x["type"], x["id"]) for x in items}
        raekker += 1
    return ud, har_smag, brugt, har_nyt


def nyt_status(uid, pid, hent):
    """Til Fangarr › Smag: hvorfor profilen får – eller ikke får – "Nyt, som passer til dig". Tal og titler; vises aldrig for kunder."""
    try:
        uid, pid = int(uid), int(pid)
        par = list(dict.fromkeys(_nyt_i_plex(hent)))
        T = motor.titler()
        svar = selvset.svar_for(pid)
        q = selvset.spoergsmaal(uid, pid)
        liste, alle = _smag(pid, svar, set(q["fravalg"]), q["form"] or "begge")
        i_smag = {(k, m) for k, m, _, _ in liste}
        kan = [k for k in par if k in alle]
        passer = [k for k in kan if alle[k][0] >= NYT_MIN and k not in i_smag]
        top = sorted(kan, key=lambda k: -alle[k][0])[:10]
        return {"dage": NYT_DAGE, "graense": NYT_MIN, "krav": FORDI_MIN, "hentet": bool(_NYT["at"]), "plex": len(par), "i_katalog": sum(1 for k in par if k in T),
                "maerket": sum(1 for k in par if k in T and T[k]["maerket"]), "kan": len(kan), "passer": len(passer), "i_smag": sum(1 for k in kan if k in i_smag and alle[k][0] >= NYT_MIN),
                "har_smag": bool(liste), "vises": bool(liste) and len(passer) >= FORDI_MIN,
                "top": [{"title": T[k]["title"], "year": T[k]["year"], "kind": k[0], "point": round(alle[k][0]), "via": alle[k][1], "i_smag": k in i_smag} for k in top]}
    except Exception as e:
        return {"fejl": e.__class__.__name__}


def _egne_titler(pid):
    """De titler, profilen selv har bekræftet at have set – i en form, der kan sammenlignes med "fordi du så [titel]"."""
    par = list(selvset.bekraeftet(pid))
    T = motor.titler()
    ud = {_norm(T[k]["title"]) for k in par if k in T}
    for titel, _, fakta in mere._fakta(par).values():
        ud |= {_norm(titel), _norm((fakta or {}).get("titel")), _norm((fakta or {}).get("original"))}
    return ud - {""}


def _er_profilens(r, egne):
    """Er rækken "… fordi du så [titel]" bygget på en titel, profilen selv har bekræftet? Rækker uden titel i navnet beholdes."""
    navn, titel = str(r.get("name") or ""), str(r.get("title") or "")
    if "…" not in navn:
        return True
    foer, _, efter = navn.partition("…")
    if not titel.startswith(foer) or (efter and not titel.endswith(efter)):
        return True
    return _norm(titel[len(foer):len(titel) - len(efter) if efter else len(titel)]) in egne


def foerste(uid, pid):
    """De tre første forslag til opstartens slutskærm: {"items": [...], "liste": nr} – eller None, når de ikke er gode nok."""
    try:
        if not guide.er_til(uid) or not profil.findes(uid, pid) or not int(pid):
            return None
        uid, pid = int(uid), int(pid)
        q = selvset.spoergsmaal(uid, pid)
        liste, _ = _smag(pid, selvset.svar_for(pid), set(q["fravalg"]), q["form"] or "begge")
        top = [x for x in liste[:FOERSTE_ANTAL] if x[3] >= FOERSTE_MIN]
        L = _laeselige([(k, m) for k, m, _, _ in top])
        if len(top) < FOERSTE_ANTAL or len(L) < FOERSTE_ANTAL:
            return None
        P = mere._plakater(list(L))
        items = [_kort(k, m, L[(k, m)][0], L[(k, m)][1], P.get((k, m), ""), ("Minder om " + via) if via else "") for k, m, via, _ in top]
        return {"items": items, "liste": guide.ny_liste(uid, "start", [(x["type"], x["id"]) for x in items], motor=motor.MOTOR_VERSION, pid=pid)}
    except Exception as e:
        if D.get("log"):
            D["log"].warning("Buddy: de første forslag kunne ikke bygges (%s)", e.__class__.__name__)
        return None


def _neutrale(uid, pid, dag, sete=(), brugt=()):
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
            ud.append(_hylde("nu:" + kind, "nu-" + kind, navn, navn, [_kort(k[0], k[1], L[k][0], L[k][1], PL.get(k, "")) for k in valgt], ikon, maal=(uid, pid, "nu", None)))
    return ud


def for_guiden(uid, pid, svar, kilder, sete=None, dag=None, nyt=None, nye=None):
    """Forsidens hylder for en konto med Buddy: svar = det, hylder.for_guide gav ({"shelves": [...]}), kilder = {hylde-id: kilde},
    nyt = funktion, der giver det nyeste i Plex, nye = funktion, der giver ugens nye titler på nogle hylder.
    Uden Buddy, uden valgt profil eller ved fejl returneres svar uændret."""
    try:
        if pid is None or not guide.er_til(uid) or not profil.findes(uid, pid):
            return svar
        uid, pid = int(uid), int(pid)
        dag = dag or datetime.date.today().isoformat()
        nye_hylder, har_smag, brugt, har_nyt = _personlige(uid, pid, dag, nyt) if pid else ([], False, set(), False)
        alle = svar.get("shelves") or []
        side = [r for r in alle if kilder.get(r.get("shelf")) in NYT_SIDE]            # til siden "Nyt"
        behold = [r for r in alle if kilder.get(r.get("shelf")) not in SKJUL + NYT_SIDE]
        if pid:       # "Kan ønskes – fordi du så [titel]": kun når profilen selv har bekræftet titlen
            egne = _egne_titler(pid)
            behold = [r for r in behold if kilder.get(r.get("shelf")) != "forslag" or _er_profilens(r, egne)]
        if not har_smag:
            # "Hele familien": det, kontoen har set, kommer ikke med. En personlig profil: kun det, profilen selv har svaret på
            ude = {k for k, v in selvset.svar_for(pid).items() if v in smag.VAEGT or v in ("ikke_for_mig", "set")} if pid else set(sete(uid) or ()) if sete else set()
            nye_hylder += _neutrale(uid, pid, dag, ude, brugt)
        ud = {**svar, "shelves": nye_hylder + behold, "buddy": True}
        if side:
            uge = 0
            try:
                vist = {(x.get("type"), x.get("id")) for r in side for x in r.get("items") or []}
                uge = len(vist & set(nye({r.get("shelf") for r in side}, NYT_UGE))) if nye else 0
            except Exception:
                uge = 0
            try:      # 3.57.2: "Nyt på Stream365" står med sin periode, så "Vis alle 34" ikke ser forkert ud ved siden af "19 nye i denne uge"
                from .. import hylder
                dage = {sh["id"]: sh["param"] for sh in hylder.shelves() if sh["source"] == "plex_nyt"}
                side = [dict(r, title="%s · de seneste %s dage" % (r.get("title") or "Nyt på Stream365", dage[r.get("shelf")]))
                        if r.get("shelf") in dage and str(dage[r.get("shelf")]).isdigit() and "seneste" not in str(r.get("title")) else r for r in side]
            except Exception:
                pass
            ud["nyt"] = {"shelves": side, "uge": uge}
        return ud
    except Exception as e:
        if D.get("log"):
            D["log"].warning("Buddy: forsidens hylder kunne ikke bygges (%s)", e.__class__.__name__)
        return svar
