"""Find og ønsk – præcis sporing af ønsker fra guiden (Fangarr 2.8.2).

Kunden følger sit ønske trin for trin i guiden, og tiden til Plex skal være så præcis som muligt (Jesper, 29. nov.):

  1. Ønsket                       – Seerr
  2. Vi finder den bedste udgave  – radarr/sonarr2 (ingen i køen endnu)
  3. Hentes · 63 % · 16,6 MB/s    – radarr/sonarr2-køen + qBittorrent (rigtig hastighed og resttid)
  4. Lægges på serveren           – radarr/sonarr2 (hentet, venter på import)
  5. Danske tekster               – Oversætteren: søger dansk / venter på dansk / oversætter fra engelsk / klar
  6. Lægges i Plex                – Oversætteren har vist filen, Plex scanner mappen
  7. Klar i Plex                  – Plex selv (ikke Seerr, som kun tjekker hvert 5. minut)

Et baggrundsjob følger alle aktive ønsker fra guiden hvert 20. sekund – også når kunden ikke har guiden åben – så
tidspunkterne gemmes til at lære af (tabel f_wish), og så Oversætteren bedes gå i gang med det samme ("rush": forrest i
køen og uden batch), så snart filen er lagt på serveren.

Kan Oversætteren hverken finde danske eller engelske tekster, vises titlen IKKE i Plex før tid (Jespers regel: intet på
Plex uden danske tekster). Jesper får én besked i Stream365 Drift (kun titel og kundens navn) og "i orden igen", når den
ligger i Plex; kunden får at vide, at der ikke kan laves tekster, og at filmen er forsinket.
"""
import datetime
import json
import os
import sys
import threading
import time
import urllib.parse

import httpx

from . import beskeder, find, kunder, oensker, plexvis, trackere

D = {}          # main.py: telegram, ov_get, ov_post, ov_enabled, plex_url, plex_token, log
PROG = {}       # request_id -> (time.time(), fremdrift) – udfyldes af baggrundsjobbet
EVERY = 20
NO_TEXT = ("ingen engelsk tekstkilde",)
_plex = {"machine": None, "at": 0.0}
_seerr_scan = [0.0]
STEPS = [("oensket", "Ønsket"), ("finder", "Vi finder den bedste udgave"), ("hentes", "Hentes"),
         ("server", "Lægges på serveren"), ("tekster", "Danske tekster"), ("plex", "Lægges i Plex"), ("klar", "Klar i Plex")]


def setup(**deps):
    D.update(deps)


def init():
    for col in ("rushed_at TEXT", "tr_start_at TEXT", "tr_done_at TEXT", "notext_at TEXT", "shown_at TEXT",
                "plex_key TEXT", "plex_lib TEXT", "info TEXT"):
        try:
            kunder.run(f"ALTER TABLE f_wish ADD COLUMN {col}")
        except Exception:
            pass
    if "pytest" not in sys.modules:
        threading.Thread(target=_loop, name="find-spor", daemon=True).start()


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def _iso(dt=None):
    return (dt or _now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(v):
    return find._parse(v)


def _since(v):
    t = _parse(v)
    return max(0, int((_now() - t).total_seconds())) if t else 0


def _set(rid, **cols):
    if cols:
        kunder.run("UPDATE f_wish SET " + ", ".join(f"{k}=?" for k in cols) + " WHERE request_id=?", (*cols.values(), rid))


# ---------------------------------------------------------------- kilder

def _ov(path, **params):
    if not (D.get("ov_enabled") and D["ov_enabled"]()):
        return None
    try:
        return D["ov_get"](path, params or None)
    except Exception:
        return None


def _qbit(hashes):
    """{hash: torrent} fra qBittorrent for de givne hashes (tom, hvis qBittorrent ikke er sat op)."""
    if not hashes or not trackere.enabled():
        return {}
    try:
        with httpx.Client(timeout=10) as c:
            if trackere._s.get("cookie"):
                c.cookies.set(*trackere._s["cookie"])
            url = trackere.QBIT_URL + "/api/v2/torrents/info"
            p = {"hashes": "|".join(h.lower() for h in hashes)}
            r = c.get(url, params=p, headers={"Referer": trackere.QBIT_URL})
            if r.status_code in (401, 403):
                trackere._login(c)
                c.cookies.set(*trackere._s["cookie"])
                r = c.get(url, params=p, headers={"Referer": trackere.QBIT_URL})
            r.raise_for_status()
            return {t["hash"].lower(): t for t in r.json()}
    except Exception:
        return {}


def _plex_get(path, **params):
    url, tok = D.get("plex_url"), D.get("plex_token")
    if not (url and tok):
        return None
    r = httpx.get(url + path, params=params, headers={"X-Plex-Token": tok, "Accept": "application/json"}, timeout=10)
    r.raise_for_status()
    return r.json().get("MediaContainer") or {}


def plex_find(kind, tmdb, title):
    """Find titlen i Plex ud fra TMDB-id'et: {'key', 'library'} eller None."""
    if not title:
        return None
    try:
        mc = _plex_get("/hubs/search", query=title, includeGuids=1, limit=10) or {}
    except Exception:
        return None
    want = "show" if kind == "tv" else "movie"
    for hub in mc.get("Hub") or []:
        for m in hub.get("Metadata") or []:
            if m.get("type") == want and any(g.get("id") == f"tmdb://{tmdb}" for g in m.get("Guid") or []):
                return {"key": str(m.get("ratingKey")), "library": m.get("librarySectionTitle") or "",
                        "guid": m.get("guid") or ""}
    return None


_sec = {"list": None, "at": 0.0}


def _sections():
    if not _sec["list"] or time.time() - _sec["at"] > 600:
        _sec["list"] = (_plex_get("/library/sections") or {}).get("Directory") or []
        _sec["at"] = time.time()
    return _sec["list"]


def _section_for(folder):
    """Biblioteket, hvis mappe indeholder filen (den længste sti vinder) – samme regel som Oversætteren."""
    best, best_len = None, -1
    for sec in _sections():
        for loc in sec.get("Location") or []:
            root = (loc.get("path") or "").rstrip("/")
            if root and (folder == root or folder.startswith(root + "/")) and len(root) > best_len:
                best, best_len = sec, len(root)
    return best


def _plex_files(key, typ, size):
    """{fil: titel} for de senest tilføjede film (type 1) eller afsnit (type 4) i et bibliotek."""
    mc = _plex_get(f"/library/sections/{key}/all", type=typ, sort="addedAt:desc",
                   **{"X-Plex-Container-Start": 0, "X-Plex-Container-Size": size}) or {}
    out = {}
    for m in mc.get("Metadata") or []:
        for med in m.get("Media") or []:
            for part in med.get("Part") or []:
                if part.get("file"):
                    out[part["file"]] = m
    return out


def _paths(kind, ext, want):
    """Filerne (stierne) fra radarr/sonarr2 for ønsket."""
    if kind == "movie":
        mv = find._arr_get("movie", f"/movie/{ext}") or {}
        return [x for x in [(mv.get("movieFile") or {}).get("path")] if x]
    files = find._arr_get("tv", "/episodefile", seriesId=ext) or []
    return [f.get("path") for f in files if f.get("seasonNumber") in want and f.get("path")]


RESCAN_AFTER = 62     # sek. efter Oversætteren viste filen: Mediabox' rclone husker mappelister i 1 min (--dir-cache-time=1m)
RESCAN_EVERY = 30
RESCAN_MAX = 6


def _plexvis(row, kind, ext, want):
    """2.9.4: Plex-hjælperen på Mediabox – frisk rclone-mappeliste + Plex-scanning med det samme (få sekunder).
    Straks, når Oversætteren har vist filen, og igen efter 15 sek., hvis Plex endnu ikke har bekræftet (højst 4 gange)."""
    if not plexvis.enabled():
        return
    info = _info(row)
    n = int(info.get("pv") or 0)
    if n >= 4 or (info.get("pv_at") and _since(info["pv_at"]) < 15):
        return
    try:
        folders = sorted({os.path.dirname(x) for x in _paths(kind, ext, want)})
    except Exception:
        folders = []
    if folders:
        plexvis.show_async(folders)
    info.update(pv=n + 1, pv_at=_iso())
    _set(row["request_id"], info=json.dumps(info, ensure_ascii=False))


def _rescan(row, kind, ext, want):
    """Plex' første scanning ser ofte en gammel mappeliste (rclone på Mediabox husker den i 1 min), og Oversætterens
    egen kontrol scanner først igen efter ca. 3½ min. Fangarr beder derfor Plex scanne mappen igen 62 sek. efter og
    derefter hvert 30. sek., til Plex bekræfter filen (højst 6 gange). Målt 29. nov.: 3½ min → ca. 1 min."""
    if not D.get("plex_refresh") or _since(row["shown_at"]) < RESCAN_AFTER:
        return
    info = _info(row)
    n = int(info.get("rescans") or 0)
    if n >= RESCAN_MAX or (info.get("rescan_at") and _since(info["rescan_at"]) < RESCAN_EVERY):
        return
    try:
        folders = sorted({os.path.dirname(x) for x in _paths(kind, ext, want)})
        if folders:
            D["plex_refresh"](folders)
    except Exception:
        pass
    info.update(rescans=n + 1, rescan_at=_iso())
    _set(row["request_id"], info=json.dumps(info, ensure_ascii=False))


def plex_confirm(kind, ext, want):
    """Bekræftelse fra Plex: ligger netop filen/filerne fra radarr/sonarr2 i Plex? {'key', 'library'} eller None.
    Plex kan ikke søge på en sti, så de senest tilføjede titler i bibliotekets mappe hentes og sammenlignes."""
    if not (D.get("plex_url") and D.get("plex_token") and ext):
        return None
    try:
        pm = D.get("plex_map") or (lambda x: x)
        paths = [pm(x) for x in _paths(kind, ext, want)]
        if not paths:
            return None
        sec = _section_for(os.path.dirname(paths[0]))
        if not sec:
            return None
        got = _plex_files(sec.get("key"), 4 if kind == "tv" else 1, 300 if kind == "tv" else 100)
        hits = [got.get(x) for x in paths]
        if not all(hits):
            return None
        m = hits[0]
        key = m.get("grandparentRatingKey") if kind == "tv" else m.get("ratingKey")
        added = max(int(h.get("addedAt") or 0) for h in hits)   # hvornår Plex fik den sidste af filerne
        return {"key": str(key), "library": sec.get("title") or m.get("librarySectionTitle") or "",
                "added": datetime.datetime.fromtimestamp(added, datetime.timezone.utc) if added else None}
    except Exception:
        return None


def plex_seasons(key):
    """{sæsonnummer: antal afsnit} i Plex for en serie."""
    try:
        mc = _plex_get(f"/library/metadata/{key}/children") or {}
    except Exception:
        return {}
    return {int(m.get("index") or 0): int(m.get("leafCount") or 0) for m in mc.get("Metadata") or []}


def plex_link(key):
    if not key:
        return ""
    if not _plex["machine"] or time.time() - _plex["at"] > 3600:
        try:
            _plex["machine"] = (_plex_get("/identity") or {}).get("machineIdentifier")
            _plex["at"] = time.time()
        except Exception:
            pass
    if not _plex["machine"]:
        return ""
    return (f"https://app.plex.tv/desktop/#!/server/{_plex['machine']}/details?key="
            + urllib.parse.quote(f"/library/metadata/{key}", safe=""))


def _nudge(row, kind):
    """Bed radarr/sonarr2 tjekke færdige hentninger med det samme (RefreshMonitoredDownloads), så importen starter
    uden at vente på deres eget tjek hvert minut. Kun én gang pr. ønske."""
    info = _info(row)
    if info.get("nudged"):
        return
    inst = find._arr_inst(kind)
    if not inst:
        return
    try:
        httpx.post(inst["url"] + "/api/v3/command", headers={"X-Api-Key": inst["apikey"]},
                   json={"name": "RefreshMonitoredDownloads"}, timeout=10)
    except Exception:
        return
    info["nudged"] = _iso()
    _set(row["request_id"], info=json.dumps(info, ensure_ascii=False))


PUSH_AFTER = 60         # sek. efter ønsket: har radarr/sonarr2 ikke selv fundet noget, giver Fangarr dem udgaven (2.17.0; 60 sek. fra 2.17.1)
PUSH_TRIES = 3          # forsøg (med ca. 5 min. imellem)
PUSH_GAP = 300
DELAY_AFTER = 20 * 60   # derefter "forsinket" + én besked til Jesper


def _push(row, kind, m, title):
    """Radarr/sonarr2 fandt ikke selv en udgave (fx TL-udgaver uden IMDb-nummer): giv dem de bedste fra Prowlarr direkte
    (POST /api/v3/release/push). De tjekker stadig udgaven mod profilen. Returnerer info-dict."""
    info = _info(row)
    if info.get("pushed") or _since(row["created"]) < PUSH_AFTER:
        return info
    if int(info.get("push_tries") or 0) >= PUSH_TRIES or (info.get("push_at") and _since(info["push_at"]) < PUSH_GAP):
        return info
    inst, ext = find._arr_inst(kind), m.get("externalServiceId")
    if not inst or not ext or not find.prowlarr_ok():
        return info
    info["push_tries"] = int(info.get("push_tries") or 0) + 1
    info["push_at"] = _iso()
    why = []
    try:
        cands = find.push_candidates(kind, m.get("tmdbId"))
    except Exception as e:
        cands = []
        why.append(f"søgning fejlede ({e.__class__.__name__})")
    for rel in cands[:4]:
        body = {"title": rel.get("title"), "downloadUrl": rel.get("downloadUrl") or rel.get("magnetUrl"), "protocol": "torrent",
                "publishDate": rel.get("publishDate"), "indexer": rel.get("indexer"), "size": rel.get("size")}
        body["movieId" if kind == "movie" else "seriesId"] = int(ext)
        try:
            r = httpx.post(inst["url"] + "/api/v3/release/push", headers={"X-Api-Key": inst["apikey"]}, json=body, timeout=45)
            res = r.json() if r.content else {}
            res = res[0] if isinstance(res, list) and res else res if isinstance(res, dict) else {}
        except Exception as e:
            why.append(f"{rel.get('indexer')}: {e.__class__.__name__}")
            continue
        if r.status_code < 300 and res and not res.get("rejected"):
            info["pushed"] = {"title": (rel.get("title") or "")[:160], "indexer": rel.get("indexer") or "", "at": _iso()}
            if D.get("log"):
                D["log"].info("Find og ønsk: %s – udgaven %s (%s) givet til %s", title, rel.get("title"), rel.get("indexer"), inst.get("name") or kind)
            break
        rj = "; ".join(str(x) for x in (res.get("rejections") or [])[:2]) or f"HTTP {r.status_code}"
        why.append(f"{(rel.get('title') or '')[:60]} ({rel.get('indexer')}): {rj}")
    if not info.get("pushed"):
        info["push_why"] = why[-4:] or ["ingen brugbare udgaver fundet"]
    _set(row["request_id"], info=json.dumps(info, ensure_ascii=False))
    return info


def _dead(row, kind, recs, ts, title):
    """2.21.0 (Jesper 30. nov., Van Gogh): hentningen har hentet 0 B og har ingen seedere. Efter "doed_min" minutter
    fjernes udgaven fra radarr/sonarr2's kø og blokeres (removeFromClient + blocklist) – der er intet hentet, så intet
    at seede. Radarr/sonarr2 søger selv igen, og Fangarr giver dem den næste udgave med seedere (_push).
    Returnerer None (henter fint), "venter" (ingen seedere endnu) eller "fjernet"."""
    if not ts or len(ts) < len(recs):
        return None
    if any(float(t.get("downloaded") or 0) > 0 or int(t.get("num_seeds") or 0) > 0 or float(t.get("progress") or 0) > 0 for t in ts.values()):
        info = _info(row)
        if info.pop("noseed_since", None):
            _set(row["request_id"], info=json.dumps(info, ensure_ascii=False))
        return None
    info = _info(row)
    if not info.get("noseed_since"):
        info["noseed_since"] = _iso()
        _set(row["request_id"], info=json.dumps(info, ensure_ascii=False))
    limit = max(1, float(find.settings().get("doed_min") or 5)) * 60
    if _since(info["noseed_since"]) < min(60, limit):
        return None                       # det første minut: qBittorrent er ved at finde peers
    if _since(info["noseed_since"]) < limit:
        return "venter"
    inst = find._arr_inst(kind)
    if not inst:
        return "venter"
    gone = []
    for x in recs:
        try:
            r = httpx.delete(inst["url"] + f"/api/v3/queue/{int(x['id'])}", headers={"X-Api-Key": inst["apikey"]},
                             params={"removeFromClient": "true", "blocklist": "true", "skipRedownload": "false"}, timeout=20)
            if r.status_code < 300:
                gone.append((x.get("title") or "")[:120])
        except Exception:
            continue
    if not gone:
        return "venter"
    info = _info(row)
    info.pop("noseed_since", None)
    info["dead"] = (info.get("dead") or []) + gone
    info.update(pushed=None, push_tries=0, push_at=None)   # Fangarr må give den næste udgave
    for k in ("release", "found_at", "dl_start"):           # trin 2 viser igen "vi leder", ikke den døde udgave
        info.pop(k, None)
    _set(row["request_id"], info=json.dumps(info, ensure_ascii=False))
    if D.get("log"):
        D["log"].info("Find og ønsk: %s – ingen seedere efter %d min., udgaven blokeret i %s: %s", title, int(limit // 60),
                      inst.get("name") or kind, ", ".join(gone))
    return "fjernet"


def _stuck(row, title, info):
    """Ingen hentning efter DELAY_AFTER: én besked til Jesper (og 'i orden igen', når den hentes)."""
    if info.get("stuck_at"):
        return
    info["stuck_at"] = _iso()
    _set(row["request_id"], info=json.dumps(info, ensure_ascii=False))
    if D.get("telegram"):
        c = kunder.one("SELECT name FROM k_customers WHERE id=?", (row["customer_id"],))
        D["telegram"](f"⚠️ Ønske fra guiden hentes ikke: {title}" + (f" (ønsket af {c['name']})" if c else "")
                      + ".\nHverken radarr/sonarr2 eller Fangarr har fundet en udgave, profilen godkender."
                      + ("\n" + "\n".join("• " + w for w in info.get("push_why") or []) if info.get("push_why") else "")
                      + "\nSe Interactive Search i radarr/sonarr2.")


def _wake_ov(row):
    """POST /api/wake: Oversætteren kigger efter nye importer med det samme (i stedet for op til 90 sek.). Igen efter
    45 sek., hvis den stadig ikke har set filen."""
    info = _info(row)
    if info.get("woke") and _since(info["woke"]) < 45:
        return
    if not D.get("ov_post"):
        return
    try:
        D["ov_post"]("/api/wake", {})
    except Exception:
        return
    info["woke"] = _iso()
    _set(row["request_id"], info=json.dumps(info, ensure_ascii=False))


def _seerr_rescan():
    """Bed Seerr tjekke Plex med det samme, så Seerrs status og beskeder følger med (højst hvert 2. minut)."""
    if time.time() - _seerr_scan[0] < 120:
        return
    _seerr_scan[0] = time.time()
    try:
        oensker._sx("POST", "/settings/jobs/plex-recently-added-scan/run")
    except Exception:
        pass


# ---------------------------------------------------------------- læring

def learned_translate(kind, s=None):
    """Sekunder fra Oversætteren går i gang, til teksten er klar: midterværdien af de seneste 20 (mindst 3)."""
    rows = kunder.rows("SELECT tr_start_at, tr_done_at FROM f_wish WHERE kind=? AND tr_start_at IS NOT NULL AND tr_done_at IS NOT NULL"
                       " ORDER BY tr_done_at DESC LIMIT 20", (kind,))
    vals = sorted(d for d in ((_parse(r["tr_done_at"]) - _parse(r["tr_start_at"])).total_seconds() for r in rows
                              if _parse(r["tr_done_at"]) and _parse(r["tr_start_at"])) if d >= 0)
    if len(vals) >= 3:
        return int(vals[len(vals) // 2])
    s = s or find.settings()
    return int(s["oversaet_film_min"] if kind == "movie" else s["oversaet_afsnit_min"]) * 60


# ---------------------------------------------------------------- én titel

def _steps(cur, details, done_at=None):
    ids = [k for k, _ in STEPS]
    i = ids.index(cur)
    return [{"id": k, "label": lbl, "state": "done" if n < i or cur == "klar" else "active" if n == i else "todo",
             "detail": details.get(k, ""), "at": (done_at or {}).get(k)} for n, (k, lbl) in enumerate(STEPS)]


def _no_text(w):
    return w.get("translation") == "mangler_engelsk" or (
        w.get("translation") in ("sprunget_over", "ikke_muligt", "fejlet")
        and any(x in (w.get("translation_reason") or "") for x in NO_TEXT))


def _hm(sec):
    sec = int(max(0, sec))
    return f"{sec // 60} min" if sec < 3600 else f"{sec // 3600} t {sec % 3600 // 60} min"


def total_text(sec):
    """Samlet tid fra ønske til Plex: "under 1 min", "47 min", "1 t 12 min", "1 døgn 3 t"."""
    sec = int(max(0, sec or 0))
    if sec < 60:
        return "under 1 min"
    if sec < 3600:
        return f"{sec // 60} min"
    if sec < 86400:
        m = sec % 3600 // 60
        return f"{sec // 3600} t" + (f" {m} min" if m else "")
    h = sec % 86400 // 3600
    return f"{sec // 86400} døgn" + (f" {h} t" if h else "")


def _fmt_mb(bps):
    return f"{bps / 10**6:.1f}".replace(".", ",") + " MB/s"


def _finish(row, pf, title, at, rid):
    """Klar i Plex: gem tidspunktet, giv besked hvis den var forsinket, og byg færdig-kortet."""
    if not row["ready_at"]:
        # Tidspunktet, hvor Plex fik filen (addedAt), så den samlede tid er præcis – ikke hvornår Fangarr opdagede det
        when = (pf or {}).get("added")
        when = when if when and when <= _now() and (not _parse(row["created"]) or when >= _parse(row["created"])) else _now()
        _set(rid, ready_at=_iso(when), **({"plex_key": pf["key"], "plex_lib": pf["library"]} if pf else {}))
        row = dict(row, ready_at=_iso(when))
        if row["notext_at"] and D.get("telegram"):
            D["telegram"](f"✅ I orden igen: {title} ligger nu i Plex (ønsket i guiden).")
        _seerr_rescan()
    key = (pf or {}).get("key") or row["plex_key"]
    lib = (pf or {}).get("library") or row["plex_lib"] or ""
    start, end = _parse(row["created"]), _parse(row["ready_at"]) or _now()
    total = max(0, int((end - start).total_seconds())) if start else None
    klar = " · ".join(x for x in ((f"Fra ønske til Plex: {total_text(total)}" if total is not None else ""),
                                  (f"I biblioteket {lib}" if lib else "")) if x)
    return {"phase": "klar", "eta": 0, "total": total, "steps": _steps("klar", {"klar": klar}, at),
            "plex": {"url": plex_link(key), "library": lib}, "title": title}


def track(row, req, ctx=None):
    """Fremdrift + detaljer på de færdige trin (2.9.0)."""
    return enrich(row, _track(row, req, ctx))


QUALITY = [(r"2160p|\b4k\b|uhd", "4K"), (r"1080p", "FULL HD"), (r"720p", "HD")]
SOURCE = [(r"blu-?ray|bdremux|remux", "BLU-RAY"), (r"web-?dl|webrip|\bweb\b", "WEB")]
AUDIO = [(r"atmos", "DOLBY ATMOS"), (r"ddp|dd\+|eac3", "DOLBY DIGITAL+"), (r"dts", "DTS"), (r"\bdd5|ac3", "DOLBY DIGITAL")]


def tags(release):
    """Kvalitet, lyd og sprog ud fra udgivelsens navn – til trin 2 i stedet for filnavnet."""
    import re as _re
    t = (release or "").lower().replace(".", " ")
    out = []
    for group in (QUALITY, SOURCE, AUDIO):
        for pat, label in group:
            if _re.search(pat, t):
                out.append(label)
                break
    if _re.search(r"danish|dansk", t):
        out.append("DANSK TALE")
    elif find.DANSK_RE.search(release or ""):
        out.append("DANSKE TEKSTER")
    return out


def drop_unstarted(req):
    """2.22.0: kunden vil fortryde, mens ønsket står i køen, men intet er hentet (0 B – fx ingen seedere). Fjerner
    hentningen fra radarr/sonarr2's kø og qBittorrent (uden blokering) og svarer True. Har noget hentet blot en byte,
    røres intet, og svaret er False."""
    m = req.get("media") or {}
    kind = "tv" if req.get("type") == "tv" else "movie"
    ext, inst = m.get("externalServiceId"), find._arr_inst(kind)
    if not ext or not inst:
        return False
    want = {int(x.get("seasonNumber")) for x in req.get("seasons") or [] if x.get("seasonNumber") is not None}
    try:
        r = httpx.get(inst["url"] + "/api/v3/queue", headers={"X-Api-Key": inst["apikey"]},
                      params={"pageSize": 500, "includeEpisode": "true"}, timeout=20)
        r.raise_for_status()
        recs = r.json().get("records") or []
    except Exception:
        return False
    if kind == "movie":
        recs = [x for x in recs if x.get("movieId") == ext]
    else:
        recs = [x for x in recs if x.get("seriesId") == ext and (not want or (x.get("seasonNumber") if x.get("seasonNumber") is not None
                else (x.get("episode") or {}).get("seasonNumber")) in want)]
    if not recs:
        return False
    tq = _qbit([str(x.get("downloadId") or "") for x in recs])
    ts = [tq.get(str(x.get("downloadId") or "").lower()) for x in recs]
    if any(t is None or float(t.get("downloaded") or 0) > 0 or float(t.get("progress") or 0) > 0 for t in ts):
        return False
    for x in recs:
        try:
            httpx.delete(inst["url"] + f"/api/v3/queue/{int(x['id'])}", headers={"X-Api-Key": inst["apikey"]},
                         params={"removeFromClient": "true", "blocklist": "false", "skipRedownload": "true"}, timeout=20)
        except Exception:
            return False
    return True


def cancelled(rid, what):
    """2.19.0: kunden har fortrudt ønsket (Min konto eller guidens "Fortryd ønsket"). Fangarr holder op med at følge og
    give udgaver; er der sendt "hentes ikke", kommer én afsluttende besked."""
    row = kunder.one("SELECT info FROM f_wish WHERE request_id=?", (rid,))
    PROG.pop(rid, None)
    if not row:
        return False
    try:
        info = json.loads(row["info"] or "{}")
    except Exception:
        info = {}
    kunder.run("DELETE FROM f_wish WHERE request_id=?", (rid,))
    if info.get("stuck_at") and D.get("telegram"):
        D["telegram"](f"✅ I orden igen: {what} – kunden har fortrudt ønsket i guiden, intet at gøre.")
    return True


def _info(row):
    try:
        return json.loads(kunder.one("SELECT info FROM f_wish WHERE request_id=?", (row["request_id"],))["info"] or "{}")
    except Exception:
        return {}


def _dur(a, b):
    a, b = _parse(a), _parse(b)
    return int((b - a).total_seconds()) if a and b and b >= a else None


def _clock(v):
    t = _parse(v)
    return t.astimezone().strftime("%H:%M") if t else ""


def enrich(row, p):
    """Husk hvad der skete undervejs (f_wish.info), og vis det på de færdige trin: udgaven med titel, år og kvalitet
    (aldrig filnavnet), "hentet på 2 min", "oversat på 11 min" osv."""
    if not p.get("steps"):
        return p
    info = _info(row)
    old = dict(info)
    now = _iso()
    ph = p["phase"]
    order = [k for k, _ in STEPS]
    i = order.index(ph) if ph in order else 0
    det = {x["id"]: x.get("detail") or "" for x in p["steps"]}
    if ph == "hentes":
        info.setdefault("found_at", now)
        info.setdefault("dl_start", now)
        if det.get("finder"):
            info["release"] = det["finder"]
    if i > order.index("hentes"):
        info.setdefault("found_at", now)
        info.setdefault("dl_end", now)
    if ph == "tekster" and "laver danske tekster" in det.get("tekster", ""):
        info.setdefault("tr_start", now)
    if i > order.index("tekster"):
        info.setdefault("tx_end", now)
    if ph == "tekster":
        info.setdefault("tx_start", now)
    if info != old:
        _set(row["request_id"], info=json.dumps(info, ensure_ascii=False))
    name = p.get("title") or ""
    year = ""
    if name.endswith(")") and " (" in name:
        name, year = name[:-1].rsplit(" (", 1)
    rich = {"title": name, "year": year, "tags": tags(info.get("release", "")),
            "found": _dur(row["created"], info.get("found_at"))}
    sub = p.get("sub")
    dansk_rel = any(t in ("DANSKE TEKSTER", "DANSK TALE") for t in rich["tags"])
    SUBS = {
        "server": [("Hentet", "done"), ("Flyttes ind i filmbiblioteket", "active" if sub == "flyt" else "done"),
                   ("Tjekker lyd og tekster", "active" if sub == "tjek" else "todo" if sub == "flyt" else "done")],
        "tekster": ([("Danske tekster fundet i filen", "done")] if dansk_rel and sub in ("soeg", "klar") else
                    [("Søger danske tekster", "active" if sub == "soeg" else "done")]
                    + ([("Oversætter fra engelsk", "active" if sub == "oversaet" else "done")] if sub == "oversaet" or info.get("tr_start") else [])
                    + [("Danske tekster klar", "done" if sub == "klar" else "todo")]),
        "plex": [("Vist i Plex", "done"), ("Plex scanner mappen", "active"), ("Bekræftet af Plex", "todo")],
    }
    since = {"server": info.get("dl_end"), "tekster": info.get("tx_start"), "plex": row["shown_at"]}
    for st in p["steps"]:
        k = st["id"]
        if st["state"] == "active" and k in SUBS and not p.get("delayed"):
            st["subs"] = [{"label": a_, "state": b_} for a_, b_ in SUBS[k]]
            st["since"] = since.get(k)
        if k == "finder" and (st["state"] != "todo"):
            st["rich"] = rich if info.get("release") or st["state"] == "done" else None
            if st["rich"]:
                st["detail"] = ""
        if st["state"] != "done":
            continue
        if k == "oensket":
            st["detail"] = "kl. " + _clock(row["created"])
        elif k == "hentes":
            d = _dur(info.get("dl_start"), info.get("dl_end"))
            st["detail"] = "100 %" + (f" · hentet på {total_text(d)}" if d is not None else "")
        elif k == "server":
            st["detail"] = "Lagt på serveren" + (f" kl. {_clock(info.get('dl_end'))}" if info.get("dl_end") else "")
        elif k == "tekster":
            d = _dur(info.get("tr_start"), info.get("tx_end"))
            st["detail"] = f"Oversat på {total_text(d)}" if d is not None and info.get("tr_start") else \
                "Har dansk tale" if "DANSK TALE" in rich["tags"] else "Danske tekster klar"
        elif k == "plex":
            st["detail"] = "Bekræftet af Plex" + (f" kl. {_clock(row['ready_at'])}" if row["ready_at"] else "")
    return p


def _track(row, req, ctx=None):
    """Fremdrift for ét ønske fra guiden: {phase, steps, eta, percent, delayed, plex}. Gemmer tidspunkter i f_wish."""
    ctx = ctx if ctx is not None else context()
    s = find.settings()
    rid = row["request_id"]
    m = req.get("media") or {}
    kind = "tv" if req.get("type") == "tv" else "movie"
    title = beskeder._title(req.get("type"), m.get("tmdbId")) or ""
    details, at = {}, {"oensket": row["created"]}
    want = sorted({x.get("seasonNumber") for x in req.get("seasons") or []}) if kind == "tv" else []
    reveal_wait = int(ctx["reveal_interval"] / 2) + int(s["plex_sek"])

    ext = m.get("externalServiceId")

    def confirm():
        """Bekræftelse fra Plex: først på selve filen, ellers på TMDB-id (serier: alle ønskede sæsoner)."""
        hit = plex_confirm(kind, ext, want)
        if hit:
            return hit
        hit = plex_find(kind, m.get("tmdbId"), title)
        if hit and kind == "tv":
            have = plex_seasons(hit["key"])
            return hit if want and all(have.get(n, 0) > 0 for n in want) else None
        return hit

    # 7: klar i Plex? (bekræftet af Plex selv – eller af Seerr)
    pf = confirm() if (row["shown_at"] or beskeder._ready(req)) else None
    if pf or beskeder._ready(req):
        return _finish(row, pf, title, at, rid)

    recs = [x for x in ctx["queue"][kind] if ext and x.get("movieId" if kind == "movie" else "seriesId") == ext]
    best = find._best_for(kind, m.get("tmdbId"))
    dansk = bool(best.get("dansk"))
    tr_est = learned_translate(kind, s)

    # 2–4: søges, hentes, lægges på serveren
    if recs:
        inf = _info(row)
        if inf.get("stuck_at") and not inf.get("stuck_ok"):
            inf["stuck_ok"] = _iso()
            _set(rid, info=json.dumps(inf, ensure_ascii=False))
            if D.get("telegram"):
                D["telegram"](f"✅ I orden igen: {title} hentes nu.")
        tq = ctx["qbit"]
        qb = [tq.get(str(x.get("downloadId") or "").lower()) for x in recs]
        # Færdig, så snart qBittorrent er færdig (radarr/sonarr2 ser det først ved næste tjek, op til ca. 1 min senere)
        q_done = bool(qb) and all(t and float(t.get("progress") or 0) >= 1 for t in qb)
        done = q_done or all(str(x.get("trackedDownloadState") or "").lower() in find.DONE_STATES
                             or str(x.get("status") or "").lower() == "completed" or float(x.get("sizeleft") or 0) <= 0 for x in recs)
        dansk = dansk or any(find.DANSK_RE.search(x.get("title") or "") for x in recs)
        after = 60 + (0 if dansk else 60 + tr_est) + reveal_wait
        if done:
            _nudge(row, kind)
            details["server"] = "Hentet – lægges ind nu"
            return {"sub": "flyt", "phase": "server", "percent": 100, "eta": after, "steps": _steps("server", details, at), "title": title}
        # Procent og resttid direkte fra qBittorrent (radarr/sonarr2 opdaterer kun køen ca. hvert minut)
        tq = ctx["qbit"]
        ts = {str(x.get("downloadId") or "").lower(): tq.get(str(x.get("downloadId") or "").lower()) for x in recs}
        ts = {h: t for h, t in ts.items() if t}
        if ts:
            size = sum(float(t.get("total_size") or t.get("size") or 0) for t in ts.values()) or 1
            left_b = sum(float(t.get("amount_left") or 0) for t in ts.values())
            speed = sum(int(t.get("dlspeed") or 0) for t in ts.values())
            etas = [int(t.get("eta") or 0) for t in ts.values() if 0 < int(t.get("eta") or 0) < 8640000]
        else:
            size = sum(float(x.get("size") or 0) for x in recs) or 1
            left_b = sum(float(x.get("sizeleft") or 0) for x in recs)
            speed, etas = 0, []
        pct = round(100 * (1 - left_b / size), 1)
        dead = _dead(row, kind, recs, ts, title)
        if dead == "fjernet":
            details["finder"] = "Udgaven havde ingen at hente fra – vi prøver en anden"
            return {"phase": "finder", "eta": None, "steps": _steps("finder", details, at), "title": title}
        if dead == "venter":
            details["finder"] = (recs[0].get("title") or "")[:120]
            details["hentes"] = "Venter på nogen at hente fra"
            return {"phase": "hentes", "percent": 0, "rate": 0, "eta": None, "noseed": True, "steps": _steps("hentes", details, at), "title": title}
        if speed > 0:
            left = int(left_b / speed)
        elif etas:
            left = max(etas)
        else:
            left = max((find._hms(x.get("timeleft")) or 0) for x in recs)
        details["finder"] = (recs[0].get("title") or "")[:120]
        details["hentes"] = f"{pct:.0f} %"
        return {"phase": "hentes", "percent": pct, "rate": round(100 * speed / size, 4) if speed else 0,
                "eta": left + after, "steps": _steps("hentes", details, at), "title": title}

    keys = ctx["keys"](kind, ext, want) if ext else []
    waiting = [ctx["waiting"][k] for k in keys if k in ctx["waiting"]]
    shown = [ctx["shown"][k] for k in keys if k in ctx["shown"]]
    if not keys or (not waiting and not shown):
        if keys:   # filen findes, men Oversætteren har ikke set importen endnu – bed den kigge nu (2.9.1)
            _wake_ov(row)
            details["server"] = "Lagt på serveren"
            return {"sub": "tjek", "phase": "server", "eta": 60 + (0 if dansk else 60 + tr_est) + reveal_wait,
                    "steps": _steps("server", details, at), "title": title}
        est = find.estimate(best, s) if best else None
        info = _push(row, kind, m, title)
        if info.get("pushed"):
            details["finder"] = "Udgave fundet – sendes til hentning"
        elif _since(row["created"]) >= DELAY_AFTER and int(info.get("push_tries") or 0) >= PUSH_TRIES:
            _stuck(row, title, info)
            details["finder"] = "Vi kan ikke hente den lige nu, så den er forsinket. Vi har fået besked og kigger på den."
            return {"phase": "finder", "eta": None, "delayed": True, "steps": _steps("finder", details, at), "title": title}
        else:
            details["finder"] = "Vi leder efter den bedste udgave"
        return {"phase": "finder", "eta": est, "steps": _steps("finder", details, at), "title": title}

    # Filen er på serveren: bed Oversætteren gå i gang med det samme (forrest i køen, uden batch)
    if not row["rushed_at"] and waiting and D.get("ov_post"):
        body = {"movie_id": int(ext)} if kind == "movie" else {"episode_ids": [int(k.split(":")[1]) for k in keys]}
        try:
            code, _ = D["ov_post"]("/api/rush", body)
            if code == 200:
                _set(rid, rushed_at=_iso())
        except Exception:
            pass

    # 6: vist af Oversætteren – Plex scanner mappen
    if shown and not waiting:
        if not row["shown_at"]:
            ov_at = max((_parse(x.get("shown_at")) for x in shown if _parse(x.get("shown_at"))), default=None)
            stamp = _iso(ov_at) if ov_at and ov_at <= _now() else _iso()
            _set(rid, shown_at=stamp, tr_done_at=row["tr_done_at"] or (stamp if row["tr_start_at"] else None))
            row = dict(row, shown_at=stamp)
        pf = confirm()
        if pf:
            return _finish(row, pf, title, at, rid)
        _plexvis(row, kind, ext, want)
        _rescan(row, kind, ext, want)
        at["tekster"] = at["plex"] = row["shown_at"]
        details["tekster"] = "Danske tekster klar"
        due = int(s["plex_sek"]) - _since(row["shown_at"])
        details["plex"] = "Plex scanner mappen" if due > 0 else "Venter på bekræftelse fra Plex"
        return {"sub": "scan", "phase": "plex", "eta": max(0, due), "steps": _steps("plex", details, at), "title": title}

    # 5: danske tekster
    n_tot, n_ok = len(keys), len(shown)
    states = [w.get("translation") for w in waiting]
    if any(_no_text(w) for w in waiting):
        if not row["notext_at"]:
            _set(rid, notext_at=_iso())
            if D.get("telegram"):
                c = kunder.one("SELECT name FROM k_customers WHERE id=?", (row["customer_id"],))
                when = min((w.get("reveal_by") or "" for w in waiting), default="")
                t = _parse(when)
                D["telegram"](f"⚠️ Ønske fra guiden uden danske tekster: {title}" + (f" (ønsket af {c['name']})" if c else "")
                              + ".\nOversætteren kan hverken finde danske eller engelske tekster, så den er skjult i Plex."
                              + (f"\nSikkerhedsnettet viser den {t.astimezone().strftime('%d.%m. kl. %H:%M')}." if t else "")
                              + "\nFind evt. en tekst i Bazarr eller en anden udgivelse – se Oversættelser › Venter i Fangarr.")
        details["tekster"] = "Vi kan ikke lave danske tekster til den lige nu, så den er forsinket. Vi har fået besked og kigger på den."
        return {"sub": "ingen", "phase": "tekster", "eta": None, "delayed": True, "steps": _steps("tekster", details, at), "title": title}
    cur = ctx["current"]
    if any(st == "i_gang" for st in states) or (cur and cur in keys):
        if not row["tr_start_at"]:
            _set(rid, tr_start_at=min((w.get("translation_started") for w in waiting if w.get("translation_started")), default=None) or _iso())
            row = dict(row, tr_start_at=_iso())
        done_part = f" · {n_ok} af {n_tot} afsnit klar" if kind == "tv" else ""
        left = max(30, tr_est - _since(row["tr_start_at"])) if kind == "movie" else max(30, tr_est * (n_tot - n_ok) - _since(row["tr_start_at"]))
        details["tekster"] = "Vi laver danske tekster til den" + done_part + f" – ca. {_hm(left)}"
        return {"sub": "oversaet", "phase": "tekster", "eta": left + reveal_wait, "steps": _steps("tekster", details, at), "title": title}
    if all(st == "faerdig" for st in states if st):
        if states and all(states):
            details["tekster"] = "Danske tekster klar"
            if not row["tr_done_at"] and row["tr_start_at"]:
                _set(rid, tr_done_at=_iso())
            return {"sub": "klar", "phase": "tekster", "eta": reveal_wait, "steps": _steps("tekster", details, at), "title": title}
    if any(st == "venter_paa_dansk" for st in states):
        details["tekster"] = "Venter kort på officielle danske tekster"
    else:
        details["tekster"] = "Søger danske tekster" + (f" · {n_ok} af {n_tot} afsnit klar" if kind == "tv" and n_ok else "")
    rest = (n_tot - n_ok) if kind == "tv" else 1
    return {"sub": "soeg", "phase": "tekster", "eta": 60 + tr_est * rest + reveal_wait, "steps": _steps("tekster", details, at), "title": title}


# ---------------------------------------------------------------- fælles data for én runde

def context():
    """Hentes én gang pr. runde: køerne i radarr/sonarr2, qBittorrent, Oversætterens venteliste og status."""
    q = {"movie": [], "tv": []}
    for kind in ("movie", "tv"):
        try:
            d = find._arr_get(kind, "/queue", pageSize=500) or {}
            q[kind] = (d.get("records") if isinstance(d, dict) else d) or []
        except Exception:
            pass
    hashes = [str(x.get("downloadId")) for k in q for x in q[k] if x.get("downloadId")]
    rv = _ov("/api/reveal", days=3) or {}
    st = _ov("/api/status") or {}
    waiting = {w["key"]: w for w in rv.get("waiting") or [] if w.get("key")}
    shown = {w["key"]: w for w in rv.get("shown") or [] if w.get("key")}
    cache = {}

    def keys(kind, ext, want):
        k = (kind, ext, tuple(want))
        if k not in cache:
            try:
                if kind == "movie":
                    mv = find._arr_get("movie", f"/movie/{ext}") or {}
                    cache[k] = [f"movie:{ext}"] if mv.get("hasFile") else []
                else:
                    eps = find._arr_get("tv", "/episode", seriesId=ext) or []
                    cache[k] = [f"episode:{e['id']}" for e in eps if e.get("seasonNumber") in want and e.get("hasFile")]
            except Exception:
                cache[k] = []
        return cache[k]

    return {"queue": q, "qbit": _qbit(hashes), "waiting": waiting, "shown": shown, "keys": keys,
            "current": st.get("key"), "reveal_interval": int(rv.get("interval_seconds") or 90)}


def tick():
    rows = kunder.rows("SELECT * FROM f_wish WHERE ready_at IS NULL AND created > ?", (_iso(_now() - datetime.timedelta(days=7)),))
    if not rows:
        return 0
    ctx = context()
    for row in rows:
        try:
            req = oensker._sx("GET", f"/request/{row['request_id']}") or {}
        except Exception:
            continue
        if not req or req.get("status") == 3:
            continue
        try:
            p = track(row, req, ctx)
        except Exception as e:
            if D.get("log"):
                D["log"].warning("Find og ønsk: kunne ikke følge ønske %s (%s)", row["request_id"], e)
            continue
        PROG[row["request_id"]] = (time.time(), p)
        mark = {"server": "importeres", "tekster": "tekster", "plex": "tekster", "klar": "klar"}.get(p["phase"])
        if mark:
            find._mark(row["request_id"], mark, best_dansk(row))
    return len(rows)


def best_dansk(row):
    return find._best_for(row["kind"], row["tmdb"]).get("dansk", False)


def _loop():
    time.sleep(15)
    while True:
        try:
            tick()
        except Exception as e:
            if D.get("log"):
                D["log"].warning("Find og ønsk: sporingen fejlede (%s)", e)
        act = [p for _, p in list(PROG.values()) if p.get("phase") != "klar"]
        if any(p.get("phase") == "hentes" or (p.get("phase") == "plex" and plexvis.enabled()) for p in act):
            time.sleep(2)       # jævn bjælke: qBittorrent hvert 2. sekund (Jesper, 29. nov.)
        elif any(p.get("phase") in ("plex", "server") or (p.get("eta") is not None and p["eta"] < 90) for p in act):
            time.sleep(5)
        else:
            time.sleep(EVERY)
