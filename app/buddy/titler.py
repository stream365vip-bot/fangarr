"""Buddys titelkatalog (etape 1b, Fangarr 3.17.0–3.17.1): titlerne fra Plex, fakta fra TMDB og de punkter, Fangarr selv kan regne ud.

- Plex spørges om hvert valgt bibliotek (i bidder a 300 titler). Kun læsning.
- TMDB spørges gennem Seerr, som resten af Fangarr – højst 2 opslag i sekundet.
- Ingen AI. Punkter, AI'en skal afgøre, står slet ikke i tmdb_marks (de vises som "afventer AI").
- Regel fra kataloget: mangler TMDB oplysningen, er værdien None ("ved ikke") – aldrig 0.
"""
import datetime
import json
import time

from . import katalog

D = {}
SIDE = 300                       # titler pr. opslag i Plex
PAUSE = 0.5                      # sekunder mellem TMDB-opslag
FAKTA_DAGE = 30                  # fakta hentes igen efter så mange dage (stemmer og bedømmelse ændrer sig)
OPFRISK_MAX = 500                # højst så mange gamle fakta opfriskes pr. kørsel
FEJL_MAX = 3                     # en titel, TMDB ikke kender, sættes til side efter så mange kørsler
SAMLING_MAX = 8000               # 3.21.0: film uden oplysning om filmserie hentes igen – alle på én nat (ca. en time)
STOP_EFTER = 10                  # så mange opslag i træk uden svar = TMDB/Seerr er nede; kørslen stopper

NORD_SPROG = {"da", "sv", "no", "nb", "nn", "fi", "is"}
NORD_LAND = {"DK", "SE", "NO", "FI", "IS"}
BRIT_LAND = {"GB", "IE"}
SAND_ORD = {"based on true story", "based on a true story", "true story", "based on real events", "based on true events",
            "biography", "biographical", "biopic", "based on real person", "historical figure", "based on memoir or autobiography"}
GENRE = {"komedie": {35}, "drama": {18}, "krimi": {80}, "mysterie": {9648}, "western": {37}, "dokumentar": {99}, "familie": {10751, 10762}}
GENRE_FILM = {"action": {28}, "eventyr": {12}, "scifi": {878}, "fantasy": {14}, "thriller": {53}, "gys": {27}, "romantik": {10749},
              "historisk": {36}, "krig": {10752}, "musik": {10402}}


def _date(v):
    try:
        return datetime.date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def facts_from(kind, d, en=None):
    """Det, vi gemmer om en titel, ud fra Seerrs svar (TMDB). en = samme opslag på engelsk, hvis den danske tekst mangler."""
    d, en = d or {}, en or {}
    lande = [str(c.get("iso_3166_1") or "").upper() for c in d.get("productionCountries") or [] if isinstance(c, dict)]
    if not lande and kind == "tv":
        lande = [str(c).upper() for c in d.get("originCountry") or [] if isinstance(c, str)]
    cert = {}
    if kind == "movie":
        for r in ((d.get("releases") or {}).get("results")) or []:
            c = next((x.get("certification") for x in r.get("release_dates") or [] if x.get("certification")), "")
            if c and r.get("iso_3166_1") in ("DK", "US"):
                cert[r["iso_3166_1"]] = c
    else:
        for r in ((d.get("contentRatings") or {}).get("results")) or []:
            if r.get("rating") and r.get("iso_3166_1") in ("DK", "US"):
                cert[r["iso_3166_1"]] = r["rating"]
    run = d.get("runtime") if kind == "movie" else next((x for x in d.get("episodeRunTime") or [] if x), None)
    f = {"titel": d.get("title") or d.get("name") or "", "original": d.get("originalTitle") or d.get("originalName") or "",
         "dato": str((d.get("releaseDate") if kind == "movie" else d.get("firstAirDate")) or "")[:10],
         "sprog": (d.get("originalLanguage") or "").lower(), "lande": [x for x in lande if x],
         "genrer": [int(g["id"]) for g in d.get("genres") or [] if isinstance(g, dict) and g.get("id")],
         "genre_navne": [g.get("name") for g in d.get("genres") or [] if isinstance(g, dict) and g.get("name")],
         "noegleord": [k.get("name") for k in d.get("keywords") or [] if isinstance(k, dict) and k.get("name")][:40],
         "spilletid": int(run) if run else None,
         "stemmer": int(d["voteCount"]) if d.get("voteCount") is not None else None,
         "bedoemmelse": _num(d.get("voteAverage")),
         "alder": cert, "tekst_da": (d.get("overview") or "").strip(), "tekst_en": (en.get("overview") or "").strip()}
    if kind == "movie":                                          # 3.21.0: filmserien (TMDB's collection), så en liste højst får én fra samme filmserie
        c = d.get("collection") or d.get("belongsToCollection") or d.get("belongs_to_collection")
        f["samling"] = {"id": int(c["id"]), "navn": str(c.get("name") or "")} if isinstance(c, dict) and c.get("id") else None
    if kind == "tv":
        f.update({"saesoner": d.get("numberOfSeasons"), "afsnit": d.get("numberOfEpisodes"),
                  "serie_status": d.get("status") or "", "serie_type": d.get("type") or ""})
    return f


def marks(kind, f, today=None):
    """Værdierne for de punkter, Fangarr selv kan regne ud. None = ved ikke. Punkter, AI'en skal afgøre, er ikke med."""
    today = today or datetime.date.today()
    g = set(f.get("genrer") or [])
    har_genrer = bool(g)
    m = {}

    def ja(key, betingelse, kendt=True):
        m[key] = None if not kendt else (1 if betingelse else 0)

    for key, ids in GENRE.items():
        ja(key, g & ids, har_genrer)
    if kind == "movie":
        for key, ids in GENRE_FILM.items():
            ja(key, g & ids, har_genrer)
    else:
        for key, gid in katalog.SERIE_SAMMENLAGT.items():      # har serien den sammenlagte genre, afgør AI'en punktet
            if not har_genrer:
                m[key] = None
            elif gid not in g:
                m[key] = 0
    if {str(k).lower() for k in f.get("noegleord") or []} & SAND_ORD:
        m["sand_historie"] = 1                                   # ellers afgør AI'en det

    sprog, lande = f.get("sprog") or "", set(f.get("lande") or [])
    if sprog in NORD_SPROG:
        m["nordisk"] = 1
    elif lande & NORD_LAND:
        m["nordisk"] = 0.6
    else:
        m["nordisk"] = 0 if (sprog or lande) else None
    ja("britisk", lande & BRIT_LAND, bool(lande))
    ja("andre_sprog", sprog != "en" and sprog not in NORD_SPROG, bool(sprog))

    m["film"], m["serie"] = (1, 0) if kind == "movie" else (0, 1)
    ja("animation", 16 in g, har_genrer)
    if kind == "movie":
        tid = f.get("spilletid")
        ja("kort_spilletid", tid and tid < 90, bool(tid))
        ja("lang_spilletid", tid and tid > 140, bool(tid))
        m["miniserie"] = m["lang_serie"] = 0
    else:
        m["kort_spilletid"] = m["lang_spilletid"] = 0
        s, a = f.get("saesoner"), f.get("afsnit")
        slut = (f.get("serie_status") or "").lower() in ("ended", "canceled", "cancelled")
        mini = (f.get("serie_type") or "").lower() == "miniseries"
        ja("miniserie", mini or (slut and s == 1 and a and a <= 10), mini or (s is not None and a is not None))
        ja("lang_serie", a and (a >= 30 or (s and s >= 3 and a >= 20)), a is not None)

    dato = _date(f.get("dato"))
    ja("aeldre", dato and dato.year < 1990, bool(dato))
    ja("ny", dato and (today - dato).days <= 5 * 365, bool(dato))

    return m


def udbredelse(kind, f, today=None):
    """'kendt', 'mellem' eller 'overset' ud fra TMDB's stemmetal og de faste grænser i kataloget. None = ingen brugbare tal:
    nordiske titler (TMDB's brugere stemmer næsten ikke på dem), titler uden stemmetal og nye titler med få stemmer."""
    today = today or datetime.date.today()
    n = f.get("stemmer")
    if n is None or (f.get("sprog") or "") in NORD_SPROG or set(f.get("lande") or []) & NORD_LAND:
        return None
    G = katalog.UDBREDELSE[kind]
    if n >= G["kendt"]:
        return "kendt"
    if n >= G["overset"]:
        return "mellem"
    dato = _date(f.get("dato"))
    return "overset" if dato and (today - dato).days >= 365 else None


def _guid_tmdb(m):
    g = next((x.get("id") for x in m.get("Guid") or [] if str(x.get("id", "")).startswith("tmdb://")), "")
    try:
        return int(g.split("://")[1]) if g else 0
    except ValueError:
        return 0


def plex_libraries():
    return [{"key": str(s.get("key")), "title": s.get("title") or "", "type": s.get("type")}
            for s in D["plex_sections"]() if s.get("type") in ("movie", "show")]


def plex_titles(lib, puls=None):
    """Alle titler i ét bibliotek: [{kind, tmdb, title, year, plex_key}] og antal uden TMDB-nummer."""
    kind, typ = ("movie", 1) if lib["type"] == "movie" else ("tv", 2)
    out, uden, start = [], 0, 0
    while True:
        mc = D["plex_get"](f"/library/sections/{lib['key']}/all", type=typ, includeGuids=1,
                           **{"X-Plex-Container-Start": start, "X-Plex-Container-Size": SIDE})
        if mc is None:
            raise RuntimeError("Plex er ikke sat op")
        rows = mc.get("Metadata") or []
        for x in rows:
            tmdb = _guid_tmdb(x)
            if not tmdb:
                uden += 1
                continue
            out.append({"kind": kind, "tmdb": tmdb, "title": x.get("title") or "", "year": x.get("year"), "plex_key": str(x.get("ratingKey") or "")})
            if kind == "tv":                           # 3.47.0: hvad der faktisk ligger i Plex – til "en serie, vi kan nå på en weekend"
                out[-1].update(plex_afsnit=x.get("leafCount"), plex_saesoner=x.get("childCount"),
                               plex_min=round(int(x["duration"]) / 60000) if str(x.get("duration") or "").isdigit() and int(x["duration"]) >= 60000 else None)
        start += len(rows)
        if puls:
            puls()
        if not rows or start >= int(mc.get("totalSize") or 0):
            return out, uden


def hent_fakta(kind, tmdb):
    """Fakta for én titel. Kaster undtagelse, hvis TMDB/Seerr ikke svarer. Returnerer None, hvis TMDB ikke kender titlen."""
    try:
        d = D["tmdb"](f"/{kind}/{int(tmdb)}", language="da")
    except Exception as e:
        if getattr(getattr(e, "response", None), "status_code", 0) == 404:
            return None
        raise
    if not d or not (d.get("title") or d.get("name")):
        return None
    en = None
    if not (d.get("overview") or "").strip():
        time.sleep(D.get("pause", PAUSE))
        try:
            en = D["tmdb"](f"/{kind}/{int(tmdb)}", language="en")
        except Exception:
            en = None
    return facts_from(kind, d, en)


def dumps(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))
