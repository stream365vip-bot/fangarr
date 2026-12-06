"""Buddy – linjen under søgefeltet (Fangarr 3.35.0): hvad der er kommet på Stream365 det seneste døgn, og hvornår.

Jesper 6. dec. 2026: den gamle linje ("Fordi du så …") byggede på hele kontoens historik og er fjernet for konti med Buddy. I stedet viser linjen,
at der hele tiden kommer nyt: "Tilføjet for 12 min. siden: [titel]". Er der kommet flere afsnit af samme serie, står serien én gang med antal afsnit –
ikke hvert afsnit for sig. Linjen siger intet om, hvem der har ønsket titlen. Kun konti med Buddy får den, indtil udrulningen.
"""
import threading
import time

from . import guide, mere

D = {}
TIMER, HUSK, MAX = 24, 600, 20          # det seneste døgn · Plex spørges højst hvert 10. minut · højst 20 linjer
FILM_HENT, AFSNIT_HENT = 60, 500        # så mange af de nyeste hentes pr. bibliotek
_C, _L = {"at": 0.0, "items": []}, threading.Lock()


def _hent(nu):
    """Det nyeste i Plex: film for sig, afsnit samlet pr. serie. [{type, id, title, year, at, afsnit, saeson, nr}] – nyeste først."""
    from .. import find_spor, hylder
    cut = nu - TIMER * 3600
    ud = []
    for lib in hylder.plex_libraries():
        if lib["type"] == "movie":
            mc = find_spor._plex_get(f"/library/sections/{lib['key']}/all", type=1, sort="addedAt:desc", includeGuids=1,
                                     **{"X-Plex-Container-Start": 0, "X-Plex-Container-Size": FILM_HENT}) or {}
            for m in mc.get("Metadata") or []:
                at = int(m.get("addedAt") or 0)
                if at < cut:
                    break
                t = hylder._guid_tmdb(m)
                if t:
                    ud.append({"type": "movie", "id": t, "title": m.get("title") or "", "year": str(m.get("year") or ""), "at": at})
            continue
        mc = find_spor._plex_get(f"/library/sections/{lib['key']}/all", type=4, sort="addedAt:desc",
                                 **{"X-Plex-Container-Start": 0, "X-Plex-Container-Size": AFSNIT_HENT}) or {}
        serier = {}
        for m in mc.get("Metadata") or []:
            at = int(m.get("addedAt") or 0)
            if at < cut:
                break
            rk = str(m.get("grandparentRatingKey") or "")
            if not rk:
                continue
            g = serier.setdefault(rk, {"title": m.get("grandparentTitle") or "", "at": at, "afsnit": 0, "saesoner": set(), "nr": None})
            g["afsnit"] += 1
            g["at"] = max(g["at"], at)
            g["saesoner"].add(m.get("parentIndex"))
            g["nr"] = (m.get("parentIndex"), m.get("index"))
        for rk, g in serier.items():
            try:
                md = ((find_spor._plex_get(f"/library/metadata/{rk}", includeGuids=1) or {}).get("Metadata") or [{}])[0]
            except Exception:
                continue
            t = hylder._guid_tmdb(md)
            if not t:
                continue
            s = next(iter(g["saesoner"])) if len(g["saesoner"]) == 1 else None
            ud.append({"type": "tv", "id": t, "title": md.get("title") or g["title"], "year": str(md.get("year") or ""), "at": g["at"], "afsnit": g["afsnit"],
                       "saeson": s if isinstance(s, int) else None, "nr": list(g["nr"]) if g["afsnit"] == 1 and all(isinstance(x, int) for x in g["nr"] or ()) and g["nr"] else None})
    ud.sort(key=lambda x: -x["at"])
    set_, ren = set(), []
    for x in ud:
        if (x["type"], x["id"]) not in set_ and x["title"]:
            set_.add((x["type"], x["id"]))
            ren.append(x)
    return ren[:MAX]


def seneste(nu=None):
    nu = nu or time.time()
    with _L:
        if nu - _C["at"] < HUSK:
            return _C["items"]
    try:
        items = _hent(nu)
        # 3.36.1: titlen, som en dansk kunde kan læse den (Plex' titel kan stå med fx arabiske bogstaver) – kan den ikke læses, vises linjen ikke
        F = mere._fakta([(x["type"], x["id"]) for x in items])
        for x in items:
            f = F.get((x["type"], x["id"]))
            x["title"] = mere.laeselig(x["title"], None) or (mere.laeselig(f[0], f[2]) if f else None)
        items = [x for x in items if x["title"]]
        P = mere._plakater([(x["type"], x["id"]) for x in items])
        for x in items:
            x["poster"] = P.get((x["type"], x["id"]), "")
    except Exception as e:
        if D.get("log"):
            D["log"].warning("Buddy: det nyeste i Plex kunne ikke hentes (%s)", e.__class__.__name__)
        items = None
    with _L:
        if items is not None:
            _C.update(at=nu, items=items)
        else:
            _C["at"] = nu - HUSK + 120          # prøv igen om to minutter
        return _C["items"]


def for_guiden(uid, nu=None):
    """Linjens indhold til guiden. "siden" = sekunder, siden titlen kom – regnet her, så kundens ur ikke betyder noget."""
    if not guide.er_til(uid):
        return {"on": False}
    nu = nu or time.time()
    return {"on": True, "items": [{k: v for k, v in {**x, "siden": max(0, int(nu - x["at"]))}.items() if k != "at"} for x in seneste(nu) if nu - x["at"] <= TIMER * 3600]}
