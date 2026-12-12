"""Find og ønsk – søg og ønsk film og serier direkte i guiden (Fangarr 2.8.0, første omgang).

Kunden søger i guiden (guide.stream365.vip) og får et kort med alt om titlen: handling, datoer, medvirkende, trailer og
status på Stream365. Kan titlen ønskes, sendes ønsket til Seerr i kundens navn, så pakker, købte ønsker, "Mine ønsker"
og Seerrs egne beskeder virker som før. Kunden kan købe et enkelt ønske i samme tryk, hvis pakken er brugt op.

Faste regler (Jesper, 29. nov. 2026):
- Vis aldrig, hvad andre har ønsket, og nævn aldrig andre brugere.
- Tilbyd ikke noget, vi ikke kan skaffe: før Ønsk-knappen vises, søger Fangarr i Prowlarr (NordicBytes og SuperBits) efter
  en brugbar udgivelse. Fundne titler huskes (søges kun igen efter 30 dage). Ikke fundne søges igen med voksende pause
  (1, 3, 7, 14, 30 dage). Højst LIVE_PER_HOUR søgninger i timen, én ad gangen.
- Titler, der kommer af sig selv (nye film og serier på dansk/engelsk, sæsoner af serier, sonarr2 allerede følger), kan ikke
  ønskes – kortet siger, at de kommer automatisk.
- Tiden til Plex skal være så præcis som muligt: før hentning et skøn ud fra udgivelsens størrelse og seedere, under
  hentning den rigtige resttid fra Radarr/Sonarr, derefter tid til danske tekster og Plex-scanning. De faktiske tider gemmes
  (tabel f_wish), så skønnet kan forbedres.

Guiden kalder /api/konto/find/... med NYT_TOKEN (som Min konto). Fangarrs egen side: Guide › Find og ønsk (/api/find).
Kræver PROWLARR_URL og PROWLARR_APIKEY i fangarr.env – uden dem kan intet ønskes (kortet siger "kan ikke tjekkes lige nu").
"""
import datetime
import json
import os
import re
import threading
import time
import urllib.parse

import httpx
from fastapi import APIRouter, HTTPException, Request

from . import beskeder, find_spor, kob, konto, kunder, oensker, point

router = APIRouter(prefix="/api/konto/find")   # til guiden (med nøglen)
admin = APIRouter(prefix="/api/find")          # til Fangarr (bag Authelia)
D = {}   # udfyldes af main.py: kv_get, kv_set, log, instances

PROWLARR_URL = (os.environ.get("PROWLARR_URL") or "").rstrip("/")
PROWLARR_APIKEY = os.environ.get("PROWLARR_APIKEY") or ""
IMG = "https://image.tmdb.org/t/p/"
SETTINGS_KEY = "find_settings"
DEFAULTS = {
    "open": True,              # Find og ønsk vises i guiden
    "speed_mb_s": 20,          # typisk hentehastighed (MB/s) til skønnet før hentning
    "post_dansk_min": 10,      # import + Plex, når udgivelsen har danske tekster eller tale
    "post_oversaet_min": 90,   # import + oversættelse af danske tekster
    "scan_min": 3,             # Plex-scanning
    "min_seeders": 3,
    "frisk_min": 60,           # 2.21.0: "kan skaffes" huskes højst så længe, før kortet tjekker seedere igen (Jesper 30. nov.)
    "doed_min": 5,             # 2.21.0: hentet 0 B og ingen seedere så længe → udgaven blokeres, og den næste prøves
    "auto_months": 12,         # nye titler (udkommet inden for så mange måneder) på disse sprog kommer af sig selv
    "auto_langs": "da,en",
    "auto_vent_dage": 14,      # 3.15.0: er titlen udkommet for så mange dage siden uden at være kommet, kan den ønskes (0 = aldrig)
    "live_per_hour": 60,       # højst så mange Prowlarr-søgninger i timen fra guiden
    "oversaet_film_min": 15,   # 2.8.2: Oversætteren uden batch – en film (indtil Fangarr har lært den rigtige tid)
    "oversaet_afsnit_min": 4,  # 2.8.2: … pr. afsnit
    "plex_sek": 70,            # fra Oversætteren viser filen, til den ligger i Plex (rclone på Mediabox: 1 min + ny scanning)
    "forslag_on": True,                # 2.10.0: "Fordi du så …" i guiden
    "forslag_min_stemmer_film": 500,   # kun kendte titler
    "forslag_min_stemmer_serie": 200,
    "forslag_min_bedoemmelse": 6.5,
    "forslag_per_time": 20,            # Prowlarr-tjek af forslag pr. time (opstart: hele døgnet, derefter 01:00–03:30)
    "forslag_opstart_dage": 14,
    "forslag_nat_max": 150,
    "forslag_foerst": "",              # 2.23.0: kunder (navne), hvis forslag tjekkes først i Prowlarr-køen
}
BACKOFF_DAYS = [1, 3, 7, 14, 30]
FOUND_DAYS = 30
DANSK_RE = re.compile(r"(nordic|dksubs|danish|dansk|\.dk\.|[. -]dk[. -])", re.I)
# 3.11.0: udgaver mærket med dansk tale (ikke "Danish subs"/"dansk tekst") og genrer, hvor dansk tale vises på kortet
TALE_RE = re.compile(r"(danish|dansk)(?![ ._-]?(?:subs?|subtitles?|tekst|text))", re.I)
FAM_GENRES = {16, 10751, 10762}        # Animation, Familie, Børn (TMDB)
BAD_RE = re.compile(r"\b(cam|hdcam|ts|telesync|hdts|tc|telecine|scr|screener|workprint)\b", re.I)
# Udgivelser, profilerne altid afviser (REMUX/hele diske) – tæller ikke som "kan skaffes" (2.17.0, Sherlock 30. nov.)
DISC_RE = re.compile(r"\b(remux|bdmv|bdiso|iso|complete[ .]blu-?ray|full[ .]blu-?ray|avc[ .]?remux|disc ?\d)\b", re.I)
SEASON_RE = re.compile(r"\bS(\d{1,2})(?:E\d{1,3})?\b", re.I)
RANGE_RE = re.compile(r"\bS(\d{1,2})\s*-\s*S?(\d{1,2})\b", re.I)
COMPLETE_RE = re.compile(r"\b(complete[ _-]?series|the[ _-]complete|complete[ _-]collection|komplet)\b", re.I)
_plock = threading.Lock()
_plast = [0.0]
_live = []


def setup(**deps):
    D.update(deps)


WL_SQL = ("CREATE TABLE IF NOT EXISTS g_wl (uid INTEGER, pid INTEGER, kind TEXT, tmdb INTEGER, title TEXT, year TEXT, poster TEXT, at TEXT, "
          "PRIMARY KEY (uid, pid, kind, tmdb))")
WL_MAX = 300                     # højst så mange titler på en profils egen liste


def init():
    kunder.run(WL_SQL)
    kunder.run("CREATE TABLE IF NOT EXISTS f_avail (key TEXT PRIMARY KEY, found INTEGER, data TEXT, checked TEXT, next_check TEXT, tries INTEGER DEFAULT 0)")
    kunder.run("CREATE TABLE IF NOT EXISTS f_wish (request_id INTEGER PRIMARY KEY, plex_user_id INTEGER, customer_id INTEGER, kind TEXT, tmdb INTEGER,"
               " seasons TEXT, created TEXT, est_seconds INTEGER, ready_at TEXT)")
    for col in ("dl_done_at TEXT", "dansk INTEGER"):        # 2.8.1: til at lære tiden fra hentet til klar
        try:
            kunder.run(f"ALTER TABLE f_wish ADD COLUMN {col}")
        except Exception:
            pass


def settings():
    s = dict(DEFAULTS)
    s.update(D["kv_get"](SETTINGS_KEY, {}) or {})
    return s


def prowlarr_ok():
    return bool(PROWLARR_URL and PROWLARR_APIKEY)


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(v):
    try:
        return datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _sx(path, **params):
    q = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
    return oensker._sx("GET", path + ("?" + q if q else ""))


# ---------------------------------------------------------------- titler og status

def _date(v):
    try:
        return datetime.date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None


def _release_dates(d):
    """(biograf, digital) – Danmark først, ellers USA, ellers det tidligste."""
    out = {}
    res = ((d.get("releases") or {}).get("results")) or []
    for country in ("DK", "US", None):
        for r in res:
            if country and r.get("iso_3166_1") != country:
                continue
            for x in r.get("release_dates") or []:
                t = _date(x.get("release_date"))
                kind = {3: "theatrical", 2: "theatrical", 4: "digital", 5: "digital"}.get(x.get("type"))
                if t and kind and (kind not in out or t < out[kind]):
                    out[kind] = t
        if out:
            break
    return out.get("theatrical"), out.get("digital")


def series_out(d, n, today):
    """Er sæson n udkommet, når TMDB ikke har sæsonens dato? Ja, hvis serien er startet, og sæsonen ikke er den
    sidste i en serie, der stadig er i gang – eller serien er slut, eller seneste afsnit er vist."""
    first, last = _date(d.get("firstAirDate")), _date(d.get("lastAirDate"))
    if not first or first > today:
        return False
    if (d.get("status") or "") in ("Ended", "Canceled") or (last and last <= today and n <= int(d.get("numberOfSeasons") or n)):
        return True
    return n < int(d.get("numberOfSeasons") or 0)


def _arr_inst(kind):
    typ = "sonarr" if kind == "tv" else "radarr"
    return next((i for i in (D.get("instances") or {}).values() if i["type"] == typ and not i.get("extra")), None)


def _arr_get(kind, path, **params):
    inst = _arr_inst(kind)
    if not inst:
        return None
    r = httpx.get(inst["url"] + "/api/v3" + path, headers={"X-Api-Key": inst["apikey"]}, params=params, timeout=15)
    r.raise_for_status()
    return r.json()


def _in_sonarr(tvdb):
    if not tvdb:
        return None
    try:
        res = _arr_get("tv", "/series", tvdbId=tvdb) or []
        return res[0] if res else None
    except Exception:
        return None


def _is_new(kind, d, s):
    """Er titlen ny nok til at komme af sig selv? Nye titler på dansk/engelsk inden for auto_months."""
    langs = {x.strip() for x in str(s["auto_langs"]).split(",") if x.strip()}
    if (d.get("originalLanguage") or "") not in langs:
        return False
    start = _date(d.get("releaseDate") if kind == "movie" else d.get("firstAirDate"))
    if not start:
        return True     # ikke udkommet endnu – kommer, når den udkommer
    return start >= datetime.date.today() - datetime.timedelta(days=int(s["auto_months"]) * 30)


def _auto_expired(ref, s, today=None):
    """3.15.0 (Jesper 4. dec.): "Kommer automatisk" udløber. Er titlen udkommet (ref) for mere end auto_vent_dage siden
    uden at ligge i Plex eller være på vej, er den ikke kommet af sig selv – så skal kunden kunne ønske den."""
    n = int(s.get("auto_vent_dage") or 0)
    return bool(n > 0 and ref and ref <= (today or datetime.date.today()) - datetime.timedelta(days=n))


def _auto_ref(kind, d):
    """Datoen, udløbet regnes fra. Film: digital udgivelse – kendes den ikke, biografpremieren + 120 dage (som "udkommet").
    Serier: seneste sæson, der er begyndt (ellers seriens start)."""
    today = datetime.date.today()
    if kind == "movie":
        theat, digi = _release_dates(d)
        if digi:
            return digi
        base = theat or _date(d.get("releaseDate"))
        return base + datetime.timedelta(days=120) if base else None
    airs = [a for a in (_date(x.get("airDate")) for x in d.get("seasons") or [] if x.get("seasonNumber")) if a and a <= today]
    return max(airs) if airs else _date(d.get("firstAirDate"))


def _is_auto(kind, d, s):
    """Kommer titlen af sig selv? Ny titel på dansk/engelsk (_is_new), som ikke har ventet for længe (_auto_expired)."""
    return _is_new(kind, d, s) and not _auto_expired(_auto_ref(kind, d), s)


def _own_requests(mi, seerr_id):
    return [r for r in (mi.get("requests") or []) if (r.get("requestedBy") or {}).get("id") == seerr_id and r.get("status") != 3]


def _ids(kind, d):
    ext = d.get("externalIds") or {}
    return {"imdb": ext.get("imdbId") or d.get("imdbId"), "tvdb": ext.get("tvdbId"), "tmdb": d.get("id")}


def _brief(r):
    """Et søgeresultat til listen."""
    kind = r.get("mediaType")
    mi = r.get("mediaInfo") or {}
    st = mi.get("status")
    label = {5: "På Plex", 4: "Delvist på Plex", 3: "På vej", 2: "På vej"}.get(st, "")
    return {"type": kind, "id": r.get("id"), "title": r.get("title") or r.get("name") or "",
            "year": (r.get("releaseDate") or r.get("firstAirDate") or "")[:4],
            "poster": (IMG + "w185" + r["posterPath"]) if r.get("posterPath") else "", "label": label,
            "votes": int(r.get("voteCount") or 0)}


def search(q, page=1):
    q = re.sub(r"\s+", " ", str(q or "")).strip()[:80]
    if len(q) < 2:
        return {"results": []}
    d = _sx("/search", query=q, page=max(1, min(int(page or 1), 5)), language="da") or {}
    res = [_brief(r) for r in d.get("results") or [] if r.get("mediaType") in ("movie", "tv")]
    people = []     # 2.13.0: personsøgning – skuespillere og instruktører blandt de første resultater
    for r in (d.get("results") or [])[:6]:
        # Seerr giver ikke knownForDepartment i søgningen – kun personer, der er kendt fra film/serier (knownFor), tages med
        dep = r.get("knownForDepartment")
        if r.get("mediaType") == "person" and r.get("id") and (r.get("knownFor") or dep in ("Acting", "Directing")) \
                and dep in (None, "", "Acting", "Directing") and len(people) < 2:
            kf = [x.get("title") or x.get("name") for x in r.get("knownFor") or [] if x.get("title") or x.get("name")][:2]
            people.append({"id": r["id"], "name": r.get("name") or "", "photo": (IMG + "w185" + r["profilePath"]) if r.get("profilePath") else "",
                           "job": "Instruktør" if r.get("knownForDepartment") == "Directing" else "Skuespiller", "known": kf})
    return {"results": res[:20], "people": people if (page or 1) in (1, "1") else [], "page": d.get("page") or 1,
            "pages": d.get("totalPages") or 1}


_EMNE_ORD, _EMNE_RES = {}, {}


def _emne_noegler(o):
    """3.63.0: TMDB's nøgleord (id), der passer til et engelsk søgeord – præcist navn først, ellers navne, der indeholder ordet. Huskes et døgn."""
    hit = _EMNE_ORD.get(o)
    if hit and time.time() - hit[0] < 86400:
        return hit[1]
    res = (_sx("/search/keyword", query=o, page=1) or {}).get("results") or []
    navn = lambda r: str(r.get("name") or "").strip().lower()
    ids = [r["id"] for r in res if r.get("id") and navn(r) == o]
    ids += [r["id"] for r in res if r.get("id") and r["id"] not in ids and re.search(r"(^|\W)" + re.escape(o) + r"(s|es)?($|\W)", navn(r))]
    _EMNE_ORD[o] = (time.time(), ids[:3])
    return ids[:3]


def emne(ord_liste, kind=None, n=12):
    """3.63.0: film og serier hos TMDB (via Seerr) med et af emnets nøgleord, mest populære først. Bruges af Buddy, når biblioteket har
    for lidt om et emne. Returnerer korte resultater som søgningen (type, id, title, year, label, votes) plus genres. Huskes i 6 timer."""
    ids = []
    for o in [str(x).strip().lower() for x in (ord_liste or []) if str(x).strip()][:4]:
        ids += [i for i in _emne_noegler(o) if i not in ids]
    if not ids:
        return []
    noegle = ("|".join(map(str, ids[:8])), kind or "")
    hit = _EMNE_RES.get(noegle)
    if hit and time.time() - hit[0] < 6 * 3600:
        return hit[1]
    ud = []
    for k, path in (("movie", "/discover/movies"), ("tv", "/discover/tv")):
        if kind and k != kind:
            continue
        res = (_sx(path, page=1, language="da", keywords=noegle[0], sortBy="popularity.desc") or {}).get("results") or []
        for r in res:
            if r.get("id"):
                b = _brief(dict(r, mediaType=k))
                b["genres"] = r.get("genreIds") or []
                ud.append(b)
    ud.sort(key=lambda b: -b["votes"])
    _EMNE_RES[noegle] = (time.time(), ud[:n])
    return ud[:n]


_PERSON = {}


def person(pid):
    """2.13.0: en skuespiller/instruktør med sine film og serier – hvad der ligger på Stream365, og hvad der kan ønskes."""
    pid = int(pid)
    hit = _PERSON.get(pid)
    if hit and time.time() - hit[0] < 6 * 3600:
        p, cr = hit[1]
    else:
        p = _sx(f"/person/{pid}", language="da") or {}
        cr = _sx(f"/person/{pid}/combined_credits", language="da") or {}
        _PERSON[pid] = (time.time(), (p, cr))
    s = settings()
    today = datetime.date.today()
    seen, rows = set(), {"plex": [], "kan": [], "auto": []}
    lst = (cr.get("cast") or []) + [c for c in cr.get("crew") or [] if c.get("job") == "Director"]
    lst.sort(key=lambda r: -int(r.get("voteCount") or 0))
    for r in lst:
        k = r.get("mediaType")
        if k not in ("movie", "tv") or not r.get("id") or (k, r["id"]) in seen:
            continue
        if k == "tv" and r.get("character") and re.search(r"\b(self|himself|herself|host|vært|sig selv)\b", r.get("character") or "", re.I):
            continue    # talkshows og gæsteoptrædener som sig selv
        if k == "tv" and r.get("episodeCount") is not None and int(r.get("episodeCount") or 0) < 3:
            continue    # 3.55.0: gæsteroller i 1–2 afsnit (Sidse Babett Knudsen i The Simpsons)
        rolle = (r.get("character") or "").strip().lower()
        if rolle and (re.search(r"uncredited|ukrediteret|cameo", rolle) or rolle == str((p or {}).get("name") or "").strip().lower()):
            continue    # 3.55.2: cameo som sig selv eller ukrediteret (Tom Hanks i Borat 2)
        seen.add((k, r["id"]))
        st = (r.get("mediaInfo") or {}).get("status")
        start = _date(r.get("releaseDate") if k == "movie" else r.get("firstAirDate"))
        item = {"type": k, "id": r["id"], "title": r.get("title") or r.get("name") or "",
                "year": (r.get("releaseDate") or r.get("firstAirDate") or "")[:4],
                "poster": (IMG + "w185" + r["posterPath"]) if r.get("posterPath") else ""}
        if st in (4, 5):
            item["sub"] = "Delvist i Plex" if st == 4 else "I Plex"
            rows["plex"].append(item)
        elif st in (2, 3) or (start and start <= today and _is_auto(k, r, s)) or (start and start > today):
            item["sub"] = "På vej" if st in (2, 3) else ("Udkommer " + start.strftime("%-d/%-m %Y") if start and start > today else "Kommer af sig selv")
            rows["auto"].append(item)
        elif start and int(r.get("voteCount") or 0) >= 30:
            b = _best_for(k, r["id"])
            if b:
                item["eta"] = estimate(b, s)
            rows["kan"].append(item)
    out = [{"title": "På Stream365", "items": rows["plex"][:30]},
           {"title": "Ikke på Stream365 endnu – tryk for at se, om den kan ønskes", "items": rows["kan"][:30]},
           {"title": "Kommer af sig selv eller er på vej", "items": rows["auto"][:20]}]
    bio = re.sub(r"\s+", " ", p.get("biography") or "").strip()
    return {"id": pid, "name": p.get("name") or "", "photo": (IMG + "w342" + p["profilePath"]) if p.get("profilePath") else "",
            "job": "Instruktør" if p.get("knownForDepartment") == "Directing" else "Skuespiller",
            "bio": (bio[:420].rsplit(" ", 1)[0] + " …") if len(bio) > 420 else bio,
            "born": p.get("birthday") or "", "place": p.get("placeOfBirth") or "",
            "rows": [r for r in out if r["items"]]}



# ---------------------------------------------------------------- trailer
# Guiden afspiller traileren i titelkortet. Nogle filmselskaber tillader kun afspilning på youtube.com;
# det afslører YouTubes oEmbed (401/403). 404 betyder at videoen er fjernet, så den springes over.
_YT = {}
_YT_TTL = 7 * 86400


def _yt_embed(key):
    hit = _YT.get(key)
    if hit and time.time() - hit[0] < _YT_TTL:
        return hit[1]
    try:
        r = httpx.get("https://www.youtube.com/oembed", params={"url": "https://www.youtube.com/watch?v=" + key, "format": "json"}, timeout=3)
        val = True if r.status_code == 200 else None if r.status_code == 404 else False if r.status_code in (401, 403) else True
    except Exception:
        return True  # kan vi ikke tjekke, prøver guiden at afspille og falder selv tilbage til YouTube
    _YT[key] = (time.time(), val)
    return val


def _trailer(d):
    vids = [v for v in d.get("relatedVideos") or [] if v.get("site") == "YouTube" and v.get("key") and v.get("type") in ("Trailer", "Teaser")]
    vids.sort(key=lambda v: v.get("type") != "Trailer")
    first = None
    for v in vids[:4]:
        ok = _yt_embed(v["key"])
        if ok is None:
            continue
        if ok:
            return {"trailer": "https://www.youtube.com/watch?v=" + v["key"], "trailer_key": v["key"], "trailer_embed": True}
        first = first or v["key"]
    if first:
        return {"trailer": "https://www.youtube.com/watch?v=" + first, "trailer_key": first, "trailer_embed": False}
    return {"trailer": "", "trailer_key": "", "trailer_embed": False}


def details(kind, tmdb, seerr_id=None):
    """Kortet: alt om titlen og hvad kunden kan gøre. Ingen oplysninger om andre brugere."""
    if kind not in ("movie", "tv"):
        raise HTTPException(400, "Ugyldig forespørgsel.")
    s = settings()
    d = _sx(f"/{kind}/{int(tmdb)}", language="da") or {}
    mi = d.get("mediaInfo") or {}
    st = mi.get("status")
    out = {"type": kind, "id": d.get("id"), "title": d.get("title") or d.get("name") or "",
           "original": d.get("originalTitle") or d.get("originalName") or "",
           "overview": d.get("overview") or "", "genres": [g.get("name") for g in d.get("genres") or []][:3],
           "poster": (IMG + "w342" + d["posterPath"]) if d.get("posterPath") else "",
           "backdrop": (IMG + "w780" + d["backdropPath"]) if d.get("backdropPath") else "",
           "rating": round(float(d.get("voteAverage") or 0), 1) or None, "runtime": d.get("runtime") or None,
           "year": (d.get("releaseDate") or d.get("firstAirDate") or "")[:4],
           "cast": [{"id": c.get("id"), "name": c.get("name"), "role": c.get("character") or "", "photo": (IMG + "w185" + c["profilePath"]) if c.get("profilePath") else ""}
                    for c in ((d.get("credits") or {}).get("cast") or [])[:8]],
           "collection": (d.get("collection") or {}).get("name") or "", "lang": d.get("originalLanguage") or ""}
    out["_fam"] = any(g.get("id") in FAM_GENRES for g in d.get("genres") or [])
    out.update(_trailer(d))
    own = _own_requests(mi, seerr_id) if seerr_id else []
    auto, new = _is_auto(kind, d, s), _is_new(kind, d, s)
    today = datetime.date.today()
    if kind == "movie":
        theat, digi = _release_dates(d)
        out["dates"] = {"theatrical": theat.isoformat() if theat else None, "digital": digi.isoformat() if digi else None}
        released = bool(digi and digi <= today) or bool(theat and theat <= today - datetime.timedelta(days=120)) or \
            bool(_date(d.get("releaseDate")) and _date(d.get("releaseDate")) <= today - datetime.timedelta(days=120))
        if st in (4, 5):
            out["state"] = "plex"
        elif own:
            out["state"] = "mine"
        elif st in (2, 3):
            out["state"] = "paavej"
        elif auto:
            out["state"] = "auto"
        elif not released:
            out["state"] = "ikke_udkommet"
        else:
            out["state"] = "kan"
    else:
        sonarr = _in_sonarr(_ids(kind, d)["tvdb"])
        have = {x.get("seasonNumber"): x.get("status") for x in mi.get("seasons") or []}
        mine = {x.get("seasonNumber") for r in own for x in r.get("seasons") or []}
        followed = {x.get("seasonNumber") for x in (sonarr or {}).get("seasons") or [] if x.get("monitored")}
        peps = plex_episodes(tmdb, _title_names(d)) or {}
        seasons = []
        for x in d.get("seasons") or []:
            n = x.get("seasonNumber")
            if not n:
                continue
            air = _date(x.get("airDate"))
            if not air and int(x.get("episodeCount") or 0) > 0 and series_out(d, n, today):
                air = today    # TMDB mangler sæsonens dato, men serien er udkommet (fx Alvinnn!!!, 2015)
            cnt, total = len(peps.get(n, {})), int(x.get("episodeCount") or 0)
            if have.get(n) == 5 or (total and cnt >= total):
                s_st = "plex"   # 2.9.10: tælles også i Plex selv (Seerr/Sonarr kan halte bagefter, fx Toppen af poppen s14)
            elif n in mine:
                s_st = "mine"
            elif have.get(n) in (2, 3, 4) or (sonarr and n in followed):
                s_st = "auto"
            elif not air or air > today:
                s_st = "ikke_udkommet"
            elif new and not _auto_expired(air, s, today):   # 3.15.0: pr. sæson – en sæson, der ikke er kommet efter auto_vent_dage, kan ønskes
                s_st = "auto"
            else:
                s_st = "kan"
            seasons.append({"n": n, "episodes": x.get("episodeCount") or 0, "year": str(air.year) if air else "", "state": s_st,
                            "inplex": cnt})
        out["seasons"] = seasons
        nxt = d.get("nextEpisodeToAir") or {}
        out["next"] = {"date": nxt.get("airDate"), "season": nxt.get("seasonNumber"), "episode": nxt.get("episodeNumber")} if nxt.get("airDate") else None
        out["status_tv"] = d.get("status") or ""
        out["ep_runtime"] = (d.get("episodeRunTime") or [None])[0] or (d.get("lastEpisodeToAir") or {}).get("runtime") or None
        all_plex = bool(seasons) and all(x["state"] == "plex" for x in seasons if x["state"] != "ikke_udkommet") and \
            any(x["state"] == "plex" for x in seasons)
        out["state"] = "plex" if st == 5 or all_plex else ("kan" if any(x["state"] == "kan" for x in seasons) else
                                               "mine" if any(x["state"] == "mine" for x in seasons) else
                                               "auto" if any(x["state"] == "auto" for x in seasons) else
                                               "delvist" if st == 4 or any(x["state"] == "plex" for x in seasons) else "ikke_udkommet")
    if out.get("state") in ("plex", "delvist"):
        out["plex"] = plex_open(kind, tmdb, _title_names(d))   # 3.3.3: knappen "Se den nu i Plex"
    out["sprog"] = sprog(out["lang"], out["_fam"])   # 3.11.0: originalsprog på kortet (dansk tale slås op i r_title/r_check)
    out["_ids"] = _ids(kind, d)
    out["_title_year"] = (out["original"] or out["title"], out["year"])
    return out


_POPEN = {}


def plex_open(kind, tmdb, names):
    """3.3.3: adressen til titlen i vores Plex (app.plex.tv) og biblioteket – {} hvis Plex ikke finder den. Gemt 10 min."""
    k = (kind, int(tmdb))
    hit = _POPEN.get(k)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    res = {}
    try:
        for n in names:
            h = find_spor.plex_find(kind, int(tmdb), n)
            if h:
                url = find_spor.plex_link(h["key"])
                res = {"url": url, "library": h.get("library") or ""} if url else {}
                break
    except Exception:
        res = {}
    _POPEN[k] = (time.time(), res)
    return res


_PAUD = {}
_L3 = {"dan": "da", "eng": "en", "swe": "sv", "nor": "no", "nob": "no", "nno": "no", "deu": "de", "ger": "de", "fra": "fr", "fre": "fr",
       "spa": "es", "ita": "it", "jpn": "ja", "kor": "ko", "zho": "zh", "chi": "zh", "fin": "fi", "isl": "is", "ice": "is",
       "nld": "nl", "dut": "nl"}


def plex_audio(kind, tmdb, names):
    """3.11.0: sprogene på lydsporene i vores Plex (film: filen; serie: første afsnit), fx ['da', 'en'].
    None, hvis Plex ikke kan svare eller ikke oplyser sprog. Gemt 10 min."""
    k = (kind, int(tmdb))
    hit = _PAUD.get(k)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    res = None
    try:
        key = None
        for n in names:
            h = find_spor.plex_find(kind, int(tmdb), n)
            if h:
                key = h["key"]
                break
        if key and kind == "tv":
            first = (find_spor._plex_get(f"/library/metadata/{key}/allLeaves",
                                         **{"X-Plex-Container-Start": 0, "X-Plex-Container-Size": 1}) or {}).get("Metadata") or []
            key = str(first[0].get("ratingKey")) if first else None
        if key:
            md = ((find_spor._plex_get(f"/library/metadata/{key}") or {}).get("Metadata") or [{}])[0]
            langs = []
            for m in md.get("Media") or []:
                for part in m.get("Part") or []:
                    for st in part.get("Stream") or []:
                        if st.get("streamType") != 2:
                            continue
                        code = (st.get("languageTag") or "")[:2].lower() or _L3.get((st.get("languageCode") or "").lower(), "")
                        if code and code not in langs:
                            langs.append(code)
            res = langs or None
    except Exception:
        res = None
    _PAUD[k] = (time.time(), res)
    return res


def sprog(lang, fam, plex=None, udgave=None):
    """3.11.0 (Jespers valg 1a/2c/3a, 3. dec.): originalsprog på alle titelkort; dansk tale kun på familiefilm og animation.
    plex = lydsporenes sprog i vores Plex (sikkert); udgave = om en udgave hos trackerne er mærket dansk (læst af navnet).
    dansk: True/False/None (ved ikke). kilde: 'original' | 'plex' | 'udgave'."""
    out = {"orig": LANG.get(lang or "", ""), "familie": bool(fam), "dansk": None, "kilde": "", "tale": []}
    if not fam:
        return out
    if lang == "da":
        out.update(dansk=True, kilde="original")
    elif plex:
        out.update(dansk="da" in plex, kilde="plex", tale=[LANG[c] for c in plex if c in LANG and c != "da"][:2])
    elif udgave is not None:
        out.update(dansk=bool(udgave), kilde="udgave")
    return out


# ---------------------------------------------------------------- Prowlarr: kan vi skaffe den?

_IDX = {"at": 0.0, "groups": None}


def _groups():
    """2.18.0: Prowlarrs indexere i to hold – først de nordiske (SuperBits/NordicBytes), så TorrentLeech. Kunden skal ikke
    vente på TL, når titlen findes på de nordiske (Jesper 30. nov.). [None] = alle på én gang (som før), hvis listen ikke
    kan hentes."""
    if _IDX["groups"] is not None and time.time() - _IDX["at"] < 3600:
        return _IDX["groups"]
    try:
        r = httpx.get(PROWLARR_URL + "/api/v1/indexer", headers={"X-Api-Key": PROWLARR_APIKEY}, timeout=10)
        r.raise_for_status()
        first, last = [], []
        for x in r.json() or []:
            if x.get("enable") is False or x.get("id") is None:
                continue
            (last if "torrentleech" in str(x.get("name") or "").lower() else first).append(int(x["id"]))
        groups = [g for g in (first, last) if g] if first and last else [None]
    except Exception:
        groups = [None]
    _IDX.update(at=time.time(), groups=groups)
    return groups


def _psearch(query, kind, ids=None):
    params = {"query": query, "type": "tvsearch" if kind == "tv" else "movie", "limit": 100}
    if ids:
        params["indexerIds"] = list(ids)
    with _plock:
        wait = 2.0 - (time.time() - _plast[0])
        if wait > 0:
            time.sleep(wait)
        try:
            r = httpx.get(PROWLARR_URL + "/api/v1/search", headers={"X-Api-Key": PROWLARR_APIKEY},
                          params=params, timeout=40)
        finally:
            _plast[0] = time.time()
    if r.status_code == 429:
        raise HTTPException(503, "busy")
    r.raise_for_status()
    return r.json() or []


def _usable(rel, s):
    t = rel.get("title") or ""
    if BAD_RE.search(t.replace(".", " ")) or DISC_RE.search(t.replace(".", " ")):
        return False
    if int(rel.get("seeders") or 0) < int(s["min_seeders"]):
        return False
    return int(rel.get("size") or 0) > 200 * 10**6


def _score(rel):
    """Bedste udgivelse: danske tekster/tale først, så SuperBits/NordicBytes før TorrentLeech (Jesper 30. nov. – færre
    oversættelser), så kvalitet og seedere."""
    t = (rel.get("title") or "").lower()
    q = 3 if "1080p" in t else 2 if "2160p" in t else 1 if "720p" in t else 0
    last = "torrentleech" in str(rel.get("indexer") or "").lower()
    return (1 if DANSK_RE.search(t) else 0, 0 if last else 1, q, int(rel.get("seeders") or 0))


def _summ(rel):
    t = rel.get("title") or ""
    return {"title": t, "size": int(rel.get("size") or 0), "seeders": int(rel.get("seeders") or 0),
            "indexer": rel.get("indexer") or "", "dansk": bool(DANSK_RE.search(t))}


def _search_title(kind, ids, title_year):
    """Søg på id først (Prowlarrs {ImdbId:…}/{TvdbId:…}), ellers titel + år. 2.18.0: først kun SuperBits/NordicBytes –
    finder de titlen, svares der med det samme uden at vente på TorrentLeech."""
    s = settings()
    tries = []
    if kind == "movie" and ids.get("imdb"):
        tries.append("{ImdbId:%s}" % ids["imdb"])
    if kind == "tv" and ids.get("tvdb"):
        tries.append("{TvdbId:%s}" % ids["tvdb"])
    t, y = title_year
    tries.append(f"{t} {y}" if kind == "movie" and y else t)
    err = None
    for grp in _groups():
        for q in tries:
            try:
                res = _psearch(q, kind, grp)
            except Exception as e:
                if grp is None:
                    raise
                err = e        # ét hold svarer ikke (fx TL-timeout) – prøv videre
                continue
            rels = [x for x in res if _usable(x, s)]
            if q == tries[-1] and kind == "movie" and y:
                rels = [x for x in rels if y in (x.get("title") or "")]
            if rels:
                return rels
    if err:
        raise err
    return []


def push_candidates(kind, tmdb):
    """2.17.0: friske udgivelser til at give radarr/sonarr2 direkte (når deres egen søgning ikke finder dem – fx TL-udgaver
    uden IMDb-nummer). Både id- og titelsøgning, kun brugbare, bedste først (dansk, SB/NB før TL, kvalitet, seedere)."""
    s = settings()
    d = details(kind, tmdb)
    ids, (t, y) = d["_ids"], d["_title_year"]
    qs = []
    if kind == "movie" and ids.get("imdb"):
        qs.append("{ImdbId:%s}" % ids["imdb"])
    if kind == "tv" and ids.get("tvdb"):
        qs.append("{TvdbId:%s}" % ids["tvdb"])
    qs.append(f"{t} {y}" if kind == "movie" and y else t)
    seen, out = set(), []
    for q in qs:
        try:
            res = _psearch(q, kind)
        except Exception:
            continue
        for x in res:
            k = x.get("guid") or x.get("downloadUrl") or x.get("title")
            if k in seen or not _usable(x, s) or not (x.get("downloadUrl") or x.get("magnetUrl")):
                continue
            if kind == "movie" and y and q == qs[-1] and y not in (x.get("title") or ""):
                continue
            seen.add(k)
            out.append(x)
    out.sort(key=_score, reverse=True)
    return out


def _fresh():
    return max(60, int(float(settings().get("frisk_min") or 60) * 60))


def check(kind, tmdb, d=None, live=True, fresh=None):
    """{'found': bool|None, 'best': …, 'seasons': [...]} – husket i f_avail. None = kan ikke tjekkes lige nu.
    fresh (sek.): et husket "kan skaffes" må højst være så gammelt – ellers søges der igen, så seederne er tjekket lige
    før kunden får at vide, at titlen kan skaffes (2.21.0). Uden live svares None, så kortet selv beder om et tjek."""
    key = f"{kind}:{int(tmdb)}"
    row = kunder.one("SELECT * FROM f_avail WHERE key=?", (key,))
    now = _now()
    if row and (_parse(row["next_check"]) or now) > now:
        age = (now - (_parse(row["checked"]) or now)).total_seconds()
        if not (fresh and row["found"] and age > fresh):
            return {"found": bool(row["found"]), **(json.loads(row["data"] or "{}")), "cached": True}
        if not live:
            return {"found": None, "cached": False, "stale": True}
    if not prowlarr_ok() or not live:
        return {"found": bool(row["found"]) if row else None, **(json.loads(row["data"] or "{}") if row else {}), "cached": bool(row)}
    s = settings()
    hour_ago = time.time() - 3600
    _live[:] = [t for t in _live if t > hour_ago]
    if len(_live) >= int(s["live_per_hour"]):
        return {"found": bool(row["found"]) if row else None, "cached": bool(row), "busy": True}
    _live.append(time.time())
    d = d or details(kind, tmdb)
    try:
        rels = _search_title(kind, d["_ids"], d["_title_year"])
    except Exception as e:
        if D.get("log"):
            D["log"].warning("Find og ønsk: Prowlarr-søgning fejlede (%s)", e.__class__.__name__)
        return {"found": bool(row["found"]) if row else None, "cached": bool(row), "busy": True}
    data = {}
    if rels:
        best = max(rels, key=_score)
        data["best"] = _summ(best)
        data["da_tale"] = any(TALE_RE.search(x.get("title") or "") for x in rels)   # 3.11.0
        if kind == "tv":
            seas = {}
            aired = [int(x["n"]) for x in d.get("seasons") or [] if x.get("state") != "ikke_udkommet"]
            for x in rels:
                t = x.get("title") or ""
                ns = {int(m.group(1)) for m in SEASON_RE.finditer(t)}
                for m in RANGE_RE.finditer(t):           # 2.22.7: sæsonpakker "S01-S05" dækker alle imellem
                    a, b = int(m.group(1)), int(m.group(2))
                    if a <= b <= a + 40:
                        ns.update(range(a, b + 1))
                if not ns and COMPLETE_RE.search(t.replace(".", " ")):
                    ns.update(aired)                      # "Complete Series" uden sæsonnumre
                for n in ns:
                    if n not in seas or _score(x) > _score(seas[n]):
                        seas[n] = x
            data["seasons"] = {str(n): _summ(x) for n, x in seas.items()}
            # 2.22.7 (Jesper 30. nov.): serier foreslås kun, hvis alle udkomne sæsoner, der ikke ligger i Plex, kan skaffes
            need = [int(x["n"]) for x in d.get("seasons") or [] if x.get("state") not in ("ikke_udkommet", "plex")]
            data["missing"] = [n for n in need if n not in seas]
            data["complete"] = bool(need) and not data["missing"]
    tries = 0 if rels else (row["tries"] + 1 if row else 1)
    nxt = now + datetime.timedelta(days=FOUND_DAYS if rels else BACKOFF_DAYS[min(tries, len(BACKOFF_DAYS)) - 1])
    kunder.run("INSERT OR REPLACE INTO f_avail (key, found, data, checked, next_check, tries) VALUES (?,?,?,?,?,?)",
               (key, 1 if rels else 0, json.dumps(data, ensure_ascii=False), _iso(now), _iso(nxt), tries))
    return {"found": bool(rels), **data, "cached": False}


# ---------------------------------------------------------------- tiden til Plex

def _post_secs(dansk, s):
    return int((s["post_dansk_min"] if dansk else s["post_oversaet_min"]) + s["scan_min"]) * 60


def estimate(rel, s=None):
    """Skøn før hentning: størrelse ÷ hastighed (langsommere med få seedere) + import/tekster + scanning."""
    s = s or settings()
    if not rel:
        return None
    speed = float(s["speed_mb_s"]) * 10**6
    seeders = max(1, int(rel.get("seeders") or 1))
    factor = 1.0 if seeders >= 10 else 1.5 if seeders >= 5 else 3.0
    return int(rel.get("size", 0) / speed * factor) + learned_post(rel.get("dansk"), s)


def _hms(v):
    try:
        h, m, sec = [int(float(x)) for x in str(v).split(".")[-1].split(":")]
        days = int(str(v).split(".")[0]) if "." in str(v) else 0
        return days * 86400 + h * 3600 + m * 60 + sec
    except (TypeError, ValueError):
        return None


def _best_for(kind, tmdb):
    """Den bedste udgivelse, Prowlarr fandt for titlen ({} hvis ukendt)."""
    av = kunder.one("SELECT data FROM f_avail WHERE key=?", (f"{kind}:{tmdb}",))
    return (json.loads(av["data"] or "{}").get("best") if av else None) or {}


DONE_STATES = {"importpending", "importing", "importblocked", "imported", "failedpending"}


def _sub_dansk(f):
    """Har filen danske tekster eller dansk tale? (Radarr/Sonarr mediaInfo og sprog.)"""
    mi = (f or {}).get("mediaInfo") or {}
    txt = " ".join([str(mi.get("subtitles") or ""), str(mi.get("audioLanguages") or "")]).lower()
    langs = " ".join(str((x or {}).get("name") or "") for x in (f or {}).get("languages") or []).lower()
    return "danish" in txt or "dan" in txt.replace("/", " ").split() or "dansk" in txt or "danish" in langs


_LP = {}


def learned_post(dansk, s=None):
    """Tid fra hentet til klar i Plex: midterværdien af de seneste 20 ønsker med samme slags tekster (mindst 3),
    ellers indstillingerne."""
    # 3.40.0: midterværdien huskes i et minut – forsiden spurgte om den for hvert "KLAR"-kort (366 opslag pr. visning, målt 9. dec.)
    hit = _LP.get(bool(dansk))
    if hit and time.time() - hit[0] < 60:
        return hit[1] if hit[1] is not None else _post_secs(dansk, s or settings())
    rows = kunder.rows("SELECT dl_done_at, ready_at FROM f_wish WHERE dl_done_at IS NOT NULL AND ready_at IS NOT NULL AND dansk=?"
                       " ORDER BY ready_at DESC LIMIT 20", (1 if dansk else 0,))
    vals = sorted(int((_parse(r["ready_at"]) - _parse(r["dl_done_at"])).total_seconds()) for r in rows
                  if _parse(r["ready_at"]) and _parse(r["dl_done_at"]) and _parse(r["ready_at"]) >= _parse(r["dl_done_at"]))
    _LP[bool(dansk)] = (time.time(), max(60, vals[len(vals) // 2]) if len(vals) >= 3 else None)
    if len(vals) >= 3:
        return max(60, vals[len(vals) // 2])
    return _post_secs(dansk, s or settings())


def _mark(rid, phase, dansk):
    if not rid:
        return
    if phase in ("importeres", "tekster", "klar"):
        kunder.run("UPDATE f_wish SET dl_done_at=COALESCE(dl_done_at, ?), dansk=? WHERE request_id=?", (_iso(_now()), 1 if dansk else 0, rid))
    if phase == "klar":
        kunder.run("UPDATE f_wish SET ready_at=COALESCE(ready_at, ?) WHERE request_id=?", (_iso(_now()), rid))


def _since_done(rid, fallback=None):
    r = kunder.one("SELECT dl_done_at FROM f_wish WHERE request_id=?", (rid,)) if rid else None
    t = _parse(r["dl_done_at"]) if r and r["dl_done_at"] else fallback
    return max(0, int((_now() - t).total_seconds())) if t else 0


def progress(req_, s=None):
    """Hvor langt er et ønske, og hvor længe til Plex? {phase, percent, eta}.
    Faser: soeger (finder udgivelse) → hentes (resttid fra radarr/sonarr2) → importeres (hentet, venter på import)
    → tekster (importeret, skjult indtil danske tekster) → klar. Tiden efter hentning lærer af de faktiske tider."""
    s = s or settings()
    m = req_.get("media") or {}
    rid = req_.get("id")
    kind = "tv" if req_.get("type") == "tv" else "movie"
    if beskeder._ready(req_):
        _mark(rid, "klar", False)
        return {"phase": "klar", "eta": 0}
    ext = m.get("externalServiceId")
    key = f"{kind}:{m.get('tmdbId')}"
    av = kunder.one("SELECT data FROM f_avail WHERE key=?", (key,))
    best = (json.loads(av["data"] or "{}").get("best") if av else None) or {}
    dansk = best.get("dansk", False)
    if ext:
        try:
            q = _arr_get(kind, "/queue", pageSize=500) or {}
            recs = [x for x in (q.get("records") if isinstance(q, dict) else q) or []
                    if x.get("movieId" if kind == "movie" else "seriesId") == ext]
            if recs:
                dansk = dansk or any(DANSK_RE.search(x.get("title") or "") for x in recs)
                size = sum(float(x.get("size") or 0) for x in recs) or 1
                sizeleft = sum(float(x.get("sizeleft") or 0) for x in recs)
                done = all(str(x.get("trackedDownloadState") or "").lower() in DONE_STATES or str(x.get("status") or "").lower() == "completed"
                           or float(x.get("sizeleft") or 0) <= 0 for x in recs)
                post = learned_post(dansk, s)
                if done:
                    _mark(rid, "importeres", dansk)
                    return {"phase": "importeres", "percent": 100, "eta": max(60, post - _since_done(rid))}
                left = max((_hms(x.get("timeleft")) or 0) for x in recs)
                return {"phase": "hentes", "percent": int(100 * (1 - sizeleft / size)), "eta": left + post}
            files = []
            if kind == "movie":
                mv = _arr_get(kind, f"/movie/{ext}") or {}
                if mv.get("hasFile"):
                    files = [mv.get("movieFile") or {}]
            else:
                want = {x.get("seasonNumber") for x in req_.get("seasons") or []}
                se = _arr_get(kind, f"/series/{ext}") or {}
                full = [x for x in se.get("seasons") or [] if x.get("seasonNumber") in want]
                if full and all((x.get("statistics") or {}).get("episodeFileCount", 0) >= max(1, (x.get("statistics") or {}).get("episodeCount", 0)) for x in full):
                    files = (_arr_get(kind, "/episodefile", seriesId=ext) or [])[:3] or [{}]
            if files:
                dansk = dansk or all(_sub_dansk(f) for f in files if f)
                added = _parse(files[0].get("dateAdded"))
                _mark(rid, "tekster", dansk)
                gone = _since_done(rid, added)
                post = learned_post(dansk, s)
                return {"phase": "tekster", "eta": max(60, post - gone)}
        except Exception:
            pass
    est = estimate(best, s) if best else None
    return {"phase": "soeger", "eta": est}


# ---------------------------------------------------------------- kundens kvote

def _left(c, acc):
    """Ønsker tilbage nu (som Seerr tæller): pakke + købte – brugt de sidste 30 dage."""
    pid = acc["plex_user_id"]
    if c["kind"] == "egen":
        return {"film": 999, "tv": 999, "family": True}
    if point.on():      # 3.0.0: Stream-point i stedet for ønsker pr. 30 dage
        return {"points": point.balance(c["id"]), "film": 0, "tv": 0}
    pk = oensker.packages()
    row = oensker.one("SELECT * FROM s_pkg WHERE plex_user_id=?", (pid,))
    p = pk.get(row["package"]) if row else None
    cr = oensker.credits(pid)
    sid = konto._seerr_id(pid)
    used = {"film": 0, "tv": 0}
    first = {"film": None, "tv": None}   # 2.22.4: ældste brugte ønske i vinduet – det kommer først tilbage
    if sid:
        try:
            start = oensker.utcnow() - datetime.timedelta(days=oensker.WINDOW_DAYS)
            for r in oensker._requests(sid):
                if r["t"] > start:
                    used[r["kind"]] += r["units"]
                    if first[r["kind"]] is None or r["t"] < first[r["kind"]]:
                        first[r["kind"]] = r["t"]
        except Exception:
            pass
    out = {}
    for k in ("film", "tv"):
        q = (int(p[k]) if p else 0) + cr[k]["unused"] + cr[k]["window"]
        out[k] = max(0, q - used[k])
    out["package"] = p["name"] if p else None
    out["quota"] = {k: (int(p[k]) if p else 0) for k in ("film", "tv")}
    out["renew"] = {k: (first[k] + datetime.timedelta(days=oensker.WINDOW_DAYS)).date().isoformat()
                    for k in ("film", "tv") if first[k] is not None}
    return out


# ---------------------------------------------------------------- endepunkter til guiden

def _cust(b):
    c, acc = kob._who(b.get("uid"))
    if not c or not acc:
        raise HTTPException(404, "Vi kan ikke finde din konto. Skriv til os, så hjælper vi.")
    return c, acc


@router.post("/search")
async def r_search(req: Request):
    kob._check(req)
    b = await req.json()
    if not settings()["open"]:
        raise HTTPException(409, "Find og ønsk er lukket lige nu.")
    if not kob._rate_ok(f"fs:{b.get('uid')}", n=60, secs=300):
        raise HTTPException(429, "Du søger meget hurtigt. Vent et øjeblik.")
    try:
        return search(b.get("q"), b.get("page"))
    except httpx.HTTPError:
        raise HTTPException(503, "Søgningen virker ikke lige nu. Prøv igen om lidt.") from None


def _public(d):
    return {k: v for k, v in d.items() if not k.startswith("_")}


def _wish_info(c, acc, d, av):
    s = settings()
    info = {"left": _left(c, acc), "price_film": oensker.settings()["price_film"], "price_tv": oensker.settings()["price_tv"],
            "shop": kob.is_open()}
    if point.on() and c["kind"] != "egen":
        info["points"] = point.card_info(c, d)
    if av.get("found") and d["type"] == "movie":
        info["eta"] = estimate(av.get("best"), s)
        info["dansk"] = (av.get("best") or {}).get("dansk", False)
        info["quality"] = "4K" if "2160p" in (av.get("best") or {}).get("title", "") else "1080p" if "1080p" in (av.get("best") or {}).get("title", "") else ""
    if av.get("found") and d["type"] == "tv":
        avs = av.get("seasons") or {}
        for x in d.get("seasons") or []:
            if x["state"] == "kan":
                rel = avs.get(str(x["n"]))
                x["found"] = bool(rel)
                x["eta"] = estimate(rel, s) if rel else None
    return info


def buddy_kort(uid, kind, tmdb):
    """3.44.0: en titel uden for biblioteket som kort til Buddy – samme opslag som titelkortet, men uden den lange søgning (kun det, der er husket)."""
    from .buddy import chat
    c, acc = kob._who(uid)
    if not c or not acc:
        return None
    d = details(kind, int(tmdb), konto._seerr_id(acc["plex_user_id"]))
    av = check(d["type"], d["id"], d, live=False, fresh=_fresh()) if d["state"] == "kan" else {}
    return chat.kort_fra_find(d, av, _wish_info(c, acc, d, av) if d["state"] == "kan" else {})


@router.post("/title")
async def r_title(req: Request):
    kob._check(req)
    b = await req.json()
    c, acc = _cust(b)
    try:
        d = details(b.get("type"), int(b.get("id")), konto._seerr_id(acc["plex_user_id"]))
    except (TypeError, ValueError):
        raise HTTPException(400, "Ugyldig forespørgsel.") from None
    except httpx.HTTPError:
        raise HTTPException(503, "Titlen kan ikke hentes lige nu.") from None
    av = check(d["type"], d["id"], d, live=False, fresh=_fresh()) if d["state"] == "kan" else {}
    out = _public(d)
    out["avail"] = {"found": av.get("found"), "cached": av.get("cached", False)} if d["state"] == "kan" else None
    out["wish"] = _wish_info(c, acc, d, av) if d["state"] == "kan" else {"left": _left(c, acc)}
    if d["state"] == "kan":
        out["sprog"] = sprog(d["lang"], d["_fam"], udgave=av.get("da_tale") if av.get("found") else None)
    elif d["state"] in ("plex", "delvist") and d["_fam"] and d["lang"] != "da":
        # kun her (ikke i details): Plex spørges kun, når en kunde åbner kortet for en familiefilm/animation
        out["sprog"] = sprog(d["lang"], True, plex=plex_audio(d["type"], d["id"], [d["title"], d["original"]]))
    from . import foelg
    out["following"] = foelg.following(acc["plex_user_id"], d["type"], d["id"])
    return out


@router.post("/check")
async def r_check(req: Request):
    """Søger i Prowlarr (kan tage op til ca. 30 sek.) – kaldes af kortet, når titlen kan ønskes og ikke er husket."""
    kob._check(req)
    b = await req.json()
    c, acc = _cust(b)
    d = details(b.get("type"), int(b.get("id")), konto._seerr_id(acc["plex_user_id"]))
    if d["state"] != "kan":
        return {"found": None}
    av = check(d["type"], d["id"], d, live=True, fresh=_fresh())
    pub = _public(d)
    return {"found": av.get("found"), "busy": av.get("busy", False), "wish": _wish_info(c, acc, pub, av), "seasons": pub.get("seasons"),
            "sprog": sprog(d["lang"], d["_fam"], udgave=av.get("da_tale") if av.get("found") else None)}


@router.post("/wish")
async def r_wish(req: Request):
    kob._check(req)
    return await _wish(await req.json())


async def _wish(b, godkendt=None):
    """Selve ønsket. godkendt = rækken fra b_godk, når admin har godkendt en profils ønske (så er rettighederne allerede tjekket)."""
    from .buddy import ret as bret
    c, acc = _cust(b)
    pid = acc["plex_user_id"]
    # 3.60.0: hvad må profilen? Admin-profilen og "Hele familien" kræver, at admin-koden er tastet på enheden, når kontoen har en kode.
    m = dict(bret.FULD, pid=godkendt["pid"]) if godkendt else bret.maa(pid, b.get("pid"), b.get("adm"))
    if m["laast"]:
        raise HTTPException(409, "Det kræver profilens kode. Tryk på Skift profil, og vælg din profil igen." if m.get("pkode") else "Det kræver admin-koden. Tryk på Skift profil, og vælg admin-profilen.")
    if not m["oensk"]:
        raise HTTPException(409, "Din profil må ikke ønske. Spørg den, der har admin-profilen.")
    if not settings()["open"]:
        raise HTTPException(409, "Find og ønsk er lukket lige nu.")
    if c["status"] != "aktiv":
        raise HTTPException(409, "Dit abonnement er ikke aktivt. Skriv til os.")
    if not kob._rate_ok(f"fw:{pid}", n=20, secs=3600):
        raise HTTPException(429, "Du har ønsket mange på kort tid. Prøv igen om lidt.")
    sid = konto._seerr_id(pid)
    if not sid:
        raise HTTPException(409, "Din konto er ikke klar til ønsker endnu. Skriv til os.")
    d = details(b.get("type"), int(b.get("id")), sid)
    if d["state"] != "kan":
        raise HTTPException(409, {"plex": "Den ligger allerede på Stream365.", "mine": "Du har allerede ønsket den.",
                                  "paavej": "Den er allerede på vej til Stream365.", "auto": "Den kommer automatisk – du skal ikke ønske den.",
                                  "ikke_udkommet": "Den er ikke udkommet endnu."}.get(d["state"], "Den kan ikke ønskes lige nu."))
    av = check(d["type"], d["id"], d, live=True, fresh=_fresh())   # 2.21.0: seederne tjekkes igen, hvis tjekket er gammelt
    if not av.get("found"):
        raise HTTPException(409, "Vi kan ikke skaffe den lige nu – der er ingen, der deler den. Tryk Giv mig besked, så holder vi øje.")
    seasons = []
    if d["type"] == "tv":
        ok = {x["n"] for x in d["seasons"] if x["state"] == "kan" and str(x["n"]) in (av.get("seasons") or {})}
        try:
            seasons = sorted({int(x) for x in b.get("seasons") or []})
        except (TypeError, ValueError):
            raise HTTPException(400, "Ugyldige sæsoner.") from None
        if not seasons or not set(seasons) <= ok:
            raise HTTPException(400, "Vælg de sæsoner, du vil ønske.")
    kind = "tv" if d["type"] == "tv" else "film"
    units = len(seasons) if seasons else 1
    bought = False
    pq = None
    single = b.get("pay") == "single"
    what0 = d["title"] + (f" ({d['year']})" if d.get("year") else "") + (" – sæson " + ", ".join(map(str, seasons)) if seasons else "")
    med_point = point.on() and c["kind"] != "egen"
    if m["oensk"] == 2:                         # 3.60.0: profilens ønske skal godkendes af admin – intet sendes, og ingen point trækkes endnu
        if b.get("pk") or single or b.get("buy"):
            raise HTTPException(409, "Din profil kan ikke købe sammen med ønsket. Bed admin om at købe point.")
        if bret.venter_paa(pid, d["type"], d["id"]):
            raise HTTPException(409, "Den venter allerede på, at admin godkender.")
        pts = point.price(d, seasons)["points"] if med_point else None
        if pts is not None and m["loft"] is not None and m["brugt"] + pts > m["loft"]:
            raise HTTPException(409, f"Det går over din profils loft på {m['loft']} point pr. måned (brugt {m['brugt']}).")
        gid = bret.anmod(pid, m["pid"], d["type"], d["id"], seasons, what0, pts)
        beskeder.event(c["id"], "guide", f"Profilen {m.get('navn') or ''} bad om godkendelse af {what0} i guiden")
        return {"ok": True, "venter": True, "godk_id": gid, "title": what0, "points": pts, "left": _left(c, acc)}
    if med_point:      # 3.0.0: Stream-point – betal med point eller som enkeltkøb
        pq = point.price(d, seasons)
        pk = b.get("pk")
        if (pk or single) and not m["koeb"]:
            raise HTTPException(409, "Din profil må ikke købe point. Spørg den, der har admin-profilen.")
        if not single and m["loft"] is not None and m["brugt"] + pq["points"] > m["loft"]:
            raise HTTPException(409, f"Det går over din profils loft på {m['loft']} point pr. måned (brugt {m['brugt']}).")
        if pk and not single:      # 3.1.0: "Køb og ønsk" – de billigste pakker købes først, så ønskes der
            try:
                pk = [int(x) for x in pk][:12]
            except (TypeError, ValueError):
                raise HTTPException(400, "Ugyldig forespørgsel.") from None
            pks = point.settings()["packages"]
            if any(i < 0 or i >= len(pks) for i in pk):
                raise HTTPException(400, "Vælg en pakke.")
            if point.balance(c["id"]) + sum(int(pks[i]["points"]) for i in pk) < pq["points"]:
                raise HTTPException(409, "Pakkerne dækker ikke prisen. Prøv igen.")
            for i in pk:
                point.buy_package(c, acc, i, source="guiden – køb og ønsk")
            bret.maerk_koeb(c["id"], m["pid"], len(pk))
        point.can_pay(c, pq, single)
        left = {kind: units}
    else:
        left = _left(c, acc)
    if left[kind] < units:
        need = units - left[kind]
        if b.get("buy") and not m["koeb"]:
            raise HTTPException(409, "Din profil må ikke købe ønsker. Spørg den, der har admin-profilen.")
        if not b.get("buy"):
            raise HTTPException(402, {"need": need, "kind": kind, "price": oensker.settings()["price_film" if kind == "film" else "price_tv"] * need})
        if not kob.is_open():
            raise HTTPException(409, "Køb er lukket lige nu. Skriv til os.")
        oensker.buy(c["id"], pid, need if kind == "film" else 0, need if kind == "tv" else 0, source="Find og ønsk i guiden")
        oensker.sync(wait=True)
        bought = True
    body = {"mediaType": d["type"], "mediaId": d["id"], "userId": sid}
    if seasons:
        body["seasons"] = seasons
    try:
        r = oensker._sx("POST", "/request", json=body) or {}
    except httpx.HTTPStatusError as e:
        txt = e.response.text[:200]
        if D.get("log"):
            D["log"].warning("Find og ønsk: Seerr afviste ønsket fra %s (%s %s)", acc["name"], e.response.status_code, txt)
        raise HTTPException(409, "Ønsket blev ikke modtaget – måske er dine ønsker brugt op. Prøv igen om lidt.") from None
    rid = r.get("id")
    if pq is not None:
        try:
            point.charge(c, acc, pq, rid, what0, single)
            bret.maerk_oenske(rid, m["pid"])
            bought = single
        except Exception as e:      # ønsket er modtaget – pointene skal rettes i hånden
            if D.get("log"):
                D["log"].error("Stream-point: kunne ikke trække point for ønsket %s (%s)", rid, e)
            point._tg(f"⚠️ Stream-point: {c['name']} ønskede {what0}, men pointene blev ikke trukket ({str(e)[:120]}). Ret det på kundekortet.")
    s = settings()
    if d["type"] == "movie":
        eta = estimate(av.get("best"), s)
    else:
        etas = [estimate((av.get("seasons") or {}).get(str(n)), s) or 0 for n in seasons]
        eta = max(etas) if etas else None
    if rid:
        kunder.run("INSERT OR REPLACE INTO f_wish (request_id, plex_user_id, customer_id, kind, tmdb, seasons, created, est_seconds) VALUES (?,?,?,?,?,?,?,?)",
                   (rid, pid, c["id"], d["type"], d["id"], json.dumps(seasons), _iso(_now()), eta))
    what = d["title"] + (f" ({d['year']})" if d.get("year") else "") + (" – sæson " + ", ".join(map(str, seasons)) if seasons else "")
    beskeder.event(c["id"], "guide", f"Ønskede {what} i guiden (Find og ønsk)" +
                   (f" – {pq['points']} Stream-point" + (f" (enkeltkøb {kunder._amount(pq['single_kr'])} kr.)" if single else "") if pq else
                    " – købte ønsket samtidig" if bought else ""))
    if D.get("log"):
        D["log"].info("Find og ønsk: %s ønskede %s%s", acc["name"], what, " (købt)" if bought else "")
    oensker.kick()
    return {"ok": True, "request_id": rid, "title": what, "eta": eta, "bought": bought, "left": _left(c, acc),
            "points": pq["points"] if pq else None, "single": bool(pq and single)}


@router.post("/godk")
async def r_godk(req: Request):
    """3.60.0: ønsker, der venter på admins godkendelse. hvad: "" (listen), "ja"/"nej" (admin afgør, id = ønskets nummer) eller "fortryd" (profilen selv)."""
    from .buddy import guide as bguide, profil as bprofil, ret as bret
    kob._check(req)
    b = await req.json()
    c, acc = _cust(b)
    uid = acc["plex_user_id"]
    if not bguide.er_til(uid):
        return {"on": False}
    hvad = str(b.get("hvad") or "")
    profiler = bprofil.liste(uid)
    try:
        pid = int(b.get("pid"))
    except (TypeError, ValueError):
        pid = None
    egen = next((p for p in profiler if p["id"] == pid), None)
    admin = (egen is None or egen["master"]) and (not bret.har_kode(uid) or bret.bevis_ok(uid, b.get("adm")))
    ud = {}
    if hvad in ("ja", "nej", "fortryd"):
        try:
            row = bret.hent(uid, int(b.get("id")))
        except (TypeError, ValueError):
            row = None
        if not row or row["status"] != "venter":
            ud = {"fejl": "Ønsket venter ikke længere."}
        elif hvad == "fortryd":
            if admin or row["pid"] == pid:
                bret.afgoer(row["id"], "fortrudt")
            else:
                ud = {"fejl": "Det er ikke dit ønske."}
        elif not admin:
            ud = {"fejl": "Kun admin kan godkende ønsker.", "laast": True}
        elif hvad == "nej":
            bret.afgoer(row["id"], "afvist")
        else:
            try:
                svar = await _wish({"uid": b.get("uid"), "type": row["type"], "id": row["tmdb"], "seasons": row["seasons"]}, godkendt=row)
                bret.afgoer(row["id"], "godkendt", svar.get("request_id"))
                ud = {"oensket": svar.get("title"), "left": svar.get("left"), "points": svar.get("points")}
            except HTTPException as e:
                d = e.detail
                ud = {"fejl": (f"Der mangler {d.get('need')} point. Køb point, og godkend igen." if e.status_code == 402 and isinstance(d, dict) and d.get("points") is not None
                               else d if isinstance(d, str) else "Ønsket kunne ikke sendes. Prøv igen om lidt.")}
    return {"on": True, "admin": admin, **bret.liste(uid, pid, admin), **ud}


@router.post("/mine")
async def r_mine(req: Request):
    """Kundens egne ønsker med fremdrift og tid til Plex (guiden spørger ca. hvert 30. sekund, mens vinduet er åbent)."""
    kob._check(req)
    b = await req.json()
    c, acc = _cust(b)
    pid = acc["plex_user_id"]
    sid = konto._seerr_id(pid)
    out = []
    if sid:
        try:
            res = (oensker._sx("GET", f"/user/{sid}/requests", params={"take": 20, "skip": 0}) or {}).get("results") or []
        except Exception as e:
            if D.get("log"):
                D["log"].warning("Find og ønsk: kunne ikke hente ønsker (%s)", e)
            res = []
        s = settings()
        res.sort(key=lambda r: r.get("createdAt") or "", reverse=True)
        for r in res[:8]:
            if r.get("status") == 3:
                continue
            m = r.get("media") or {}
            ready = beskeder._ready(r)
            if ready and (_now() - (_parse(r.get("updatedAt")) or _now())).days > 3:
                continue
            fw = kunder.one("SELECT * FROM f_wish WHERE request_id=?", (r.get("id"),)) if r.get("id") else None
            cached = find_spor.PROG.get(r.get("id"))
            fresh = 2 if cached and cached[1].get("phase") == "hentes" else \
                5 if cached and (cached[1].get("phase") in ("plex", "server") or (cached[1].get("eta") or 999) < 90) else 45
            if cached and time.time() - cached[0] < fresh:
                p = cached[1]
            elif fw:
                try:
                    p = find_spor.track(fw, r)
                    find_spor.PROG[r["id"]] = (time.time(), p)
                except Exception:
                    p = progress(r, s)
            else:
                p = progress(r, s)
            out.append({"id": r.get("id"), "title": beskeder._title(r.get("type"), m.get("tmdbId")) or "Ukendt titel",
                        "what": "Serie" + beskeder._season_text(r) if r.get("type") == "tv" else "Film",
                        "type": "tv" if r.get("type") == "tv" else "movie", "tmdb": m.get("tmdbId"), **p,
                        # 2.19.0: "Fortryd ønsket" kun før hentningen (Jespers valg A) – Fangarr tjekker igen ved fjern
                        "can_cancel": m.get("status") not in (4, 5) and (p.get("phase") in ("finder", "soeger") or
                                      (p.get("phase") == "hentes" and (p.get("noseed") or not p.get("percent"))))})
    return {"wishes": out, "left": _left(c, acc), "open": bool(settings()["open"]),
            "first_name": beskeder.first_name(c["name"]) or ""}   # 2.22.6: hilsenen på forsiden


def _utc(v):
    """ISO-tid (med eller uden zone – uden zone = serverens tid) → UTC."""
    try:
        dt = datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return (dt if dt.tzinfo else dt.astimezone()).astimezone(datetime.timezone.utc)


def bell(c, acc, days=14):
    """2.20.0 – klokken i guiden (Jespers valg a, c, d): ønsker klar i Plex, svar på henvendelser og nyt fra kalenderen.
    Kun kundens egne ting. Nyhederne lægger guiden selv til."""
    from . import foelg, henvend
    pid = acc["plex_user_id"]
    cut = _now() - datetime.timedelta(days=days)
    out = []
    for w in kunder.rows("SELECT request_id, kind, tmdb, ready_at FROM f_wish WHERE plex_user_id=? AND ready_at IS NOT NULL"
                         " ORDER BY ready_at DESC LIMIT 20", (pid,)):
        at = _utc(w["ready_at"])
        if not at or at < cut:
            continue
        try:
            t = beskeder._title(w["kind"], w["tmdb"]) or ""
        except Exception:
            t = ""
        out.append({"id": f"klar:{w['request_id']}", "kind": "klar", "title": (t or "Dit ønske") + " er klar i Plex", "text": "Dit ønske", "at": _iso(at),
                    "act": {"wish": w["request_id"]}})
    for g in kunder.rows("SELECT id, film, tv, created FROM s_buy WHERE plex_user_id=? AND gift=1 ORDER BY id DESC LIMIT 10", (pid,)):
        at = _utc(g["created"])
        if not at or at < cut:
            continue
        n = int(g["film"] or 0) + int(g["tv"] or 0)
        parts = [f"{g['film']} film"] * bool(g["film"]) + [f"{g['tv']} sæson{'er' if g['tv'] != 1 else ''}"] * bool(g["tv"])
        out.append({"id": f"gave:{g['id']}", "kind": "gave", "title": f"Du har fået {n} ekstra ønske{'r' if n != 1 else ''} 🎁",
                    "text": " og ".join(parts) + " – fra Stream365", "at": _iso(at), "act": {"find": 1}})
    try:
        out += point.bell(c["id"], cut)      # 3.0.0: omregning, velkomstpoint, gaver og køb af Stream-point
    except Exception:
        pass
    what = {"fejl": "fejlmelding", "ven": "henvisning", "aendring": "ønskede ændring"}
    for r in kunder.rows("SELECT * FROM g_msg WHERE customer_id=? AND handled_at IS NOT NULL ORDER BY handled_at DESC LIMIT 20", (c["id"],)):
        at = _utc(r["handled_at"])
        if not at or at < cut or r["kind"] not in what:
            continue
        st = henvend.STATUS[r["kind"]].get(r["status"], ("", ""))[1]
        try:
            d = json.loads(r["data"] or "{}")
        except ValueError:
            d = {}
        sub = d.get("title") or d.get("name") or d.get("label") or ""
        out.append({"id": f"svar:{r['id']}:{r['status']}", "kind": "svar", "title": ("Svar på din " if r["reply"] else "Status på din ") + what[r["kind"]],
                    "text": (r["reply"] or st) + (f" · {sub}" if sub and not r["reply"] else ""), "at": _iso(at), "act": {"konto": 1}})
    try:
        out += foelg.events(pid, days)
    except Exception:
        pass
    out.sort(key=lambda x: x["at"], reverse=True)
    return out[:20]


@router.post("/klokke")
async def r_klokke(req: Request):
    kob._check(req)
    b = await req.json()
    c, acc = _cust(b)
    return {"items": bell(c, acc)}


# ---------------------------------------------------------------- Fangarr: Guide › Find og ønsk

def _admin_row(x):
    c = kunder.one("SELECT name FROM k_customers WHERE id=?", (x["customer_id"],))
    a, b = _parse(x["created"]), _parse(x["ready_at"])
    try:
        t = beskeder._title(x["kind"], x["tmdb"]) or ""
    except Exception:
        t = ""
    se = json.loads(x["seasons"] or "[]")
    return {"created": x["created"], "customer": c["name"] if c else "", "title": t + (" – sæson " + ", ".join(map(str, se)) if se else ""),
            "est": x["est_seconds"], "real": int((b - a).total_seconds()) if a and b else None}


@admin.get("")
def a_get():
    n = kunder.one("SELECT COUNT(*) n, COALESCE(SUM(found),0) f FROM f_avail")
    w = kunder.rows("SELECT * FROM f_wish ORDER BY created DESC LIMIT 15")
    done = [x for x in kunder.rows("SELECT created, ready_at, est_seconds FROM f_wish WHERE ready_at IS NOT NULL ORDER BY created DESC LIMIT 50")]
    real = [(_parse(x["ready_at"]) - _parse(x["created"])).total_seconds() for x in done if _parse(x["ready_at"]) and _parse(x["created"])]
    from . import forslag
    try:
        fs = forslag.status()
    except Exception:
        fs = {}
    return {"settings": settings(), "prowlarr": prowlarr_ok(), "forslag": fs, "plexvis": find_spor.plexvis.status(), "checked": n["n"], "found": n["f"],
            "wishes": [_admin_row(x) for x in w],
            "avg_real": int(sorted(real)[len(real) // 2]) if real else None, "n_real": len(real),
            "post": {"dansk": learned_post(True), "oversat": learned_post(False),
                     "n_dansk": kunder.one("SELECT COUNT(*) n FROM f_wish WHERE dansk=1 AND dl_done_at IS NOT NULL AND ready_at IS NOT NULL")["n"],
                     "n_oversat": kunder.one("SELECT COUNT(*) n FROM f_wish WHERE dansk=0 AND dl_done_at IS NOT NULL AND ready_at IS NOT NULL")["n"]}}


@admin.put("/settings")
async def a_settings(req: Request):
    b = await req.json()
    s = settings()
    for k, v in DEFAULTS.items():
        if k in b:
            if isinstance(v, bool):
                s[k] = bool(b[k])
            elif isinstance(v, (int, float)):
                try:
                    s[k] = max(0, float(b[k]) if isinstance(v, float) else int(b[k]))
                except (TypeError, ValueError):
                    raise HTTPException(400, f"{k} skal være et tal") from None
            elif k == "forslag_foerst":
                s[k] = str(b[k] or "")[:6000]
            else:
                s[k] = re.sub(r"[^a-z,]", "", str(b[k]).lower())
    old_first = settings().get("forslag_foerst") or ""
    D["kv_set"](SETTINGS_KEY, s)
    if (s.get("forslag_foerst") or "") != old_first:
        from . import forslag
        forslag.build_first()       # beregn deres forslag med det samme (i baggrunden)
    return a_get()


@admin.post("/glem")
def a_forget():
    """Glem alle Prowlarr-svar, så titlerne søges igen."""
    kunder.run("DELETE FROM f_avail")
    return a_get()


# ---------------------------------------------------------------- 2.9.0: mens du venter

_EXTRA = {}          # (kind, tmdb) -> (time.time(), data)
EXTRA_HOURS = 6


def _mio(v):
    v = float(v or 0)
    return f"{v / 10**6:.0f} mio. dollars" if v >= 10**6 else ""


def _on_plex(items, limit=6, skip=None):
    out = []
    for r in items or []:
        mi = r.get("mediaInfo") or {}
        kind = r.get("mediaType") or ("tv" if r.get("firstAirDate") or r.get("name") else "movie")
        if mi.get("status") != 5 or kind not in ("movie", "tv") or (kind, r.get("id")) == skip:
            continue
        if any(x["id"] == r.get("id") and x["type"] == kind for x in out):
            continue
        out.append({"type": kind, "id": r.get("id"), "title": r.get("title") or r.get("name") or "",
                    "year": (r.get("releaseDate") or r.get("firstAirDate") or "")[:4],
                    "poster": (IMG + "w185" + r["posterPath"]) if r.get("posterPath") else ""})
        if len(out) >= limit:
            break
    return out


def extra(kind, tmdb):
    """Det, kunden kan kigge på, mens titlen hentes: "Vidste du?", "Også med … på Stream365", "Mens du venter, kan du
    se …" (kun titler, der allerede ligger i Plex), filmserien og billeder. Intet om andre brugere."""
    key = (kind, int(tmdb))
    hit = _EXTRA.get(key)
    if hit and time.time() - hit[0] < EXTRA_HOURS * 3600:
        return hit[1]
    d = _sx(f"/{kind}/{int(tmdb)}", language="da") or {}
    facts = []
    crew = (d.get("credits") or {}).get("crew") or []
    if kind == "movie":
        dirs = [c.get("name") for c in crew if c.get("job") == "Director"][:2]
        if dirs:
            facts.append("Instrueret af " + " og ".join(dirs) + ".")
        theat, digi = _release_dates(d)
        if theat:
            facts.append(f"Havde premiere i biografen {theat.day}. {MONTHS[theat.month - 1]} {theat.year}.")
        if _mio(d.get("budget")) and _mio(d.get("revenue")):
            facts.append(f"Kostede ca. {_mio(d.get('budget'))} at lave og tjente {_mio(d.get('revenue'))} i biografen.")
    else:
        made = [c.get("name") for c in d.get("createdBy") or []][:2]
        if made:
            facts.append("Skabt af " + " og ".join(made) + ".")
        n, net = d.get("numberOfSeasons"), ((d.get("networks") or [{}])[0] or {}).get("name")
        if n:
            facts.append(f"{n} sæson{'er' if n != 1 else ''}" + (f" – oprindeligt vist på {net}." if net else "."))
    rating = []
    try:
        rc = _sx(f"/{kind}/{int(tmdb)}/" + ("ratingscombined" if kind == "movie" else "ratings")) or {}
        imdb = (rc.get("imdb") or {}).get("criticsScore")
        rt = (rc.get("rt") or rc).get("criticsScore")
        if imdb:
            rating.append(f"{str(round(float(imdb), 1)).replace('.', ',')} på IMDb")
        if rt:
            rating.append(f"{int(rt)} % på Rotten Tomatoes")
    except Exception:
        pass
    if not rating and d.get("voteAverage"):
        rating.append(f"{str(round(float(d['voteAverage']), 1)).replace('.', ',')} ud af 10 hos TMDB")
    if rating:
        facts.append(" · ".join(rating) + ".")
    if d.get("tagline"):
        facts.append(f"Filmens slogan: “{d['tagline']}”" if kind == "movie" else f"Seriens slogan: “{d['tagline']}”")
    facts += _more_facts(kind, d)
    cast = ((d.get("credits") or {}).get("cast") or [])[:4]
    also = None
    for c in cast:
        try:
            cc = _sx(f"/person/{c['id']}/combined_credits", language="da") or {}
        except Exception:
            continue
        titles = _on_plex(cc.get("cast"), 6, skip=(kind, int(tmdb)))
        if len(titles) >= 2:
            also = {"name": c.get("name"), "photo": (IMG + "w185" + c["profilePath"]) if c.get("profilePath") else "", "titles": titles}
            break
    similar = []
    for path in ("recommendations", "similar"):
        try:
            res = (_sx(f"/{kind}/{int(tmdb)}/{path}", language="da", page=1) or {}).get("results") or []
        except Exception:
            res = []
        similar += [x for x in _on_plex(res, 6, skip=(kind, int(tmdb))) if not any(y["id"] == x["id"] for y in similar)]
        if len(similar) >= 6:
            break
    coll = None
    cid = (d.get("collection") or {}).get("id")
    if kind == "movie" and cid:
        try:
            cd = _sx(f"/collection/{int(cid)}", language="da") or {}
            parts = sorted(cd.get("parts") or [], key=lambda p: p.get("releaseDate") or "9999")
            coll = {"name": cd.get("name") or "", "parts": [
                {"n": i + 1, "id": p.get("id"), "title": p.get("title") or "", "year": (p.get("releaseDate") or "")[:4],
                 "state": "denne" if p.get("id") == int(tmdb) else "plex" if (p.get("mediaInfo") or {}).get("status") == 5
                 else "paavej" if (p.get("mediaInfo") or {}).get("status") in (2, 3, 4) else "kan"}
                for i, p in enumerate(parts[:8])]}
        except Exception:
            coll = None
    out = {"facts": facts[:10], "runtime": d.get("runtime") or (d.get("episodeRunTime") or [None])[0],
           "backdrops": [IMG + "w780" + d["backdropPath"]] if d.get("backdropPath") else [],
           "also": also, "similar": similar[:6], "collection": coll}
    _EXTRA[key] = (time.time(), out)
    return out


LANG = {"da": "dansk", "sv": "svensk", "no": "norsk", "nb": "norsk", "en": "engelsk", "de": "tysk", "fr": "fransk", "es": "spansk",
        "it": "italiensk", "ja": "japansk", "ko": "koreansk", "zh": "kinesisk", "fi": "finsk", "is": "islandsk", "nl": "hollandsk",
        "pt": "portugisisk", "ru": "russisk", "pl": "polsk", "hi": "hindi", "tr": "tyrkisk", "ar": "arabisk", "th": "thai",
        "cn": "kantonesisk", "uk": "ukrainsk", "cs": "tjekkisk", "el": "græsk", "he": "hebraisk", "id": "indonesisk"}
COUNTRY = {"DK": "Danmark", "SE": "Sverige", "NO": "Norge", "US": "USA", "GB": "Storbritannien", "DE": "Tyskland", "FR": "Frankrig",
           "FI": "Finland", "IS": "Island", "ES": "Spanien", "IT": "Italien", "CA": "Canada", "AU": "Australien", "JP": "Japan", "KR": "Sydkorea"}


def _names(xs, n=3):
    xs = [x for x in xs if x][:n]
    return ", ".join(xs[:-1]) + " og " + xs[-1] if len(xs) > 1 else (xs[0] if xs else "")


def _more_facts(kind, d):
    """Flere "Vidste du?" ud fra det, TMDB (via Seerr) har om titlen – så også mindre, nordiske film får nogle."""
    out = []
    crew = (d.get("credits") or {}).get("crew") or []
    cast = (d.get("credits") or {}).get("cast") or []
    if cast:
        out.append("Med " + _names([c.get("name") for c in cast], 3) + " i de store roller.")
    novel = [c.get("name") for c in crew if c.get("job") in ("Novel", "Book", "Author")]
    writers = [c.get("name") for c in crew if c.get("job") in ("Screenplay", "Writer")]
    if novel:
        out.append("Bygger på en roman af " + _names(novel, 2) + ".")
    elif writers:
        out.append("Manuskriptet er skrevet af " + _names(list(dict.fromkeys(writers)), 2) + ".")
    music = [c.get("name") for c in crew if c.get("job") in ("Original Music Composer", "Music")]
    if music:
        out.append("Musikken er komponeret af " + _names(list(dict.fromkeys(music)), 2) + ".")
    orig, lang = d.get("originalTitle") or d.get("originalName") or "", LANG.get(d.get("originalLanguage") or "")
    title = d.get("title") or d.get("name") or ""
    if orig and orig != title:
        out.append(f"Originaltitlen er “{orig}”" + (f" – den er på {lang}." if lang else "."))
    countries = [COUNTRY.get(c.get("iso_3166_1"), c.get("name")) for c in d.get("productionCountries") or []]
    if countries:
        out.append(("Optaget" if kind == "movie" else "Produceret") + " i " + _names(countries, 3)
                   + (f" og indspillet på {lang}." if lang and not (orig and orig != title) else "."))
    comp = [c.get("name") for c in d.get("productionCompanies") or []]
    if comp:
        out.append("Produceret af " + _names(comp, 2) + ".")
    genres = [g.get("name") for g in d.get("genres") or []]
    if len(genres) >= 2:
        out.append("Genre: " + _names(genres, 3).lower().capitalize() + ".")
    kw = [k.get("name") for k in d.get("keywords") or [] if k.get("name")]
    if kw:
        out.append("Nøgleord: " + ", ".join(kw[:4]) + ".")
    if (d.get("collection") or {}).get("name"):
        out.append(f"Er en del af {d['collection']['name']}.")
    return out


MONTHS = ["januar", "februar", "marts", "april", "maj", "juni", "juli", "august", "september", "oktober", "november", "december"]


_PEPS = {}
PEPS_SEK = 300


def plex_episodes(tmdb, names):
    """Afsnittene, der ligger i vores Plex: {sæson: {afsnit: titel}}. None, hvis Plex ikke svarer (så vises det gamle)."""
    key = int(tmdb)
    hit = _PEPS.get(key)
    if hit and time.time() - hit[0] < PEPS_SEK:
        return hit[1]
    out = {}
    try:
        for n in names:
            h = find_spor.plex_find("tv", key, n)
            if not h:
                continue
            mc = find_spor._plex_get(f"/library/metadata/{h['key']}/allLeaves") or {}
            for e in mc.get("Metadata") or []:
                sn, en = e.get("parentIndex"), e.get("index")
                if sn is not None and en is not None:
                    out.setdefault(int(sn), {})[int(en)] = e.get("title") or ""
            break
    except Exception:
        return None
    _PEPS[key] = (time.time(), out)
    return out


def _title_names(d):
    out = []
    for n in (d.get("title"), d.get("name"), d.get("originalTitle"), d.get("originalName")):
        if n and n not in out:
            out.append(n)
    return out


def season_episodes(tmdb, n):
    """Afsnittene i én sæson med "ligger i Plex" – til guidens "Vis afsnit"."""
    d = _sx(f"/tv/{int(tmdb)}", language="da") or {}
    peps = (plex_episodes(tmdb, _title_names(d)) or {}).get(int(n), {})
    sd = _sx(f"/tv/{int(tmdb)}/season/{int(n)}", language="da") or {}
    eps, seen = [], set()
    for e in sd.get("episodes") or []:
        en = e.get("episodeNumber")
        if en is None:
            continue
        seen.add(int(en))
        eps.append({"n": int(en), "title": peps.get(int(en)) or e.get("name") or "", "plex": int(en) in peps,
                    "date": e.get("airDate") or ""})
    for en, t in peps.items():
        if en not in seen:
            eps.append({"n": en, "title": t, "plex": True, "date": ""})
    eps.sort(key=lambda x: x["n"])
    return {"season": int(n), "episodes": eps, "inplex": len(peps)}


def plex_guid(kind, tmdb):
    """Titlens plex://-id (til kundens watchlist) – fundet i vores eget Plex på TMDB-id'et (dansk og original titel)."""
    d = _sx(f"/{kind}/{int(tmdb)}", language="da") or {}
    for n in _title_names(d):
        hit = find_spor.plex_find(kind, int(tmdb), n)
        if hit:
            g = hit.get("guid") or ((find_spor._plex_get(f"/library/metadata/{hit['key']}") or {}).get("Metadata") or [{}])[0].get("guid") or ""
            if g.startswith("plex://"):
                return g
    return ""


# ---------------------------------------------------------------- 3.57.0: Plex watchlist pr. profil
# Plex har kun én watchlist pr. konto. Det, en profil selv lægger på fra guiden, huskes her pr. profil, så hver person i hjemmet kun ser
# (og kan fjerne) sit eget. Kun kontoens admin (hovedprofilen, eller kontoen selv, når Buddy ikke er slået til) ser hele Plex-watchlisten.

def _wl_master(uid, pid):
    from .buddy import guide as bguide, profil
    if not bguide.er_til(uid):
        return True
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    return any(p["id"] == pid and p["master"] for p in profil.liste(uid))


def _wl_pid(uid, pid):
    from .buddy import guide as bguide, profil
    if not bguide.er_til(uid):
        return 0
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    return pid if profil.findes(uid, pid) else None


@router.post("/wl")
async def r_wl(req: Request):
    kob._check(req)
    b = await req.json()
    try:
        uid = int(b.get("uid") or 0)
    except (TypeError, ValueError):
        uid = 0
    hvad = b.get("hvad") or "liste"
    if not uid:
        raise HTTPException(400, "Ugyldig forespørgsel.")
    pid = _wl_pid(uid, b.get("pid"))
    if hvad == "master":
        return {"master": _wl_master(uid, b.get("pid"))}
    if pid is None:
        return {"items": [], "master": False}
    if hvad in ("tilfoej", "fjern"):
        try:
            kind, tmdb = b.get("type"), int(b.get("id"))
        except (TypeError, ValueError):
            raise HTTPException(400, "Ugyldig forespørgsel.") from None
        if kind not in ("movie", "tv"):
            raise HTTPException(400, "Ugyldig forespørgsel.")
        if hvad == "fjern":
            kunder.run("DELETE FROM g_wl WHERE uid=? AND pid=? AND kind=? AND tmdb=?", (uid, pid, kind, tmdb))
        elif kunder.one("SELECT COUNT(*) n FROM g_wl WHERE uid=? AND pid=?", (uid, pid))["n"] >= WL_MAX:
            raise HTTPException(409, f"Din liste er fuld (højst {WL_MAX} titler). Fjern nogle først.")
        else:
            d = {}
            try:
                d = _sx(f"/{kind}/{tmdb}", language="da") or {}
            except Exception:
                pass
            title = d.get("title") or d.get("name") or str(b.get("title") or "")[:120]
            year = (d.get("releaseDate") or d.get("firstAirDate") or str(b.get("year") or ""))[:4]
            poster = (IMG + "w185" + d["posterPath"]) if d.get("posterPath") else ""
            kunder.run("INSERT OR REPLACE INTO g_wl (uid, pid, kind, tmdb, title, year, poster, at) VALUES (?,?,?,?,?,?,?,?)",
                       (uid, pid, kind, tmdb, title, year, poster, datetime.datetime.now().isoformat(timespec="seconds")))
    rows = kunder.rows("SELECT kind, tmdb, title, year, poster FROM g_wl WHERE uid=? AND pid=? ORDER BY at DESC", (uid, pid))
    ud = {"items": [{"type": r["kind"], "id": r["tmdb"], "title": r["title"], "year": r["year"], "poster": r["poster"]} for r in rows],
          "master": _wl_master(uid, b.get("pid"))}
    if hvad in ("andre", "fjern"):
        # review 11. dec.: Plex har én watchlist pr. konto – har en anden profil i hjemmet også lagt titlen på, må den ikke fjernes i Plex
        try:
            k2, t2 = b.get("type"), int(b.get("id"))
            ud["andre"] = bool(kunder.one("SELECT 1 x FROM g_wl WHERE uid=? AND pid<>? AND kind=? AND tmdb=?", (uid, pid, k2, t2)))
        except (TypeError, ValueError):
            ud["andre"] = False
    return ud


@router.post("/season")
async def r_season(req: Request):
    kob._check(req)
    b = await req.json()
    _cust(b)
    try:
        tmdb, n = int(b.get("id")), int(b.get("n"))
    except (TypeError, ValueError):
        raise HTTPException(400, "Ugyldig forespørgsel.") from None
    try:
        return season_episodes(tmdb, n)
    except httpx.HTTPError:
        raise HTTPException(503, "Kan ikke hentes lige nu.") from None


@router.post("/forslag")
async def r_forslag(req: Request):
    kob._check(req)
    b = await req.json()
    c, acc = _cust(b)
    from . import forslag
    try:
        return forslag.rows_for(int(b.get("uid")), b.get("genre"))
    except Exception:
        return {"rows": [], "genres": [], "ready": False}


@router.get("/ikon/{sid}")
def r_ikon(sid: int, req: Request):
    """3.40.0: en hyldes uploadede ikon som billede. Guiden henter det her og giver det videre til kundens browser, som gemmer det."""
    kob._check(req)
    from fastapi.responses import Response
    from . import hylder
    typ, data = hylder.icon_bytes(sid)
    if not data:
        raise HTTPException(404, "Not Found")
    return Response(content=data, media_type=typ, headers={"Cache-Control": "no-store"})


@router.post("/hylder")
async def r_hylder(req: Request):
    """3.4.0: forsidens hylder til kunden (guiden lægger kundens egen rækkefølge og slåede-fra hylder ovenpå)."""
    kob._check(req)
    b = await req.json()
    c, acc = _cust(b)
    from . import hylder
    try:
        svar = hylder.for_guide(int(b.get("uid")), c, hide=b.get("hide", True) is not False)
    except Exception:
        return {"shelves": []}
    from .buddy import forside, guide as bguide
    try:      # 3.35.0: guiden skal vide, at kontoen har Buddy, også før profilen er valgt (linjen under søgefeltet vises ikke for de konti)
        if bguide.er_til(int(b.get("uid"))):
            svar = {**svar, "buddy_konto": True}
    except Exception:
        pass
    if b.get("pid") is None:
        return svar
    # 3.33.0: konti med Buddy får profilens egne hylder øverst, og de gamle hylder, der ikke bygger på profilen, skjules (app/buddy/forside.py)
    return forside.for_guiden(int(b.get("uid")), b.get("pid"), svar, {s["id"]: s["source"] for s in hylder.shelves()},
                              sete=hylder._seen_set if b.get("hide", True) is not False else None, nyt=lambda: hylder.plex_new(forside.NYT_DAGE, size=forside.NYT_HENT), nye=hylder.nye_titler)


@router.post("/ligner")
async def r_ligner(req: Request):
    kob._check(req)
    b = await req.json()
    _cust(b)
    if b.get("type") not in ("movie", "tv"):
        raise HTTPException(400, "Ugyldig forespørgsel.")
    from . import forslag
    try:
        return forslag.ligner(b["type"], int(b.get("id")))
    except (TypeError, ValueError):
        raise HTTPException(400, "Ugyldig forespørgsel.") from None
    except Exception:
        return {"items": []}


@router.post("/person")
async def r_person(req: Request):
    kob._check(req)
    b = await req.json()
    _cust(b)
    try:
        return person(int(b.get("id")))
    except (TypeError, ValueError):
        raise HTTPException(400, "Ugyldig forespørgsel.") from None
    except httpx.HTTPError:
        raise HTTPException(503, "Kan ikke hentes lige nu.") from None


@router.post("/follow")
async def r_follow(req: Request):
    """2.14.0: Giv mig besked – følg en titel (eller stop)."""
    kob._check(req)
    b = await req.json()
    c, acc = _cust(b)
    from . import foelg
    try:
        ok = foelg.toggle(acc["plex_user_id"], b.get("type"), int(b.get("id")), b.get("title"), bool(b.get("on")))
    except (TypeError, ValueError):
        raise HTTPException(400, "Ugyldig forespørgsel.") from None
    if not ok:
        raise HTTPException(409, f"Du følger allerede {foelg.MAX_PER_CUSTOMER} titler. Stop med at følge nogle først.")
    return {"following": foelg.following(acc["plex_user_id"], b.get("type"), int(b.get("id")))}


@router.post("/kalender")
async def r_kalender(req: Request):
    kob._check(req)
    b = await req.json()
    c, acc = _cust(b)
    from . import foelg
    return {"follows": foelg.items(acc["plex_user_id"])}


@router.post("/plexguid")
async def r_plexguid(req: Request):
    kob._check(req)
    b = await req.json()
    if b.get("type") not in ("movie", "tv"):
        raise HTTPException(400, "Ugyldig forespørgsel.")
    try:
        g = plex_guid(b["type"], int(b.get("id")))
    except (TypeError, ValueError):
        raise HTTPException(400, "Ugyldig forespørgsel.") from None
    except httpx.HTTPError:
        raise HTTPException(503, "Kan ikke hentes lige nu.") from None
    if not g:
        raise HTTPException(404, "Ikke i Plex.")
    return {"guid": g}


@router.post("/extra")
async def r_extra(req: Request):
    kob._check(req)
    b = await req.json()
    _cust(b)
    if b.get("type") not in ("movie", "tv"):
        raise HTTPException(400, "Ugyldig forespørgsel.")
    try:
        return extra(b["type"], int(b.get("id")))
    except (TypeError, ValueError):
        raise HTTPException(400, "Ugyldig forespørgsel.") from None
    except httpx.HTTPError:
        raise HTTPException(503, "Kan ikke hentes lige nu.") from None
