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
import threading
import time

import httpx

from . import find, find_spor, kunder

D = {}      # tautulli, tautulli_enabled, log
GENRES = {28: "Action", 12: "Eventyr", 16: "Animation", 35: "Komedie", 80: "Krimi", 99: "Dokumentar", 18: "Drama",
          10751: "Familie", 14: "Fantasy", 36: "Historie", 27: "Gyser", 10402: "Musik", 9648: "Mysterium", 10749: "Romantik",
          878: "Sci-fi", 53: "Thriller", 10752: "Krig", 37: "Western", 10759: "Action og eventyr", 10762: "Børn",
          10764: "Reality", 10765: "Sci-fi og fantasy", 10766: "Sæbeopera", 10767: "Talkshow", 10768: "Krig og politik"}
SEEDS = 6               # så mange titler, kunden har set for nylig, bruges som udgangspunkt
KEEP = 60               # forslag pr. kunde
ROW_MAX = 12
_lock = threading.Lock()
_busy = set()
_state = {"checks": [], "night": None, "night_n": 0, "last_run": None, "last_check": None, "last_err": ""}


def setup(**deps):
    D.update(deps)


def init():
    kunder.run("CREATE TABLE IF NOT EXISTS f_rk (rk TEXT PRIMARY KEY, kind TEXT, tmdb INTEGER, title TEXT)")
    kunder.run("CREATE TABLE IF NOT EXISTS f_sugg (uid INTEGER, kind TEXT, tmdb INTEGER, title TEXT, year TEXT, poster TEXT,"
               " genres TEXT, seed TEXT, score REAL, PRIMARY KEY (uid, kind, tmdb))")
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


def build(uid):
    """Beregn kundens forslag (gemt i f_sugg). Returnerer antallet."""
    s = find.settings()
    today = datetime.date.today()
    hist, allset = seen(uid)
    seeds = hist[:SEEDS]
    cand = {}
    for i, (kind, tmdb, title) in enumerate(seeds):
        weight = 1.0 - i * 0.08
        for path in (f"/{kind}/{tmdb}/recommendations", f"/{kind}/{tmdb}/similar"):
            try:
                res = (find._sx(path, language="da") or {}).get("results") or []
            except Exception:
                continue
            for pos, r in enumerate(res[:20]):
                k = r.get("mediaType") or kind
                if k not in ("movie", "tv") or not r.get("id") or (k, r["id"]) in allset or not _ok(k, r, s, today):
                    continue
                key = (k, int(r["id"]))
                sc = weight * (1.0 - pos * 0.02) + float(r.get("voteAverage") or 0) / 20
                c = cand.get(key)
                if c:
                    c["score"] += sc * 0.6       # foreslået ud fra flere titler, kunden har set
                else:
                    cand[key] = {"kind": k, "tmdb": key[1], "title": r.get("title") or r.get("name") or "",
                                 "year": (r.get("releaseDate") or r.get("firstAirDate") or "")[:4],
                                 "poster": (find.IMG + "w185" + r["posterPath"]) if r.get("posterPath") else "",
                                 "genres": r.get("genreIds") or [], "seed": title, "score": sc}
    best = sorted(cand.values(), key=lambda c: -c["score"])[:KEEP]
    kunder.run("DELETE FROM f_sugg WHERE uid=?", (int(uid),))
    for c in best:
        kunder.run("INSERT OR REPLACE INTO f_sugg (uid, kind, tmdb, title, year, poster, genres, seed, score) VALUES (?,?,?,?,?,?,?,?,?)",
                   (int(uid), c["kind"], c["tmdb"], c["title"], c["year"], c["poster"], json.dumps(c["genres"]), c["seed"], c["score"]))
    kunder.run("INSERT OR REPLACE INTO f_sugg_run (uid, at, seeds) VALUES (?,?,?)",
               (int(uid), find._iso(find._now()), json.dumps([t for _, _, t in seeds], ensure_ascii=False)))
    _state["last_run"] = find._iso(find._now())
    return len(best)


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
    row = kunder.one("SELECT found, data, next_check FROM f_avail WHERE key=?", (f"{kind}:{int(tmdb)}",))
    if not row:
        return None
    return {"found": bool(row["found"]), **json.loads(row["data"] or "{}")}


def rows_for(uid, genre=None):
    """Guidens rækker: kun forslag, der er tjekket og fundet i Prowlarr."""
    s = find.settings()
    if not s.get("forslag_on", True):
        return {"rows": [], "genres": [], "ready": True}
    run = kunder.one("SELECT at FROM f_sugg_run WHERE uid=?", (int(uid),))
    fresh = run and (find._now() - (find._parse(run["at"]) or find._now())).total_seconds() < 86400
    if not fresh and D.get("tautulli_enabled", lambda: False)():
        build_async(int(uid))
    items, gcount = [], {}
    for x in kunder.rows("SELECT * FROM f_sugg WHERE uid=? ORDER BY score DESC", (int(uid),)):
        av = _avail(x["kind"], x["tmdb"])
        if not av or not av.get("found"):
            continue
        gs = json.loads(x["genres"] or "[]")
        for g in gs:
            if g in GENRES:
                gcount[g] = gcount.get(g, 0) + 1
        items.append((x, gs, av))
    genres = [{"id": g, "name": GENRES[g]} for g, n in sorted(gcount.items(), key=lambda t: -t[1]) if n >= 2][:8]

    def card(x, av):
        return {"type": x["kind"], "id": x["tmdb"], "title": x["title"], "year": x["year"], "poster": x["poster"],
                "eta": find.estimate(av.get("best"), s)}
    rows = []
    if genre:
        try:
            g = int(genre)
        except (TypeError, ValueError):
            g = None
        if g in GENRES:
            pick = [card(x, av) for x, gs, av in items if g in gs][:ROW_MAX * 2]
            if pick:
                rows.append({"title": f"{GENRES[g]} til dig", "items": pick})
    else:
        by_seed = {}
        for x, gs, av in items:
            by_seed.setdefault(x["seed"], []).append(card(x, av))
        for seed, lst in sorted(by_seed.items(), key=lambda t: -len(t[1]))[:2]:
            if len(lst) >= 2:
                rows.append({"title": f"Fordi du så {seed}", "items": lst[:ROW_MAX]})
    return {"rows": rows, "genres": genres, "ready": bool(run)}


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


def _queue(limit):
    """Forslag, der mangler et Prowlarr-svar (eller hvis svar er for gammelt), bedste først."""
    now = find._iso(find._now())
    return kunder.rows(
        "SELECT kind, tmdb, MAX(score) sc FROM f_sugg s LEFT JOIN f_avail a ON a.key = s.kind || ':' || s.tmdb"
        " WHERE a.key IS NULL OR a.next_check <= ? GROUP BY kind, tmdb ORDER BY (a.key IS NULL) DESC, sc DESC LIMIT ?", (now, limit))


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
    n = kunder.one("SELECT COUNT(DISTINCT uid) k, COUNT(*) n FROM f_sugg")
    t = kunder.one("SELECT COUNT(*) n, COALESCE(SUM(a.found),0) f FROM (SELECT DISTINCT kind, tmdb FROM f_sugg) s"
                   " JOIN f_avail a ON a.key = s.kind || ':' || s.tmdb")
    u = kunder.one("SELECT COUNT(*) n FROM (SELECT DISTINCT kind, tmdb FROM f_sugg)")
    return {"customers": n["k"], "suggestions": u["n"], "checked": t["n"], "found": t["f"],
            "checks_last_hour": len(_state["checks"]), "budget_now": _budget(), "last_run": _state["last_run"],
            "last_check": _state["last_check"], "last_err": _state["last_err"]}
