"""Forsidens hylder i guiden (Fangarr 3.4.0, Jesper 2. dec. 2026).

Jesper laver selv hylderne i Fangarr › Guide › Forside. En hylde henter titler fra én kilde:
- automatisk pr. kunde (Fordi du så … – på Stream365 / kan ønskes, Gør serien færdig, Gør din filmserie færdig,
  Mere med skuespiller, Klassikere) – fra forslag.py (f_sugg),
- Nyt på Stream365 (Plex, de seneste N dage), en samling i Plex, en MDBList-liste eller håndplukkede titler (fælles for alle).
Pr. hylde vælges visning (vandret række / fold-ud liste), overskrift (tekst / ikon / ikon + tekst), hvad der vises
(kun i Plex / kun kan ønskes / begge), rækkefølge, antal, hvem den vises for og aktiv fra–til.

Regler (Jesper):
- Titler i Plex står altid øverst (i hylder med begge slags).
- Titler skjules ikke, fordi de ikke kan skaffes – de vises med deres status (UDKOMMER, PÅ VEJ, KOMMER AUTOMATISK …).
- Det, kunden har set, skjules – kunden slår det selv til og fra (guiden sender "hide").
- Kunden kan selv slå hylder til og fra og ændre rækkefølgen – det klarer guiden (gemt på kundens konto).
- MDBList-nøglen ligger i fangarr.env (MDBLIST_APIKEY) – aldrig i chatten, loggen eller databasen.
"""
import base64
import hashlib
import io
import datetime
import json
import os
import random
import re
import threading
import time

import httpx
from fastapi import APIRouter, HTTPException, Request

from . import find, find_spor, forslag, kunder

admin = APIRouter(prefix="/api/hylder")      # Fangarr (bag Authelia)
D = {}

SOURCES = {
    "forslag_plex": "Fordi du så … – på Stream365 (automatisk pr. kunde)",
    "forslag": "Fordi du så … – kan ønskes (automatisk pr. kunde)",
    "serie": "Gør serien færdig (automatisk pr. kunde)",
    "fs": "Gør din filmserie færdig (automatisk pr. kunde)",
    "actor": "Mere med en skuespiller, kunden har set (automatisk)",
    "klassik": "Klassikere i kundens yndlingsgenre (automatisk)",
    "plex_nyt": "Nyt på Stream365 (fra Plex)",
    "plex_samling": "En samling i Plex",
    "mdblist": "En MDBList-liste",
    "manuel": "Håndplukkede titler",
}
AUTO = ("forslag_plex", "forslag", "serie", "fs", "actor", "klassik")
ICONS = ("film", "tv", "jul", "stjerne", "hjerte", "flag", "spoegelse", "latter", "raket", "pokal", "barn", "dokumentar",
         "musik", "sport", "lyn", "blad")
VIEWS, HEADS, SHOWS, SORTS, WHO = ("row", "list"), ("text", "icon", "both"), ("both", "plex", "wish"), ("list", "random", "new"), ("all", "points", "family")
ICON_MAX = 120_000          # bytes – eget ikon (png/jpg/webp)
ICON_KEY_H = 264            # px – et ikon, hvor sort baggrund er fjernet, gemmes højst så højt (rigeligt til 44 punkter)
_ICON_INFO = {}             # hylde-id → besked til Fangarr efter upload ("Den sorte baggrund er gjort gennemsigtig")
ICON_MIN_H = 132            # px – et bredt ikon under denne højde bliver uskarpt (44 punkter × 3)
MAX_ITEMS = 60
_lock = threading.Lock()
_seen = {}                  # uid → (tid, set((kind, tmdb)))
_state = {"last_refresh": None, "last_status": None, "err": ""}

DEFAULTS = [   # oprettes første gang (Jesper kan rette, flytte og slette dem)
    dict(name="Fordi du så {titel}", source="forslag_plex", view="row", head="text", show="plex", max_items=20),
    dict(name="Nyt på Stream365", source="plex_nyt", param="7", view="row", head="text", show="plex", sort="new", max_items=30),
    dict(name="Kan ønskes – fordi du så {titel}", source="forslag", view="row", head="text", show="wish", max_items=20),
    dict(name="Gør serien færdig", source="serie", view="list", head="both", icon="tv", show="wish", max_items=20),
    dict(name="Gør din filmserie færdig", source="fs", view="list", head="both", icon="film", show="wish", max_items=20),
    dict(name="Mere med {titel}, du har set", source="actor", view="row", head="text", show="wish", max_items=20),
    dict(name="Klassikere i din yndlingsgenre · {titel}", source="klassik", view="row", head="text", show="wish", max_items=20),
]


def setup(**deps):
    D.update(deps)


def init():
    kunder.run("CREATE TABLE IF NOT EXISTS g_shelf (id INTEGER PRIMARY KEY AUTOINCREMENT, pos INTEGER, name TEXT, source TEXT,"
               " param TEXT, view TEXT, head TEXT, icon TEXT, icon_img TEXT, show TEXT, sort TEXT, max_items INTEGER, who TEXT,"
               " date_from TEXT, date_to TEXT, enabled INTEGER DEFAULT 1, stats TEXT, err TEXT, refreshed TEXT, created TEXT)")
    kunder.run("CREATE TABLE IF NOT EXISTS g_shelf_item (shelf_id INTEGER, pos INTEGER, kind TEXT, tmdb INTEGER, title TEXT,"
               " year TEXT, poster TEXT, added TEXT, st TEXT, start TEXT, PRIMARY KEY (shelf_id, kind, tmdb))")
    try:   # 3.9.0: titler i Plex forrest (1, som før) eller kildens rækkefølge uanset Plex (0)
        kunder.run("ALTER TABLE g_shelf ADD COLUMN plex_first INTEGER DEFAULT 1")
    except Exception:
        pass
    try:   # 3.13.1: gennemsigtig luft om ikonet er skåret væk (1) – ældre ikoner beskæres én gang her
        kunder.run("ALTER TABLE g_shelf ADD COLUMN icon_trim INTEGER DEFAULT 0")
    except Exception:
        pass
    for sh in kunder.rows("SELECT id, icon_img FROM g_shelf WHERE icon_img IS NOT NULL AND icon_img!='' AND COALESCE(icon_trim,0)=0"):
        kunder.run("UPDATE g_shelf SET icon_img=?, icon_trim=1 WHERE id=?", (trim_icon(sh["icon_img"]), sh["id"]))
    if not kunder.one("SELECT 1 x FROM g_shelf LIMIT 1") and not (D.get("kv_get") or (lambda k, d=None: d))("hylder_seeded", False):
        for i, d in enumerate(DEFAULTS):
            save({**d, "pos": i + 1})
        if D.get("kv_set"):
            D["kv_set"]("hylder_seeded", True)


def _now():
    return datetime.datetime.now()


def _iso(t=None):
    return (t or _now()).isoformat(timespec="seconds")


# ---------------------------------------------------------------- hylder (Fangarr)

def _clean(b):
    src = str(b.get("source") or "")
    if src not in SOURCES:
        raise HTTPException(400, "Vælg hvor titlerne skal komme fra.")
    name = re.sub(r"\s+", " ", str(b.get("name") or "")).strip()[:80]
    if not name:
        raise HTTPException(400, "Skriv et navn på hylden.")
    param = str(b.get("param") or "").strip()[:4000]
    if src == "mdblist":
        lines = [x.strip() for x in re.split(r"[\s,]+", param) if x.strip()]
        bad = [x for x in lines if not _mdb_path(x)]
        if not lines or bad:
            raise HTTPException(400, ("Kan ikke læse MDBList-adressen " + bad[0][:60] + " – " if bad else "Indsæt adressen på MDBList-listen – ") +
                                "fx https://mdblist.com/lists/brugernavn/listenavn (flere lister: én adresse pr. linje).")
        if len(lines) > MDB_MAX:
            raise HTTPException(400, f"Højst {MDB_MAX} MDBList-lister på én hylde.")
        param = "\n".join(dict.fromkeys(lines))
    elif src == "plex_nyt":
        try:
            param = str(max(1, min(int(param or 7), 90)))
        except ValueError:
            raise HTTPException(400, "Antal dage skal være et tal mellem 1 og 90.") from None
    elif src == "plex_samling" and not param:
        raise HTTPException(400, "Vælg samlingen i Plex.")
    elif src == "manuel":
        ids = _manual_ids(param)
        if not ids:
            raise HTTPException(400, "Skriv mindst én titel – én pr. linje, fx en adresse fra themoviedb.org.")
        param = "\n".join(f"{k}:{t}" for k, t in ids)

    def pick(k, allowed, dflt):
        v = str(b.get(k) or dflt)
        return v if v in allowed else dflt
    d = {"name": name, "source": src, "param": param, "view": pick("view", VIEWS, "row"), "head": pick("head", HEADS, "text"),
         "icon": pick("icon", ICONS + ("upload",), "film"), "show": pick("show", SHOWS, "both"), "sort": pick("sort", SORTS, "list"),
         "who": pick("who", WHO, "all"), "enabled": 1 if b.get("enabled", True) else 0,
         "plex_first": 0 if b.get("plex_first", True) is False or str(b.get("plex_first")) in ("0", "false") else 1}
    try:
        d["max_items"] = max(4, min(int(b.get("max_items") or 20), MAX_ITEMS))
    except ValueError:
        d["max_items"] = 20
    for k in ("date_from", "date_to"):
        v = str(b.get(k) or "").strip()
        if v:
            try:
                datetime.date.fromisoformat(v)
            except ValueError:
                raise HTTPException(400, "Datoer skrives som ÅÅÅÅ-MM-DD.") from None
        d[k] = v
    if d["head"] != "text" and d["icon"] == "upload" and not b.get("icon_img") and not b.get("id"):
        raise HTTPException(400, "Upload dit ikon, eller vælg et af de faste ikoner.")
    return d


def save(b):
    d = _clean(b)
    sid = int(b.get("id") or 0)
    if sid:
        old = kunder.one("SELECT * FROM g_shelf WHERE id=?", (sid,))
        if not old:
            raise HTTPException(404, "Hylden findes ikke.")
        sets = ", ".join(f"{k}=?" for k in d)
        kunder.run(f"UPDATE g_shelf SET {sets} WHERE id=?", (*d.values(), sid))
        if (old["source"], old["param"]) != (d["source"], d["param"]):
            kunder.run("DELETE FROM g_shelf_item WHERE shelf_id=?", (sid,))
    else:
        pos = int(b.get("pos") or 0) or ((kunder.one("SELECT MAX(pos) m FROM g_shelf") or {}).get("m") or 0) + 1
        sid = kunder.run(f"INSERT INTO g_shelf ({', '.join(d)}, pos, created) VALUES ({', '.join('?' * len(d))}, ?, ?)",
                         (*d.values(), pos, _iso()))
        if not isinstance(sid, int):
            sid = kunder.one("SELECT MAX(id) m FROM g_shelf")["m"]
    if b.get("icon_img"):
        set_icon(sid, b["icon_img"])
    return sid


def set_icon(sid, data_url):
    m = re.match(r"^data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)$", str(data_url or ""))
    if not m:
        raise HTTPException(400, "Ikonet skal være et billede (PNG, JPG eller WebP).")
    raw = base64.b64decode(m.group(2))
    if len(raw) > ICON_MAX:
        raise HTTPException(400, f"Ikonet er for stort ({len(raw) // 1000} kB) – højst {ICON_MAX // 1000} kB.")
    sig = {"png": b"\x89PNG", "jpeg": b"\xff\xd8", "webp": b"RIFF"}[m.group(1)]
    if not raw.startswith(sig):
        raise HTTPException(400, "Filen er ikke et rigtigt billede.")
    keyed = key_black(data_url)
    _ICON_INFO.pop(sid, None)
    if keyed:
        _ICON_INFO[sid] = "Den sorte baggrund er gjort gennemsigtig"
    kunder.run("UPDATE g_shelf SET icon_img=?, icon='upload', icon_trim=1 WHERE id=?", (keyed or trim_icon(data_url), sid))


def key_black(data_url):
    """3.14.0 (Jesper 4. dec.): et logo lavet på sort baggrund bliver gennemsigtigt, så det står rent i både Mørk og Varm.
    Kun når billedet ikke har gennemsigtighed i forvejen, og hele kanten er ensfarvet og næsten sort. Derefter beskæres tæt,
    og billedet gemmes højst ICON_KEY_H højt. Svarer "" når billedet ikke skal ændres (anden baggrund, foto, fejl).
    Sådan virker det: jo lysere et punkt er end baggrunden, jo mere dækkende bliver det (fuldt dækkende fra 96 trin over).
    Farven regnes tilbage, så logoet ser ens ud på sort, og kanterne ikke får en mørk rand på brun."""
    try:
        kind, im = _icon_open(data_url)
        if im is None or getattr(im, "is_animated", False):
            return ""
        if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
            if im.convert("RGBA").getchannel("A").getextrema()[0] < 250:
                return ""                                   # har allerede gennemsigtighed
        from PIL import Image, ImageChops, ImageMath
        rgb = im.convert("RGB")
        w, h = rgb.size
        if w < 24 or h < 24:
            return ""
        step = max(1, (w + h) // 400)
        edge = [rgb.getpixel((x, y)) for y in (0, 1, 2, h - 3, h - 2, h - 1) for x in range(0, w, step)]
        edge += [rgb.getpixel((x, y)) for x in (0, 1, 2, w - 3, w - 2, w - 1) for y in range(0, h, step)]
        bg = tuple(sorted(p[i] for p in edge)[len(edge) // 2] for i in range(3))
        dev = sorted(max(abs(p[i] - bg[i]) for i in range(3)) for p in edge)
        if max(bg) > 40 or dev[int(len(dev) * 0.98)] > 12:
            return ""                                       # kanten er ikke ensfarvet næsten-sort
        lo = max(8, dev[int(len(dev) * 0.98)] * 2 + 2)
        hi = 96
        ch = rgb.split()
        d = None
        for i in range(3):
            x = ImageChops.subtract(ch[i], Image.new("L", (w, h), bg[i]))
            d = x if d is None else ImageChops.lighter(d, x)
        alpha = d.point([0 if v <= lo else min(255, round((v - lo) * 255 / (hi - lo))) for v in range(256)])
        box = alpha.point(lambda a: 255 if a > 12 else 0).getbbox()
        if not box or alpha.getextrema()[1] < 255:
            return ""                                       # intet motiv, der er tydeligt lysere end baggrunden
        out_ch = []
        for i in range(3):
            out_ch.append(ImageMath.lambda_eval(
                lambda a, b=bg[i]: a["convert"](a["min"](a["max"](b + (a["float"](a["c"]) - b) * 255 / a["max"](a["float"](a["al"]), 1), 0), 255), "L"),
                c=ch[i], al=alpha))
        res = Image.merge("RGBA", (*out_ch, alpha)).crop(box)
        if res.height > ICON_KEY_H:
            nw = max(1, round(res.width * ICON_KEY_H / res.height))
            res = res.convert("RGBa").resize((nw, ICON_KEY_H), Image.LANCZOS).convert("RGBA")
        out = io.BytesIO()
        res.save(out, "WEBP", lossless=True, method=6)
        if out.tell() > ICON_MAX:
            out = io.BytesIO()
            res.save(out, "WEBP", quality=92, method=6)
        return "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode()
    except Exception:
        return ""


def _icon_open(data_url):
    m = re.match(r"^data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)$", str(data_url or ""))
    if not m:
        return None, None
    from PIL import Image
    im = Image.open(io.BytesIO(base64.b64decode(m.group(2))))
    im.load()
    return m.group(1), im


def trim_icon(data_url):
    """3.13.1 (Jesper 3. dec.): skærer gennemsigtig luft om motivet væk, så alle brede ikoner fylder højden ens i guiden.
    Billeder uden gennemsigtighed (og alt, der ikke kan læses) gemmes uændret. Motivet selv røres ikke."""
    try:
        kind, im = _icon_open(data_url)
        if im is None or kind == "jpeg" or getattr(im, "is_animated", False):
            return data_url
        rgba = im.convert("RGBA")
        box = rgba.getchannel("A").point(lambda a: 255 if a > 12 else 0).getbbox()
        if not box or box == (0, 0, rgba.width, rgba.height):
            return data_url
        out = io.BytesIO()
        if kind == "webp":
            rgba.crop(box).save(out, "WEBP", lossless=True, method=6)
        else:
            rgba.crop(box).save(out, "PNG", optimize=True)
        return f"data:image/{kind};base64," + base64.b64encode(out.getvalue()).decode()
    except Exception:
        return data_url


def icon_note(sid):
    """Advarsel til Fangarr, når et bredt ikon er så lavt, at det bliver uskarpt i guiden ("" = i orden)."""
    sh = kunder.one("SELECT icon_img FROM g_shelf WHERE id=?", (sid,))
    try:
        _, im = _icon_open(sh and sh["icon_img"])
    except Exception:
        return ""
    if im is None or im.width <= im.height * 1.2 or im.height >= ICON_MIN_H:
        return ""
    return (f"Ikonet er kun {im.height} px højt efter beskæring ({im.width} × {im.height}). Det forstørres i guiden og bliver uskarpt"
            f" – upload et på mindst {ICON_MIN_H} px i højden, helst 264.")


def shelves():
    return kunder.rows("SELECT * FROM g_shelf ORDER BY pos, id")


def reorder(ids):
    for i, sid in enumerate(ids):
        kunder.run("UPDATE g_shelf SET pos=? WHERE id=?", (i + 1, int(sid)))


# ---------------------------------------------------------------- kilder, der er fælles for alle

def _mdb_path(url):
    """https://mdblist.com/lists/<bruger>/<liste> → 'bruger/liste' (eller et tal-id)."""
    # 3.11.1: listenavne med æ, ø, å og andre bogstaver (fx "nyt-på-netflix-serier") – også når adressen er kopieret som %C3%A5
    from urllib.parse import unquote
    m = re.match(r"^\s*(?:https?://)?(?:www\.)?mdblist\.com/lists/([\w.\-%]+)(?:/([\w.\-%]+))?/?(?:[?#].*)?$", url or "")
    if not m:
        return ""
    a, b = unquote(m.group(1)), unquote(m.group(2) or "")
    if not re.fullmatch(r"[\w.\-]+", a) or (b and not re.fullmatch(r"[\w.\-]+", b)):
        return ""
    return f"{a}/{b}" if b else (a if a.isdigit() else "")


MDB_MAX = 6


def mdblist_items(param):
    """3.8.0 (Jesper 2. dec.): én eller flere MDBList-lister (én adresse pr. linje) flettes efter den dato, titlerne er lagt
    på listen (`added_at`, nyeste først). Samme dato: listens egen rækkefølge, og listerne på skift. En titel kun én gang."""
    urls = list(dict.fromkeys(x for x in re.split(r"[\s,]+", str(param or "")) if x.strip()))[:MDB_MAX]
    rows = []
    for li, url in enumerate(urls):
        for pos, (mt, tmdb, title, year, added) in enumerate(_mdb_one(url)):
            rows.append((added, pos, li, mt, tmdb, title, year))
    rows.sort(key=lambda r: (r[1], r[2]))                  # listens rækkefølge, listerne på skift
    rows.sort(key=lambda r: r[0] or "", reverse=True)      # nyeste dato først (stabil sortering bevarer resten)
    seen, out = set(), []
    for r in rows:
        if (r[3], r[4]) not in seen:
            seen.add((r[3], r[4]))
            out.append(r[3:])
    return out


def _mdb_one(url):
    key = (os.environ.get("MDBLIST_APIKEY") or "").strip()
    if not key:
        raise RuntimeError("MDBLIST_APIKEY mangler i fangarr.env")
    from urllib.parse import quote
    path = quote(_mdb_path(url), safe="/")     # æøå i listenavnet sendes som %C3%A5 osv.
    q = {"apikey": key, "limit": 500, "sort": "added", "order": "desc"}
    r = httpx.get(f"https://api.mdblist.com/lists/{path}/items", params=q, timeout=30)
    if r.status_code == 400 or (r.status_code == 200 and isinstance(r.json(), dict) and r.json().get("error")):
        q.pop("sort"); q.pop("order")      # "Date added" findes ikke for eksterne lister – så listens egen rækkefølge
        r = httpx.get(f"https://api.mdblist.com/lists/{path}/items", params=q, timeout=30)
    if r.status_code in (401, 403):
        raise RuntimeError("MDBList afviste nøglen")
    if r.status_code == 404:
        raise RuntimeError("MDBList kender ikke listen – er den offentlig?")
    r.raise_for_status()
    data = r.json()
    if isinstance(data, dict) and data.get("error"):
        raise RuntimeError("MDBList: " + str(data["error"])[:80])
    lists = []
    if isinstance(data, dict):
        lists = [("movie", x) for x in data.get("movies") or []] + [("tv", x) for x in data.get("shows") or []]
        if not lists and isinstance(data.get("items"), list):
            lists = [(None, x) for x in data["items"]]
    elif isinstance(data, list):
        lists = [(None, x) for x in data]
    out = []
    for kind, x in lists:
        if not isinstance(x, dict):
            continue
        mt = kind or ("tv" if str(x.get("mediatype") or x.get("media_type") or "").lower() in ("show", "tv") else "movie")
        ids = x.get("ids") or {}
        tmdb = ids.get("tmdb") or x.get("tmdb_id") or x.get("tmdbid") or x.get("id")
        try:
            tmdb = int(tmdb)
        except (TypeError, ValueError):
            continue
        out.append((mt, tmdb, x.get("title") or "", str(x.get("release_year") or x.get("year") or "")[:4],
                    str(x.get("added_at") or x.get("added") or "")[:19]))
    return out      # MDBList' rækkefølge (efter dato, når den kan)


def _manual_ids(text):
    ids = []
    for line in str(text or "").splitlines():
        line = line.strip()
        m = re.search(r"themoviedb\.org/(movie|tv)/(\d+)", line) or re.match(r"^(movie|tv|film|serie):\s*(\d+)$", line, re.I)
        if m:
            k = {"film": "movie", "serie": "tv"}.get(m.group(1).lower(), m.group(1).lower())
            if (k, int(m.group(2))) not in ids:
                ids.append((k, int(m.group(2))))
    return ids[:MAX_ITEMS * 3]


def _guid_tmdb(m):
    g = next((x.get("id") for x in m.get("Guid") or [] if str(x.get("id", "")).startswith("tmdb://")), "")
    return int(g.split("://")[1]) if g else 0


def plex_libraries():
    return [{"key": str(s.get("key")), "title": s.get("title") or "", "type": s.get("type")}
            for s in find_spor._sections() if s.get("type") in ("movie", "show")]


def plex_collections():
    out = []
    for lib in plex_libraries():
        mc = find_spor._plex_get(f"/library/sections/{lib['key']}/collections") or {}
        for m in mc.get("Metadata") or []:
            out.append({"key": str(m.get("ratingKey")), "title": m.get("title") or "", "library": lib["title"],
                        "count": int(m.get("childCount") or 0)})
    return sorted(out, key=lambda x: (x["library"], x["title"].lower()))


def plex_new(days, libs=None, size=80):
    cut = time.time() - int(days) * 86400
    out = []
    for lib in plex_libraries():
        if libs and lib["title"] not in libs:
            continue
        typ = 1 if lib["type"] == "movie" else 2
        mc = find_spor._plex_get(f"/library/sections/{lib['key']}/all", type=typ, sort="addedAt:desc", includeGuids=1,
                                 **{"X-Plex-Container-Start": 0, "X-Plex-Container-Size": int(size)}) or {}
        for m in mc.get("Metadata") or []:
            if int(m.get("addedAt") or 0) < cut:
                break
            t = _guid_tmdb(m)
            if t:
                out.append(("movie" if typ == 1 else "tv", t, m.get("title") or "", str(m.get("year") or ""), int(m.get("addedAt") or 0)))
    out.sort(key=lambda x: -x[4])
    return [x[:4] for x in out]


def nye_titler(shelf_ids, dage=7):
    """{(kind, tmdb)} – titler på de hylder, der har premiere inden for de seneste dage (uden premieredato: kom på hylden inden for de seneste dage)."""
    ids = [int(x) for x in shelf_ids if str(x).isdigit()]
    if not ids:
        return set()
    cut = (datetime.date.today() - datetime.timedelta(days=int(dage))).isoformat()
    ud = set()
    for r in kunder.rows("SELECT kind, tmdb, start, added FROM g_shelf_item WHERE shelf_id IN (%s)" % ",".join("?" * len(ids)), tuple(ids)):
        d = str(r["start"] or "")[:10] or str(r["added"] or "")[:10]
        if d >= cut and d <= datetime.date.today().isoformat():
            ud.add((r["kind"], int(r["tmdb"])))
    return ud


def plex_collection(key):
    mc = find_spor._plex_get(f"/library/collections/{int(key)}/children", includeGuids=1) or {}
    out = []
    for m in mc.get("Metadata") or []:
        t = _guid_tmdb(m)
        if t:
            out.append(("tv" if m.get("type") == "show" else "movie", t, m.get("title") or "", str(m.get("year") or "")))
    return out


def _fetch(sh):
    src, p = sh["source"], sh["param"] or ""
    if src == "mdblist":
        return mdblist_items(p)
    if src == "plex_nyt":
        return plex_new(int(p or 7))
    if src == "plex_samling":
        return plex_collection(p)
    if src == "manuel":
        return [(k, t, "", "") for k, t in _manual_ids(p)]
    return []


def _status(kind, tmdb, s, today):
    """Titlens status fra Seerr: (st, start, titel, år, plakat). st: plex, delvist, paavej, udkommer, auto, kan."""
    d = find._sx(f"/{kind}/{int(tmdb)}", language="da") or {}
    mi = d.get("mediaInfo") or {}
    st = mi.get("status")
    start = find._date(d.get("releaseDate") if kind == "movie" else d.get("firstAirDate"))
    if st == 5:
        code = "plex"
    elif st == 4:
        code = "delvist"
    elif st in (2, 3):
        code = "paavej"
        # 3.56.0: "På vej" siger intet – udkommer den senere, vises datoen; er den udkommet, står der, at vi søger (Jesper 11. dec.)
        frem = start if start and start > today else None
        if kind == "movie":
            _, digi = find._release_dates(d)
            if digi and digi > today:
                frem = digi
        if frem:
            code, start = "udkommer", frem
    elif not start or start > today:
        code = "udkommer"
    elif find._is_auto(kind, d, s):
        code = "auto"
    else:
        code = "kan"
    poster = (find.IMG + "w185" + d["posterPath"]) if d.get("posterPath") else ""
    title = d.get("title") or d.get("name") or ""
    year = (d.get("releaseDate") or d.get("firstAirDate") or "")[:4]
    return code, start.isoformat() if start else "", title, year, poster


def refresh(sid, statuses=True):
    """Hent hyldens titler igen (fælles kilder) og deres status. Returnerer tallene til Fangarr."""
    sh = kunder.one("SELECT * FROM g_shelf WHERE id=?", (int(sid),))
    if not sh or sh["source"] in AUTO:
        return None
    try:
        items = _fetch(sh)
        err = ""
    except Exception as e:
        kunder.run("UPDATE g_shelf SET err=? WHERE id=?", (str(e)[:200] if isinstance(e, RuntimeError) else e.__class__.__name__, sid))
        raise
    s = find.settings()
    today = datetime.date.today()
    old = {(r["kind"], r["tmdb"]): r for r in kunder.rows("SELECT * FROM g_shelf_item WHERE shelf_id=?", (sid,))}
    keep = set()
    for pos, (kind, tmdb, title, year) in enumerate(items[:300]):
        key = (kind, int(tmdb))
        if key in keep:
            continue
        keep.add(key)
        o = old.get(key)
        st, start, poster = (o["st"], o["start"], o["poster"]) if o else ("", "", "")
        if statuses or not o:
            try:
                st, start, t2, y2, poster = _status(kind, tmdb, s, today)
                title, year = t2 or title, y2 or year
            except Exception:
                pass
        if sh["source"] == "plex_nyt" and st not in ("plex", "delvist"):
            st = "plex"     # 3.40.2: titlen kommer fra Plex selv – den skal ikke vente på, at Seerr har opdaget den (ellers blev den skjult på hylden så længe)
        kunder.run("INSERT OR REPLACE INTO g_shelf_item (shelf_id, pos, kind, tmdb, title, year, poster, added, st, start)"
                   " VALUES (?,?,?,?,?,?,?,?,?,?)", (sid, pos, kind, int(tmdb), title, year, poster,
                                                       o["added"] if o else _iso(), st, start))
        if st == "kan":     # i Prowlarr-køen (som forslagene), så "kan ønskes" bliver tjekket
            kunder.run("INSERT OR IGNORE INTO f_sugg (uid, row, kind, tmdb, title, year, poster, genres, seed, score, sub)"
                       " VALUES (0,'hylde',?,?,?,?,?,'[]',?,1,'')", (kind, int(tmdb), title, year, poster, f"hylde:{sid}"))
    for key in set(old) - keep:
        kunder.run("DELETE FROM g_shelf_item WHERE shelf_id=? AND kind=? AND tmdb=?", (sid, key[0], key[1]))
    st = stats(sid)
    kunder.run("UPDATE g_shelf SET stats=?, err=?, refreshed=? WHERE id=?", (json.dumps(st), err, _iso(), sid))
    return st


def stats(sid):
    n = {"total": 0, "plex": 0, "kan": 0, "andet": 0}
    for r in kunder.rows("SELECT st, kind, tmdb FROM g_shelf_item WHERE shelf_id=?", (sid,)):
        n["total"] += 1
        if r["st"] in ("plex", "delvist"):
            n["plex"] += 1
        elif r["st"] == "kan":
            n["kan"] += 1
        else:
            n["andet"] += 1
    return n


def refresh_all(statuses=True):
    for sh in shelves():
        if sh["source"] in AUTO or not sh["enabled"]:
            continue
        try:
            refresh(sh["id"], statuses)
        except Exception as e:
            _state["err"] = e.__class__.__name__
        time.sleep(1)
    _state["last_refresh" if not statuses else "last_status"] = _iso()


PLEX_KILDER, PLEX_MINUTTER = ("plex_nyt", "plex_samling"), 10


def refresh_plex():
    """3.40.2: hylder, der kommer direkte fra Plex ("Nyt på Stream365" og Plex-samlinger), hentes hvert 10. minut – før hver 3. time,
    så nye premierer manglede i guiden i timevis (Jesper 9. dec.). Kun nye titler slås op hos Seerr; resten beholder deres status. Returnerer antal hylder."""
    n = 0
    for sh in shelves():
        if sh["source"] not in PLEX_KILDER or not sh["enabled"]:
            continue
        try:
            refresh(sh["id"], statuses=False)
            n += 1
        except Exception as e:
            _state["err"] = e.__class__.__name__
        time.sleep(1)
    _state["last_plex"] = _iso()
    return n


def loop():
    last_night, last_status, last_plex = None, 0.0, time.time()
    while True:
        try:
            now = _now()
            if time.time() - last_plex > PLEX_MINUTTER * 60:
                last_plex = time.time()
                refresh_plex()
            if now.hour == 2 and last_night != now.date():      # titlerne hentes igen om natten (efter forslagene kl. 01)
                last_night = now.date()
                refresh_all(statuses=True)
                last_status = time.time()
            elif time.time() - last_status > 3 * 3600:           # status (i Plex / på vej …) hver 3. time
                last_status = time.time()
                refresh_all(statuses=True)
        except Exception as e:
            _state["err"] = e.__class__.__name__
        time.sleep(120)


def start():
    threading.Thread(target=loop, daemon=True, name="hylder").start()


# ---------------------------------------------------------------- til guiden

def _seen_set(uid):
    hit = _seen.get(int(uid))
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    try:
        _, allset = forslag.seen(int(uid))
    except Exception:
        allset = hit[1] if hit else set()
    _seen[int(uid)] = (time.time(), allset)
    return allset


def _badge(st, start, av, s):
    """(mærke, eta) – guiden viser mærket på plakaten."""
    if st == "plex":
        return "SE NU", None
    if st == "delvist":
        return "DELVIST", None
    if st == "paavej":
        return "SØGES", None
    if st == "udkommer":
        try:
            d = datetime.date.fromisoformat(start)
            return "UDKOMMER " + f"{d.day}. {['JAN', 'FEB', 'MAR', 'APR', 'MAJ', 'JUN', 'JUL', 'AUG', 'SEP', 'OKT', 'NOV', 'DEC'][d.month - 1]}" + \
                (f" {d.year}" if d.year != datetime.date.today().year else ""), None
        except ValueError:
            return "UDKOMMER", None
    if st == "auto":
        return "KOMMER AUTOMATISK", None
    if av and av.get("found"):
        return "KLAR", find.estimate(av.get("best"), s)
    if av:
        return "KAN IKKE SKAFFES LIGE NU", None
    return "KAN ØNSKES", None


def _in_plex(st):
    return st in ("plex", "delvist")


def _card(kind, tmdb, title, year, poster, badge, eta, sub=""):
    c = {"type": kind, "id": int(tmdb), "title": title, "year": year, "poster": poster, "badge": badge}
    if eta is not None:
        c["eta"] = eta
    if sub:
        c["sub"] = sub
    return c


def _order(items, sh):
    """Titler i Plex øverst (Jesper), og inden for hver gruppe hyldens rækkefølge."""
    if sh["sort"] == "random":
        rnd = random.Random(f"{datetime.date.today()}:{sh['id']}")
        rnd.shuffle(items)
    elif sh["sort"] == "new":
        items.sort(key=lambda x: str(x.get("_year") or ""), reverse=True)
    if sh.get("plex_first", 1) != 0:      # 3.9.0: kan slås fra pr. hylde (Jesper) – så gælder kun rækkefølgen
        items.sort(key=lambda x: 0 if x["_plex"] else 1)
    for x in items:
        x.pop("_plex", None)
        x.pop("_year", None)
    return items


def _active(sh, today):
    if not sh["enabled"]:
        return False
    if sh["date_from"] and today < datetime.date.fromisoformat(sh["date_from"]):
        return False
    if sh["date_to"] and today > datetime.date.fromisoformat(sh["date_to"]):
        return False
    return True


def _who_ok(sh, c):
    fam = c["kind"] == "egen"
    if sh["who"] == "family":
        return fam
    if sh["who"] == "points":
        from . import point
        return point.on() and not fam
    return True


def _head(sh):
    h = {"head": sh["head"], "icon": sh["icon"] or "film"}
    if sh["head"] != "text" and sh["icon"] == "upload" and sh["icon_img"]:
        # 3.40.0: ikonet sendes ikke længere med som selve billedet (ni ikoner fyldte 915 kB af et svar på 1 MB ved hver visning af forsiden,
        # målt 9. dec.) – guiden henter det for sig på en adresse, browseren kan gemme. v skifter, når billedet skiftes.
        h["icon_img"] = "/api/ikon/%d?v=%s" % (int(sh["id"]), hashlib.sha1(str(sh["icon_img"]).encode()).hexdigest()[:10])
    return h


def icon_bytes(sid):
    """Hyldens uploadede ikon som (medietype, bytes) – eller (None, None). Til guidens adresse /api/ikon/<nr>."""
    try:
        sh = kunder.one("SELECT icon_img FROM g_shelf WHERE id=?", (int(sid),))
    except (TypeError, ValueError):
        return None, None
    m = re.match(r"^data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)$", str((sh or {}).get("icon_img") or ""))
    if not m:
        return None, None
    try:
        return "image/" + m.group(1), base64.b64decode(m.group(2))
    except ValueError:
        return None, None


def _avail_alle():
    """3.40.0: alle Prowlarr-svar i ét opslag. Forsiden slog før hver "kan ønskes"-titel op for sig (764 opslag pr. visning, målt 9. dec.)."""
    return {r["key"]: r for r in kunder.rows("SELECT key, found, data FROM f_avail")}


def _avail_fra(alle, kind, tmdb):
    """Som forslag._avail, men fra _avail_alle(). Serier, hvis svar er fra før 2.22.7 (uden "complete"), sendes til forslag._avail, som beder køen tjekke dem igen."""
    row = alle.get(f"{kind}:{int(tmdb)}")
    if not row:
        return None
    av = {"found": bool(row["found"]), **json.loads(row["data"] or "{}")}
    if kind == "tv" and av["found"] and "complete" not in av:
        return forslag._avail(kind, tmdb)
    if kind == "tv" and not av.get("complete"):
        av["found"] = False
    return av


def _auto_rows(sh, uid, hide, s):
    """Automatiske hylder ud fra kundens forslag (f_sugg). "{titel}" i navnet = én række pr. titel (højst 3)."""
    src = sh["source"]
    row = {"forslag_plex": "plex", "forslag": "seed"}.get(src, src)
    lst = kunder.rows("SELECT * FROM f_sugg WHERE uid=? AND row=? ORDER BY score DESC", (int(uid), row))
    if not lst:
        return []
    groups = {}
    for x in lst:
        if src == "forslag_plex":
            badge, eta = "SE NU", None
        else:
            av = forslag._avail(x["kind"], x["tmdb"])
            if not av or not av.get("found"):
                continue     # forslag til ønsker: kun dem, vi kan skaffe (som før)
            badge, eta = "KLAR", find.estimate(av.get("best"), s)
        c = _card(x["kind"], x["tmdb"], x["title"], x["year"], x["poster"], badge, eta, x["sub"] or "")
        if sh["show"] == "plex" and badge != "SE NU" or sh["show"] == "wish" and badge == "SE NU":
            continue
        groups.setdefault(x["seed"] or "", []).append(c)
    per_seed = "{titel}" in sh["name"]
    out = []
    if per_seed:
        try:
            run = kunder.one("SELECT seeds FROM f_sugg_run WHERE uid=?", (int(uid),))
            order = json.loads(run["seeds"] or "[]") if run else []
        except Exception:
            order = []
        for seed in sorted(groups, key=lambda g: order.index(g) if g in order else 99)[:3]:
            items = groups[seed][:sh["max_items"]]
            if len(items) >= 2:
                out.append((sh["name"].replace("{titel}", seed), items))
    else:
        mixed, i = [], 0
        lists = list(groups.values())
        while len(mixed) < sh["max_items"] and any(i < len(g) for g in lists):
            for g in lists:
                if i < len(g):
                    mixed.append(g[i])
            i += 1
        if len(mixed) >= 2:
            out.append((sh["name"].replace("{titel}", "").strip(" ·–"), mixed[:sh["max_items"]]))
    return out


def _gname(sh):
    """Navnet i kundens Tilpas-liste – "{titel}" bliver til "…"."""
    return re.sub(r"\s+", " ", sh["name"].replace("{titel}", "…")).strip()


def for_guide(uid, c, hide=True):
    s = find.settings()
    today = datetime.date.today()
    seen = _seen_set(uid) if hide else set()
    out = []
    AV = None
    for sh in shelves():
        try:
            if not _active(sh, today) or not _who_ok(sh, c):
                continue
            if sh["source"] in AUTO:
                for title, items in _auto_rows(sh, uid, hide, s):
                    out.append({"id": f"{sh['id']}:{title}", "shelf": sh["id"], "title": title, "name": _gname(sh), "view": sh["view"], **_head(sh),
                                "items": items})
                continue
            items = []
            for x in kunder.rows("SELECT * FROM g_shelf_item WHERE shelf_id=? ORDER BY pos", (sh["id"],)):
                if (x["kind"], x["tmdb"]) in seen:
                    continue
                plex = _in_plex(x["st"])
                if sh["show"] == "plex" and not plex or sh["show"] == "wish" and plex:
                    continue
                av = None
                if x["st"] == "kan":
                    if AV is None:
                        AV = _avail_alle()
                    av = _avail_fra(AV, x["kind"], x["tmdb"])
                badge, eta = _badge(x["st"], x["start"], av, s)
                if badge.startswith("KAN IKKE"):
                    continue                    # 3.56.0: "Fås ikke" hjælper ingen – titlen kommer på hylden, når natsøgningen finder den (kan stadig søges frem)
                cd = _card(x["kind"], x["tmdb"], x["title"], x["year"], x["poster"], badge, eta)
                # 3.11.2: "Nyeste først" går efter hele udgivelsesdatoen (film: premiere, serie: første afsnit) – ikke kun året,
                # så film og serier fra flere lister blandes efter dato (Jesper 3. dec.)
                cd["_plex"], cd["_year"] = plex, x["start"] or (f"{x['year']}-00-00" if x["year"] else "")
                items.append(cd)
            items = _order(items, sh)[:sh["max_items"]]
            if items:
                out.append({"id": str(sh["id"]), "shelf": sh["id"], "title": sh["name"], "name": _gname(sh), "view": sh["view"], **_head(sh),
                            "items": items, "count": len(items)})
        except Exception:
            continue
    return {"shelves": out}


# ---------------------------------------------------------------- Fangarr › Guide › Forside

def _out(sh):
    d = dict(sh)
    d["icon_img"] = bool(sh["icon_img"])
    d["stats"] = json.loads(sh["stats"] or "null")
    d["source_name"] = SOURCES.get(sh["source"], sh["source"])
    return d


@admin.get("")
def a_list():
    return {"shelves": [_out(x) for x in shelves()], "sources": SOURCES, "icons": ICONS,
            "mdblist_key": bool((os.environ.get("MDBLIST_APIKEY") or "").strip()), "state": _state}


@admin.post("")
async def a_save(req: Request):
    b = await req.json()
    sid = save(b)
    st, err = None, ""
    try:
        st = refresh(sid, statuses=True)
    except Exception as e:
        err = str(e)[:200] if isinstance(e, RuntimeError) else "Titlerne kunne ikke hentes lige nu (" + e.__class__.__name__ + ")."
    return {"id": sid, "stats": st, "error": err or (icon_note(sid) if b.get("icon_img") else ""), "info": _ICON_INFO.pop(sid, "")}


@admin.post("/order")
async def a_order(req: Request):
    b = await req.json()
    reorder([int(x) for x in b.get("ids") or []])
    return {"ok": True}


@admin.post("/{sid}/refresh")
def a_refresh(sid: int):
    try:
        return {"stats": refresh(sid, statuses=True)}
    except Exception as e:
        raise HTTPException(502, str(e)[:200] if isinstance(e, RuntimeError) else "Titlerne kunne ikke hentes lige nu.") from None


@admin.post("/{sid}/icon")
async def a_icon(sid: int, req: Request):
    b = await req.json()
    set_icon(sid, b.get("data"))
    return {"ok": True, "note": icon_note(sid), "info": _ICON_INFO.pop(sid, "")}


@admin.delete("/{sid}")
def a_delete(sid: int):
    kunder.run("DELETE FROM g_shelf_item WHERE shelf_id=?", (sid,))
    kunder.run("DELETE FROM g_shelf WHERE id=?", (sid,))
    return {"ok": True}


@admin.get("/plex")
def a_plex():
    try:
        return {"libraries": plex_libraries(), "collections": plex_collections()}
    except Exception:
        return {"libraries": [], "collections": [], "error": "Plex svarer ikke lige nu."}


@admin.get("/{sid}/items")
def a_items(sid: int):
    return {"items": [dict(x) for x in kunder.rows("SELECT kind, tmdb, title, year, st, start FROM g_shelf_item WHERE shelf_id=?"
                                                    " ORDER BY pos LIMIT 300", (sid,))]}
