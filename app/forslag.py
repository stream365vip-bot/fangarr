"""Find og ønsk – anden omgang, del 1 (Fangarr 2.10.0): "Fordi du så …"-forslag i guiden.

Regler (Jesper, 29. nov. 2026):
- Forslagene bygger på det, kunden SELV har set (Tautulli) – andre brugere nævnes aldrig.
- Kun titler, der hverken ligger på Stream365, er på vej eller kommer af sig selv.
- Kun kendte titler: mindst 500 stemmer på TMDB (film) / 200 (serier) og mindst 6,5 i bedømmelse.
- Kun titler, vi kan skaffe: Prowlarr-tjekket i baggrunden (find.check, husket i f_avail). Ikke tjekket = vises ikke.
- Opstart (de første 14 dage): tjek hele døgnet, højst forslag_per_time i timen. Derefter kun om natten 01:00–03:30
  (højst forslag_nat_max) – så det ikke rammer backuppen kl. 04:00.
"""
import datetime
import json
import re
import threading
import time

import httpx

from . import find, find_spor, kunder

D = {}      # tautulli, tautulli_enabled, log
GENRES = {28: "Action", 12: "Eventyr", 16: "Animation", 35: "Komedie", 80: "Krimi", 99: "Dokumentar", 18: "Drama",
          10751: "Familie", 14: "Fantasy", 36: "Historie", 27: "Gyser", 10402: "Musik", 9648: "Mysterium", 10749: "Romantik",
          878: "Sci-fi", 53: "Thriller", 10752: "Krig", 37: "Western", 10759: "Action og eventyr", 10762: "Børn",
          10764: "Reality", 10765: "Sci-fi og fantasy", 10766: "Sæbeopera", 10767: "Talkshow", 10768: "Krig og politik"}
SEEDS = 5               # 2.22.7: de 5 seneste forskellige titler (en serie tæller én gang) bruges som udgangspunkt
KEEP = 50               # 2.22.7: højst 50 "Fordi du så"-forslag pr. kunde, fordelt ligeligt på titlerne
ROW_MAX = 12
_lock = threading.Lock()
_busy = set()
_state = {"checks": [], "night": None, "night_n": 0, "last_run": None, "last_check": None, "last_err": ""}


def setup(**deps):
    D.update(deps)


def init():
    kunder.run("CREATE TABLE IF NOT EXISTS f_rk (rk TEXT PRIMARY KEY, kind TEXT, tmdb INTEGER, title TEXT)")
    cols = {r["name"] for r in kunder.rows("PRAGMA table_info(f_sugg)")}
    if cols and "row" not in cols:
        kunder.run("DROP TABLE f_sugg")      # 2.11.0: ny opbygning (rækker) – tabellen er kun en mellemregning
    kunder.run("CREATE TABLE IF NOT EXISTS f_sugg (uid INTEGER, row TEXT, kind TEXT, tmdb INTEGER, title TEXT, year TEXT, poster TEXT,"
               " genres TEXT, seed TEXT, score REAL, sub TEXT, PRIMARY KEY (uid, row, kind, tmdb))")
    kunder.run("CREATE TABLE IF NOT EXISTS f_sugg_run (uid INTEGER PRIMARY KEY, at TEXT, seeds TEXT)")


def _log():
    return D.get("log")


def _now_local():
    return datetime.datetime.now()     # containeren kører med TZ=Europe/Copenhagen


# ---------------------------------------------------------------- hvad kunden har set

def _resolve(rk, kind, title):
    """Plex-nøgle → TMDB-id (husket i f_rk). None, hvis titlen ikke længere ligger i Plex."""
    rk = str(rk or "")
    if not rk:
        return None
    row = kunder.one("SELECT * FROM f_rk WHERE rk=?", (rk,))
    if row:
        return row["tmdb"] or None
    tmdb = 0
    try:
        md = ((find_spor._plex_get(f"/library/metadata/{rk}", includeGuids=1) or {}).get("Metadata") or [{}])[0]
        g = next((x.get("id") for x in md.get("Guid") or [] if str(x.get("id", "")).startswith("tmdb://")), "")
        tmdb = int(g.split("://")[1]) if g else 0
    except httpx.HTTPStatusError as e:
        if e.response.status_code != 404:
            return None
        tmdb = 0        # ligger ikke længere i Plex – huskes, så Plex ikke spørges igen
    except Exception:
        return None     # Plex svarer ikke – prøv igen næste gang (huskes ikke)
    kunder.run("INSERT OR REPLACE INTO f_rk (rk, kind, tmdb, title) VALUES (?,?,?,?)", (rk, kind, tmdb, title or ""))
    return tmdb or None


def seen(uid):
    """[(kind, tmdb, titel)] – det kunden har set, nyeste først (uden gentagelser) – og mængden af alt set."""
    d = D["tautulli"]("get_history", user_id=int(uid), length=400, order_column="date", order_dir="desc") or {}
    out, keys, allset = [], set(), set()
    for r in d.get("data") or []:
        mt = r.get("media_type")
        if mt == "movie":
            kind, rk, title = "movie", r.get("rating_key"), r.get("full_title") or r.get("title")
            if int(r.get("percent_complete") or 0) < 40:
                continue
        elif mt == "episode":
            kind, rk, title = "tv", r.get("grandparent_rating_key"), r.get("grandparent_title")
        else:
            continue
        if (kind, str(rk)) in keys:
            continue
        keys.add((kind, str(rk)))
        tmdb = _resolve(rk, kind, title)
        if tmdb:
            allset.add((kind, tmdb))
            out.append((kind, tmdb, title or ""))
    return out, allset


# ---------------------------------------------------------------- forslag

def _ok(kind, r, s, today):
    mi = r.get("mediaInfo") or {}
    if mi.get("status") not in (None, 1, 7):            # 2–5: på vej / i Plex; 6: afvist
        return False
    votes, rating = int(r.get("voteCount") or 0), float(r.get("voteAverage") or 0)
    if votes < int(s["forslag_min_stemmer_film" if kind == "movie" else "forslag_min_stemmer_serie"]):
        return False
    if rating < float(s["forslag_min_bedoemmelse"]):
        return False
    start = find._date(r.get("releaseDate") if kind == "movie" else r.get("firstAirDate"))
    if not start or start > today:
        return False
    return not find._is_auto(kind, r, s)


ROWS = ("seed", "fs", "serie", "actor", "klassik")   # rækkefølgen i guiden
SEEN_DETAILS = 15
_DET = {}


def _det(kind, tmdb):
    """Titlens detaljer fra Seerr (medvirkende, genrer, filmserie) – husket 6 timer."""
    key = (kind, int(tmdb))
    hit = _DET.get(key)
    if hit and time.time() - hit[0] < 6 * 3600:
        return hit[1]
    d = find._sx(f"/{kind}/{int(tmdb)}", language="da") or {}
    _DET[key] = (time.time(), d)
    return d


def _item(k, r):
    return {"kind": k, "tmdb": int(r["id"]), "title": r.get("title") or r.get("name") or "",
            "year": (r.get("releaseDate") or r.get("firstAirDate") or "")[:4],
            "poster": (find.IMG + "w185" + r["posterPath"]) if r.get("posterPath") else "",
            "genres": r.get("genreIds") or [g.get("id") for g in r.get("genres") or [] if g.get("id")]}


def _free(r):
    return (r.get("mediaInfo") or {}).get("status") in (None, 1, 7)


def build(uid):
    """Beregn kundens forslag (gemt i f_sugg). Returnerer antallet."""
    s = find.settings()
    today = datetime.date.today()
    hist, allset = seen(uid)
    seeds = hist[:SEEDS]
    # 2.22.7: både film og serier – har kunden kun set én slags for nylig, kommer den nyeste af den anden slags med
    kinds = {k for k, _, _ in seeds}
    if len(seeds) == SEEDS and len(kinds) == 1:
        other = next((h for h in hist[SEEDS:] if h[0] not in kinds), None)
        if other:
            seeds = seeds[:-1] + [other]
    out = []      # (row, seed, score, item)

    # 1) Fordi du så …
    cand, pcand = {}, {}
    for i, (kind, tmdb, title) in enumerate(seeds):
        weight = 1.0 - i * 0.08
        for path in (f"/{kind}/{tmdb}/recommendations", f"/{kind}/{tmdb}/similar"):
            try:
                res = (find._sx(path, language="da") or {}).get("results") or []
            except Exception:
                continue
            for pos, r in enumerate(res[:20]):
                k = r.get("mediaType") or kind
                if k not in ("movie", "tv") or not r.get("id") or (k, r["id"]) in allset:
                    continue
                if (r.get("mediaInfo") or {}).get("status") in (4, 5):     # 3.4.0: ligger på Stream365 – til "se nu"-hylderne
                    key = (k, int(r["id"]))
                    sc = weight * (1.0 - pos * 0.02) + float(r.get("voteAverage") or 0) / 20
                    if key not in pcand or pcand[key][1] < sc:
                        pcand[key] = [title, sc, _item(k, r)]
                    continue
                if not _ok(k, r, s, today):
                    continue
                key = (k, int(r["id"]))
                sc = weight * (1.0 - pos * 0.02) + float(r.get("voteAverage") or 0) / 20
                c = cand.get(key)
                if c:
                    c[1] += sc * 0.6       # foreslået ud fra flere titler, kunden har set
                else:
                    cand[key] = [title, sc, _item(k, r)]
    # 2.22.7: fordelt ligeligt – på skift fra hver titel (bedste først), så én titel ikke fylder det hele
    groups = {}
    for key, (seed, sc, it) in sorted(cand.items(), key=lambda t: -t[1][1]):
        groups.setdefault(seed, []).append((sc, it))
    order = [t for _, _, t in seeds if t in groups] + [g for g in groups if g not in {t for _, _, t in seeds}]
    picked, i = 0, 0
    while picked < KEEP and any(i < len(groups[g]) for g in order):
        for g in order:
            if i < len(groups[g]) and picked < KEEP:
                sc, it = groups[g][i]
                out.append(("seed", g, sc, it))
                picked += 1
        i += 1

    # 3.4.0: samme fordeling for titler, der ligger på Stream365 (rækken "plex")
    pgroups = {}
    for key, (seed, sc, it) in sorted(pcand.items(), key=lambda t: -t[1][1]):
        pgroups.setdefault(seed, []).append((sc, it))
    porder = [t for _, _, t in seeds if t in pgroups]
    picked, i = 0, 0
    while picked < KEEP and any(i < len(pgroups[g]) for g in porder):
        for g in porder:
            if i < len(pgroups[g]) and picked < KEEP:
                sc, it = pgroups[g][i]
                out.append(("plex", g, sc, it))
                picked += 1
        i += 1

    dets = []
    for kind, tmdb, title in hist[:SEEN_DETAILS]:
        try:
            dets.append((kind, tmdb, title, _det(kind, tmdb)))
        except Exception:
            continue

    # 2) Gør din filmserie færdig – de dele af en filmserie, kunden er i gang med, som mangler
    done_col = set()
    for kind, tmdb, title, d in dets:
        cid = (d.get("collection") or {}).get("id")
        if kind != "movie" or not cid or cid in done_col:
            continue
        done_col.add(cid)
        try:
            cd = find._sx(f"/collection/{int(cid)}", language="da") or {}
        except Exception:
            continue
        for n, p in enumerate(sorted(cd.get("parts") or [], key=lambda x: x.get("releaseDate") or "9999")):
            if not p.get("id") or ("movie", p["id"]) in allset or not _free(p):
                continue
            rd = find._date(p.get("releaseDate"))
            if not rd or rd > today or find._is_auto("movie", p, s):
                continue
            it = _item("movie", p)
            it["sub"] = f"Del {n + 1} af {cd.get('name') or 'filmserien'}"
            out.append(("fs", cd.get("name") or "", 10 - n * 0.1, it))

    # 3) Gør serien færdig – sæsoner af serier, kunden har set, som kan ønskes
    for kind, tmdb, title, d in dets:
        if kind != "tv":
            continue
        try:
            full = find.details("tv", tmdb)
        except Exception:
            continue
        kan = [x["n"] for x in full.get("seasons") or [] if x["state"] == "kan"]
        if not kan:
            continue
        it = _item("tv", {"id": tmdb, "name": full.get("title") or title, "firstAirDate": full.get("year") or "",
                          "posterPath": None, "genres": []})
        it["poster"] = (full.get("poster") or "").replace("/w342/", "/w185/")
        it["year"] = full.get("year") or ""
        it["sub"] = (f"Sæson {kan[0]} kan ønskes" if len(kan) == 1 else f"{len(kan)} sæsoner kan ønskes")
        out.append(("serie", "", 5 + len(kan) * 0.01, it))

    # 4) Mere med [skuespiller], du har set
    count, names = {}, {}
    for kind, tmdb, title, d in dets:
        for c in ((d.get("credits") or {}).get("cast") or [])[:6]:
            if c.get("id"):
                count[c["id"]] = count.get(c["id"], 0) + 1
                names[c["id"]] = c.get("name") or ""
    best = sorted([(n, pid) for pid, n in count.items() if n >= 2], reverse=True)[:1]
    for n, pid in best:
        try:
            cr = (find._sx(f"/person/{int(pid)}/combined_credits", language="da") or {}).get("cast") or []
        except Exception:
            cr = []
        for r in sorted(cr, key=lambda x: -int(x.get("voteCount") or 0))[:40]:
            k = r.get("mediaType")
            if k not in ("movie", "tv") or not r.get("id") or (k, r["id"]) in allset or not _ok(k, r, s, today):
                continue
            out.append(("actor", names[pid], float(r.get("voteAverage") or 0), _item(k, r)))

    # 5) Klassikere i din yndlingsgenre (film, mindst 15 år gamle)
    gcount = {}
    for kind, tmdb, title, d in dets:
        if kind == "movie":
            for g in d.get("genres") or []:
                if g.get("id") in GENRES:
                    gcount[g["id"]] = gcount.get(g["id"], 0) + 1
    if gcount:
        g = max(gcount.items(), key=lambda t: t[1])[0]
        cut = today.replace(year=today.year - 15)
        for page in (1, 2):
            try:
                res = (find._sx("/discover/movies", page=page, language="da", genre=g, sortBy="vote_average.desc",
                                voteCountGte=2000, primaryReleaseDateLte=cut.isoformat()) or {}).get("results") or []
            except Exception:
                break
            for r in res:
                rd = find._date(r.get("releaseDate"))
                if not r.get("id") or ("movie", r["id"]) in allset or not rd or rd > cut or not _ok("movie", r, s, today):
                    continue
                out.append(("klassik", GENRES[g], float(r.get("voteAverage") or 0), _item("movie", r)))

    kunder.run("DELETE FROM f_sugg WHERE uid=?", (int(uid),))
    per = {}
    for row, seed, sc, it in out:
        if per.get(row, 0) >= (KEEP if row in ("seed", "plex") else 20):
            continue
        per[row] = per.get(row, 0) + 1
        kunder.run("INSERT OR REPLACE INTO f_sugg (uid, row, kind, tmdb, title, year, poster, genres, seed, score, sub) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                   (int(uid), row, it["kind"], it["tmdb"], it["title"], it["year"], it["poster"], json.dumps(it["genres"]), seed, sc,
                    it.get("sub") or ""))
    kunder.run("INSERT OR REPLACE INTO f_sugg_run (uid, at, seeds) VALUES (?,?,?)",
               (int(uid), find._iso(find._now()), json.dumps([t for _, _, t in seeds], ensure_ascii=False)))
    _state["last_run"] = find._iso(find._now())
    return sum(per.values())


def build_async(uid):
    with _lock:
        if uid in _busy:
            return
        _busy.add(uid)

    def run():
        try:
            build(uid)
        except Exception as e:
            _state["last_err"] = e.__class__.__name__
            if _log():
                _log().warning("Forslag: kunne ikke beregne for en kunde (%s)", e.__class__.__name__)
        finally:
            with _lock:
                _busy.discard(uid)
    threading.Thread(target=run, daemon=True).start()


def _avail(kind, tmdb):
    """Prowlarr-svaret for et forslag. 2.22.7: serier tæller kun som fundet, når alle udkomne sæsoner kan skaffes
    (Jesper 30. nov.). Svar fra før 2.22.7 (uden "complete") tjekkes igen af køen."""
    key = f"{kind}:{int(tmdb)}"
    row = kunder.one("SELECT found, data, next_check FROM f_avail WHERE key=?", (key,))
    if not row:
        return None
    av = {"found": bool(row["found"]), **json.loads(row["data"] or "{}")}
    if kind == "tv" and av["found"] and "complete" not in av:
        kunder.run("UPDATE f_avail SET next_check=? WHERE key=? AND next_check>?", (find._iso(find._now()), key, find._iso(find._now())))
        av["found"] = False
    elif kind == "tv" and not av.get("complete"):
        av["found"] = False
    return av


def rows_for(uid, genre=None):
    """Guidens rækker: kun forslag, der er tjekket og fundet i Prowlarr."""
    s = find.settings()
    if not s.get("forslag_on", True):
        return {"rows": [], "genres": [], "ready": True}
    run = kunder.one("SELECT at, seeds FROM f_sugg_run WHERE uid=?", (int(uid),))
    fresh = run and (find._now() - (find._parse(run["at"]) or find._now())).total_seconds() < 86400
    if not fresh and D.get("tautulli_enabled", lambda: False)():
        build_async(int(uid))
    items, gcount = [], {}
    for x in kunder.rows("SELECT * FROM f_sugg WHERE uid=? AND row != 'plex' ORDER BY score DESC", (int(uid),)):
        av = _avail(x["kind"], x["tmdb"])
        if not av or not av.get("found"):
            continue
        gs = json.loads(x["genres"] or "[]")
        if x["row"] == "seed":
            for g in gs:
                if g in GENRES:
                    gcount[g] = gcount.get(g, 0) + 1
        items.append((x, gs, av))
    genres = [{"id": g, "name": GENRES[g]} for g, n in sorted(gcount.items(), key=lambda t: -t[1]) if n >= 2][:8]

    def card(x, av):
        c = {"type": x["kind"], "id": x["tmdb"], "title": x["title"], "year": x["year"], "poster": x["poster"],
             "eta": find.estimate(av.get("best"), s)}
        if x["sub"]:
            c["sub"] = x["sub"]
        return c
    rows = []
    if genre:
        try:
            g = int(genre)
        except (TypeError, ValueError):
            g = None
        if g in GENRES:
            pick, seen_ids = [], set()
            for x, gs, av in items:
                if g in gs and (x["kind"], x["tmdb"]) not in seen_ids:
                    seen_ids.add((x["kind"], x["tmdb"]))
                    pick.append(card(x, av))
            if pick:
                rows.append({"title": f"{GENRES[g]} til dig", "items": pick[:ROW_MAX * 2]})
        return {"rows": rows, "genres": genres, "ready": bool(run)}
    shown = set()

    def take(lst, n=ROW_MAX):
        res = []
        for x, av in lst:
            k = (x["kind"], x["tmdb"])
            if k in shown:
                continue
            res.append((k, card(x, av)))
            if len(res) >= n:
                break
        return res
    by_seed = {}
    for x, gs, av in items:
        if x["row"] == "seed":
            by_seed.setdefault(x["seed"], []).append((x, av))
    try:
        order = json.loads((run or {})["seeds"] or "[]") if run else []
    except Exception:
        order = []
    for seed, lst in sorted(by_seed.items(), key=lambda t: order.index(t[0]) if t[0] in order else 99)[:SEEDS]:   # 2.22.7: en række pr. titel, nyeste først
        got = take(lst)
        if len(got) >= 2:
            shown.update(k for k, _ in got)
            rows.append({"title": f"Fordi du så {seed}", "items": [c for _, c in got]})
    titles = {"fs": "Gør din filmserie færdig", "serie": "Gør serien færdig", "actor": "Mere med {seed}, du har set",
              "klassik": "Klassikere i din yndlingsgenre · {seed}"}
    for row in ROWS[1:]:
        lst = [(x, av) for x, gs, av in items if x["row"] == row]
        if row == "fs":
            lst.sort(key=lambda t: (t[0]["seed"], -t[0]["score"]))
        got = take(lst)
        if len(got) >= (1 if row in ("fs", "serie") else 2):
            shown.update(k for k, _ in got)
            seed = next((x["seed"] for x, _ in lst), "")
            rows.append({"title": titles[row].format(seed=seed), "items": [c for _, c in got]})
    # 2.15.0: forsidens kørende række – blandet på skift fra de titler, kunden senest har set (2.22.7: alle 5)
    front = []
    if not order:
        r2 = kunder.one("SELECT seeds FROM f_sugg_run WHERE uid=?", (int(uid),))
        order = json.loads(r2["seeds"] or "[]") if r2 else []
    lists = [[(x, av) for x, av in by_seed.get(seed, [])] for seed in order[:SEEDS]]
    used = set()
    for i in range(ROW_MAX * 2):
        for lst in lists:
            if i < len(lst):
                x, av = lst[i]
                k = (x["kind"], x["tmdb"])
                if k not in used:
                    used.add(k)
                    c = card(x, av)
                    c["sub"] = f"Fordi du så {x['seed']}"
                    front.append(c)
    return {"rows": rows, "genres": genres, "ready": bool(run),
            "front": {"title": "Til dig – ud fra det, du har set senest", "items": front[:ROW_MAX * 2]} if len(front) >= 3 else None}


# ---------------------------------------------------------------- "Ligner – og kan ønskes" på titelkortet (2.12.0)
_LIGNER = {}


def ligner(kind, tmdb):
    """Lignende titler, der kan ønskes (samme regler som forslagene). Kun fundne vises; resten køres i Prowlarr-køen
    (gemt under kunde 0, rækken "ligner")."""
    key = (kind, int(tmdb))
    hit = _LIGNER.get(key)
    if not hit or time.time() - hit[0] > 6 * 3600:
        s = find.settings()
        today = datetime.date.today()
        cand = {}
        for path in (f"/{kind}/{int(tmdb)}/recommendations", f"/{kind}/{int(tmdb)}/similar"):
            try:
                res = (find._sx(path, language="da") or {}).get("results") or []
            except Exception:
                continue
            for pos, r in enumerate(res[:20]):
                k = r.get("mediaType") or kind
                if k not in ("movie", "tv") or not r.get("id") or (k, r["id"]) in cand or (k, r["id"]) == key or not _ok(k, r, s, today):
                    continue
                it = _item(k, r)
                cand[(k, int(r["id"]))] = (len(cand), it)
        for (k, t), (n, it) in cand.items():
            kunder.run("INSERT OR REPLACE INTO f_sugg (uid, row, kind, tmdb, title, year, poster, genres, seed, score, sub) VALUES (0,'ligner',?,?,?,?,?,?,?,?,'')",
                       (k, t, it["title"], it["year"], it["poster"], json.dumps(it["genres"]), f"{kind}:{tmdb}", 3 - n * 0.05))
        hit = (time.time(), [it for _, it in sorted(cand.values(), key=lambda t: t[0])])
        _LIGNER[key] = hit
    s = find.settings()
    out = []
    for it in hit[1]:
        av = _avail(it["kind"], it["tmdb"])
        if av and av.get("found"):
            out.append({"type": it["kind"], "id": it["tmdb"], "title": it["title"], "year": it["year"], "poster": it["poster"],
                        "eta": find.estimate(av.get("best"), s)})
    return {"items": out[:ROW_MAX]}


def ligner_alle(kind, tmdb):
    """3.37.0 (Buddys bud "Kan ønskes"): lignende titler, der kan ønskes, med det, valget skal bruge –
    [{type, id, title, year, poster, genres, pos, dansk}] i TMDB's rækkefølge. Kun titler, Prowlarr har fundet."""
    ligner(kind, tmdb)                                   # fylder hukommelsen og køen
    hit = _LIGNER.get((kind, int(tmdb)))
    ud = []
    for pos, it in enumerate(hit[1] if hit else []):
        av = _avail(it["kind"], it["tmdb"])
        if av and av.get("found"):
            ud.append({"type": it["kind"], "id": it["tmdb"], "title": it["title"], "year": it["year"], "poster": it["poster"], "genres": it.get("genres") or [],
                       "pos": pos, "dansk": bool((av.get("best") or {}).get("dansk"))})
    return ud


# ---------------------------------------------------------------- Prowlarr-tjek i baggrunden

def _budget():
    """Hvor mange tjek må vi lave nu? Opstart: forslag_per_time i timen hele døgnet. Derefter kun 01:00–03:30."""
    s = find.settings()
    now = _now_local()
    hour_ago = time.time() - 3600
    _state["checks"] = [t for t in _state["checks"] if t > hour_ago]
    start = s.get("forslag_start") or ""
    try:
        startup = now.date() <= datetime.date.fromisoformat(start) + datetime.timedelta(days=int(s["forslag_opstart_dage"]))
    except ValueError:
        startup = True
    if startup:
        return max(0, int(s["forslag_per_time"]) - len(_state["checks"]))
    if not (datetime.time(1, 0) <= now.time() <= datetime.time(3, 30)):
        return 0
    if _state["night"] != now.date():
        _state["night"], _state["night_n"] = now.date(), 0
    return max(0, min(int(s["forslag_per_time"]) * 3 - len(_state["checks"]), int(s["forslag_nat_max"]) - _state["night_n"]))


def first_list():
    """2.23.0: kunderne i "Tjek forslag først for" – ([(navn, [plex-id])], [ukendte navne]). Navne adskilt af linjeskift eller komma."""
    raw = find.settings().get("forslag_foerst") or ""
    names = [n.strip() for n in re.split(r"[\n,;]+", raw) if n.strip()]
    found, unknown = [], []
    for n in names:
        c = kunder.one("SELECT id, name FROM k_customers WHERE lower(trim(name))=lower(?)", (n,))
        if not c:
            unknown.append(n)
            continue
        pids = [r["plex_user_id"] for r in kunder.rows("SELECT plex_user_id FROM k_services WHERE customer_id=? AND service='plex'"
                                                       " AND active=1 AND plex_user_id IS NOT NULL", (c["id"],))]
        found.append((c["name"], pids))
    return found, unknown


def _first_uids():
    return sorted({p for _, ps in first_list()[0] for p in ps})


def build_first():
    """Beregn forslagene for kunderne på listen nu (i baggrunden, én ad gangen)."""
    uids = _first_uids()

    def run():
        for u in uids:
            try:
                build(u)
            except Exception as e:
                _state["last_err"] = f"{e.__class__.__name__}"
            time.sleep(2)
    if uids and D.get("tautulli_enabled", lambda: False)():
        threading.Thread(target=run, daemon=True, name="forslag-foerst").start()


def _queue(limit):
    """Forslag, der mangler et Prowlarr-svar (eller hvis svar er for gammelt): kunderne på "Tjek forslag først"-listen
    først (2.23.0), derefter ikke-tjekkede, bedste først."""
    now = find._iso(find._now())
    first = _first_uids()
    pr = f"MAX(CASE WHEN s.uid IN ({','.join('?' * len(first))}) THEN 1 ELSE 0 END)" if first else "0"
    return kunder.rows(
        f"SELECT kind, tmdb, MAX(score) sc, {pr} pr FROM (SELECT * FROM f_sugg WHERE row != 'plex') s LEFT JOIN f_avail a ON a.key = s.kind || ':' || s.tmdb"
        " WHERE a.key IS NULL OR a.next_check <= ? OR (s.kind = 'tv' AND a.found = 1 AND a.data NOT LIKE '%\"complete\"%')"
        " GROUP BY kind, tmdb ORDER BY pr DESC, (a.key IS NULL) DESC, sc DESC LIMIT ?",
        (*first, now, limit))


def check_some():
    if not find.prowlarr_ok():
        return 0
    s = find.settings()
    if not s.get("forslag_on", True):
        return 0
    if len(find._live) >= int(s["live_per_hour"]) // 2:     # kunderne i guiden går forrest
        return 0
    n = _budget()
    done = 0
    for x in _queue(min(n, 5)):
        r = find.check(x["kind"], x["tmdb"])
        if r.get("busy"):
            break
        _state["checks"].append(time.time())
        _state["night_n"] += 1
        _state["last_check"] = find._iso(find._now())
        done += 1
        time.sleep(3)
    return done


def nightly():
    """Kl. 01: beregn forslag for alle kunder, der har set noget."""
    for r in kunder.rows("SELECT DISTINCT plex_user_id FROM k_services WHERE service='plex' AND active=1 AND plex_user_id IS NOT NULL"):
        try:
            build(int(r["plex_user_id"]))
        except Exception as e:
            _state["last_err"] = e.__class__.__name__
        time.sleep(1)


def loop():
    s = find.settings()
    if not s.get("forslag_start"):
        s["forslag_start"] = datetime.date.today().isoformat()
        find.D["kv_set"](find.SETTINGS_KEY, s)
    last_night = None
    while True:
        try:
            now = _now_local()
            if D.get("tautulli_enabled", lambda: False)() and now.hour == 1 and last_night != now.date():
                last_night = now.date()
                nightly()
            check_some()
        except Exception as e:
            _state["last_err"] = e.__class__.__name__
            if _log():
                _log().warning("Forslag: baggrundsjobbet fejlede (%s)", e.__class__.__name__)
        time.sleep(60)


def start():
    threading.Thread(target=loop, daemon=True).start()


def status():
    n = kunder.one("SELECT COUNT(DISTINCT uid) k, COUNT(*) n FROM f_sugg WHERE uid > 0")
    t = kunder.one("SELECT COUNT(*) n, COALESCE(SUM(a.found),0) f FROM (SELECT DISTINCT kind, tmdb FROM f_sugg) s"
                   " JOIN f_avail a ON a.key = s.kind || ':' || s.tmdb")
    u = kunder.one("SELECT COUNT(*) n FROM (SELECT DISTINCT kind, tmdb FROM f_sugg)")
    fl, unknown = first_list()
    fu = _first_uids()
    fq = 0
    if fu:
        fq = kunder.one(f"SELECT COUNT(*) n FROM (SELECT DISTINCT s.kind, s.tmdb FROM f_sugg s LEFT JOIN f_avail a ON a.key = s.kind || ':' || s.tmdb"
                        f" WHERE s.uid IN ({','.join('?' * len(fu))}) AND (a.key IS NULL OR a.next_check <= ?))", (*fu, find._iso(find._now())))["n"]
    return {"first": {"customers": len(fl), "unknown": unknown, "waiting": fq},
            "customers": n["k"], "suggestions": u["n"], "checked": t["n"], "found": t["f"],
            "checks_last_hour": len(_state["checks"]), "budget_now": _budget(), "last_run": _state["last_run"],
            "last_check": _state["last_check"], "last_err": _state["last_err"]}
