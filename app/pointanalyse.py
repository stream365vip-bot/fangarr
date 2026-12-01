"""Pointanalyse (Fangarr 2.25.0): tal til at sætte prisen på et point i den nye ønskemodel.

Kør på feeder:  docker exec fangarr python -m app.pointanalyse
Læser kun (radarr/sonarr, Seerr, Oversætteren og Fangarrs database) – ændrer intet og sender intet til Telegram.
Skriver en oversigt på skærmen og gemmer alle tal i /config/pointanalyse.json (/opt/fangarr/data på feeder).
Ingen kundenavne, Plex-id'er eller titler i oversigten – kun antal, gennemsnit og fordelinger.
"""

import datetime
import json
import os
import sqlite3
import statistics as st
import sys
import time
from collections import Counter, defaultdict

import httpx

from . import main, oensker

DAYS = int(os.environ.get("ANALYSE_DAGE", "180"))
NOW = datetime.datetime.now(datetime.timezone.utc)
SINCE = NOW - datetime.timedelta(days=DAYS)
EP_DEFAULT, FILM_DEFAULT = 45, 100      # minutter, når TMDB ikke kender spilletiden
OUT = os.path.join(main.DATA_DIR, "pointanalyse.json")


def say(*a):
    print(*a, flush=True)


def q(vals, p):
    vals = sorted(v for v in vals if v is not None)
    if not vals:
        return None
    k = (len(vals) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(vals) - 1)
    return round(vals[lo] + (vals[hi] - vals[lo]) * (k - lo), 2)


def summ(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return {"n": 0}
    return {"n": len(vals), "snit": round(st.mean(vals), 2), "median": q(vals, .5), "p25": q(vals, .25),
            "p75": q(vals, .75), "p90": q(vals, .9), "min": round(min(vals), 2), "max": round(max(vals), 2)}


def get(inst, path, **params):
    r = httpx.get(inst["url"] + "/api/v3" + path, headers={"X-Api-Key": inst["apikey"]}, params=params, timeout=120)
    r.raise_for_status()
    return r.json()


def _date(v):
    try:
        return datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None


# ---------------------------------------------------------------- 1. biblioteket: plads pr. time
def library():
    out = {}
    for name, inst in main.INSTANCES.items():
        try:
            if inst["type"] == "radarr":
                rows = []
                for m in get(inst, "/movie"):
                    f = m.get("movieFile") or {}
                    size, rt = f.get("size") or m.get("sizeOnDisk") or 0, m.get("runtime") or 0
                    if not size or rt < 20:
                        continue
                    res = ((f.get("quality") or {}).get("quality") or {}).get("resolution") or 0
                    rows.append({"gb": size / 1e9, "min": rt, "res": res, "added": m.get("added")})
                by = defaultdict(list)
                for r in rows:
                    by["2160p" if r["res"] >= 2160 else "1080p" if r["res"] >= 1080 else "720p og under"].append(r)
                out[name] = {"type": "radarr", "film": len(rows), "tb": round(sum(r["gb"] for r in rows) / 1000, 2),
                             "spilletid_min": summ([r["min"] for r in rows]),
                             "gb_pr_time": {k: summ([r["gb"] / (r["min"] / 60) for r in v]) for k, v in by.items()},
                             "gb_pr_film": {k: summ([r["gb"] for r in v]) for k, v in by.items()}}
            else:
                rows = []
                for s in get(inst, "/series"):
                    stt = s.get("statistics") or {}
                    files, size, rt = stt.get("episodeFileCount") or 0, stt.get("sizeOnDisk") or 0, s.get("runtime") or 0
                    if not files or not size:
                        continue
                    rt = rt or EP_DEFAULT
                    seasons = [x for x in s.get("seasons") or [] if x.get("seasonNumber")]
                    rows.append({"gb": size / 1e9, "files": files, "min": rt, "seasons": len(seasons) or 1})
                out[name] = {"type": "sonarr", "serier": len(rows), "afsnit": sum(r["files"] for r in rows),
                             "tb": round(sum(r["gb"] for r in rows) / 1000, 2),
                             "afsnit_min": summ([r["min"] for r in rows]),
                             "gb_pr_time": summ([r["gb"] / (r["files"] * r["min"] / 60) for r in rows]),
                             "gb_pr_afsnit": summ([r["gb"] / r["files"] for r in rows]),
                             "afsnit_pr_saeson": summ([r["files"] / r["seasons"] for r in rows])}
            say(f"  {name}: ok")
        except Exception as e:  # noqa: BLE001
            out[name] = {"fejl": str(e)[:200]}
            say(f"  {name}: FEJL {str(e)[:120]}")
    return out


# ---------------------------------------------------------------- 2. ønskerne i Seerr
_cache = {}


def tmdb(kind, tid):
    k = (kind, tid)
    if k not in _cache:
        try:
            _cache[k] = oensker._sx("GET", f"/{kind}/{tid}", params={"language": "da"}) or {}
        except Exception:  # noqa: BLE001
            _cache[k] = {}
        time.sleep(0.05)
    return _cache[k]


def wishes():
    reqs, skip = [], 0
    while True:
        d = oensker._sx("GET", "/request", params={"take": 100, "skip": skip, "filter": "all", "sort": "added"}) or {}
        res = d.get("results") or []
        old = False
        for r in res:
            t = _date(r.get("createdAt"))
            if t and t < SINCE:
                old = True
                continue
            reqs.append(r)
        if old or len(res) < 100:
            break
        skip += 100
    say(f"  {len(reqs)} ønsker de seneste {DAYS} dage – slår spilletid op …")
    films, seasons, per_user, per_month = [], [], Counter(), defaultdict(lambda: {"film": 0, "saesoner": 0})
    for r in reqs:
        if (r.get("status") or 0) == 3:      # afvist
            continue
        media = r.get("media") or {}
        tid = media.get("tmdbId")
        uid = (r.get("requestedBy") or {}).get("id")
        month = (r.get("createdAt") or "")[:7]
        if r.get("type") == "movie":
            d = tmdb("movie", tid)
            rt = d.get("runtime") or None
            films.append({"min": rt or FILM_DEFAULT, "kendt": bool(rt), "aar": (d.get("releaseDate") or "")[:4]})
            per_user[uid] += 1
            per_month[month]["film"] += 1
        else:
            d = tmdb("tv", tid)
            ert = (d.get("episodeRunTime") or [None])[0] or ((d.get("lastEpisodeToAir") or {}).get("runtime"))
            eps = {s.get("seasonNumber"): s.get("episodeCount") or 0 for s in d.get("seasons") or []}
            for s in r.get("seasons") or []:
                n = s.get("seasonNumber")
                e = eps.get(n) or 0
                seasons.append({"afsnit": e, "afsnit_min": ert or EP_DEFAULT, "kendt": bool(ert),
                                "timer": round(e * (ert or EP_DEFAULT) / 60, 2)})
                per_user[uid] += 1
                per_month[month]["saesoner"] += 1
    counts = sorted(per_user.values(), reverse=True)
    top = max(1, round(len(counts) / 5)) if counts else 0
    return {
        "dage": DAYS, "oensker_i_alt": len(reqs),
        "film": {"antal": len(films), "spilletid_min": summ([f["min"] for f in films]),
                 "uden_kendt_spilletid": sum(not f["kendt"] for f in films)},
        "saesoner": {"antal": len(seasons), "afsnit": summ([s["afsnit"] for s in seasons]),
                     "afsnit_min": summ([s["afsnit_min"] for s in seasons]), "timer": summ([s["timer"] for s in seasons]),
                     "uden_kendt_spilletid": sum(not s["kendt"] for s in seasons)},
        "pr_maaned": dict(sorted(per_month.items())),
        "brugere_der_oensker": len(counts),
        "oensker_pr_bruger": summ(counts),
        "top20_andel_af_oensker": round(sum(counts[:top]) / sum(counts), 3) if counts else None,
        "fordeling_pr_bruger": counts,           # kun antal, sorteret – ingen navne eller id'er
        "film_timer_i_alt": round(sum(f["min"] for f in films) / 60, 1),
        "saeson_timer_i_alt": round(sum(s["timer"] for s in seasons), 1),
    }


# ---------------------------------------------------------------- 3. oversættelser
def translations():
    if not (main.OVERSAETTER_URL and main.OVERSAETTER_TOKEN):
        return {"fejl": "Oversætteren er ikke sat op i Fangarr"}
    out = {}
    try:
        sp = main.ov_get("/api/spend", {"days": 400})
        months = defaultdict(lambda: {"usd": 0.0, "film": 0, "afsnit": 0})
        for d in sp.get("days") or []:
            m = months[d["day"][:7]]
            m["usd"] = round(m["usd"] + (d.get("usd") or 0), 4)
            m["film" if d.get("type") == "movie" else "afsnit"] += d.get("titles") or 0
        out["pr_maaned"] = dict(sorted(months.items()))
        out["budget_usd"] = sp.get("budget_usd")
    except Exception as e:  # noqa: BLE001
        out["spend_fejl"] = str(e)[:200]
    try:
        items = main.ov_get("/api/items", {"status": "faerdig", "limit": 1000}).get("items") or []
        film = [i["cost_usd"] for i in items if i.get("media_type") == "movie" and (i.get("cost_usd") or 0) > 0]
        eps = [i["cost_usd"] for i in items if i.get("media_type") != "movie" and (i.get("cost_usd") or 0) > 0]
        out["usd_pr_film"] = summ(film)
        out["usd_pr_afsnit"] = summ(eps)
        out["faerdige_set"] = len(items)
    except Exception as e:  # noqa: BLE001
        out["items_fejl"] = str(e)[:200]
    return out


# ---------------------------------------------------------------- 4. guidens ønsker i Fangarr
def guide():
    con = sqlite3.connect(main.DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(f_wish)")}
        rows = [dict(r) for r in con.execute("SELECT * FROM f_wish WHERE created >= ?", (SINCE.isoformat()[:19],))]
        buys = [dict(r) for r in con.execute("SELECT film, tv, amount, gift FROM s_buy WHERE created >= ?", (SINCE.isoformat()[:19],))]
    finally:
        con.close()
    tx = dansk = 0
    for r in rows:
        info = {}
        if "info" in cols and r.get("info"):
            try:
                info = json.loads(r["info"])
            except ValueError:
                pass
        tx += bool(info.get("tx_start"))
        dansk += bool(r.get("dansk"))
    return {"oensker_fra_guiden": len(rows), "film": sum(r["kind"] == "movie" for r in rows),
            "serier": sum(r["kind"] != "movie" for r in rows),
            "blev_oversat": tx, "havde_dansk_tale_eller_tekst": dansk,
            "koeb": {"antal": sum(1 for b in buys if not b.get("gift")), "kr": round(sum(b["amount"] or 0 for b in buys), 2),
                     "film": sum(b["film"] or 0 for b in buys if not b.get("gift")),
                     "saesoner": sum(b["tv"] or 0 for b in buys if not b.get("gift")),
                     "gaver": sum(1 for b in buys if b.get("gift"))}}


def human(r):
    L = []
    L.append(f"POINTANALYSE – {NOW:%d.%m.%Y %H:%M} UTC – seneste {DAYS} dage")
    L.append("")
    L.append("1) BIBLIOTEKET (plads pr. times spilletid)")
    for n, v in r["bibliotek"].items():
        if "fejl" in v:
            L.append(f"  {n}: fejl – {v['fejl']}")
        elif v["type"] == "radarr":
            g = ", ".join(f"{k} {x.get('median')} GB/t (n={x['n']})" for k, x in v["gb_pr_time"].items())
            L.append(f"  {n}: {v['film']} film, {v['tb']} TB, median {v['spilletid_min'].get('median')} min – {g}")
        else:
            L.append(f"  {n}: {v['serier']} serier, {v['afsnit']} afsnit, {v['tb']} TB, afsnit median "
                     f"{v['afsnit_min'].get('median')} min, {v['gb_pr_time'].get('median')} GB/t, "
                     f"{v['afsnit_pr_saeson'].get('median')} afsnit/sæson")
    w = r["oensker"]
    L.append("")
    L.append("2) ØNSKER I SEERR")
    if "fejl" in w:
        L.append(f"  fejl – {w['fejl']}")
    else:
        f, s = w["film"], w["saesoner"]
        L.append(f"  I alt {w['oensker_i_alt']} – film {f['antal']}, sæsoner {s['antal']}")
        L.append(f"  Film: spilletid median {f['spilletid_min'].get('median')} min (p25 {f['spilletid_min'].get('p25')}, "
                 f"p90 {f['spilletid_min'].get('p90')}), ukendt {f['uden_kendt_spilletid']}")
        L.append(f"  Sæsoner: afsnit median {s['afsnit'].get('median')} (p90 {s['afsnit'].get('p90')}), afsnit "
                 f"{s['afsnit_min'].get('median')} min, timer median {s['timer'].get('median')} (p90 {s['timer'].get('p90')})")
        L.append(f"  Timer i alt: film {w['film_timer_i_alt']}, sæsoner {w['saeson_timer_i_alt']}")
        L.append(f"  Brugere der ønsker: {w['brugere_der_oensker']}, ønsker pr. bruger median "
                 f"{w['oensker_pr_bruger'].get('median')} (max {w['oensker_pr_bruger'].get('max')}), "
                 f"top 20 % står for {round((w['top20_andel_af_oensker'] or 0) * 100)} %")
        L.append("  Pr. måned: " + ", ".join(f"{m} {x['film']}f/{x['saesoner']}s" for m, x in w["pr_maaned"].items()))
    t = r["oversaettelser"]
    L.append("")
    L.append("3) OVERSÆTTELSER")
    for k in ("spend_fejl", "items_fejl", "fejl"):
        if k in t:
            L.append(f"  {k}: {t[k]}")
    if "pr_maaned" in t:
        L.append("  Pr. måned (USD): " + ", ".join(f"{m} ${x['usd']:.2f} ({x['film']}f/{x['afsnit']}a)" for m, x in t["pr_maaned"].items()))
        L.append(f"  Budget: ${t.get('budget_usd')}")
    if "usd_pr_film" in t:
        L.append(f"  Pr. film: median ${t['usd_pr_film'].get('median')} (n={t['usd_pr_film']['n']}), "
                 f"pr. afsnit: median ${t['usd_pr_afsnit'].get('median')} (n={t['usd_pr_afsnit']['n']})")
    g = r["guide"]
    L.append("")
    L.append("4) GUIDENS ØNSKER (Fangarr)")
    if "fejl" in g:
        L.append(f"  fejl – {g['fejl']}")
    else:
        L.append(f"  {g['oensker_fra_guiden']} ønsker (film {g['film']}, serier {g['serier']}), oversat {g['blev_oversat']}, "
                 f"dansk fandtes {g['havde_dansk_tale_eller_tekst']}")
        k = g["koeb"]
        L.append(f"  Køb: {k['antal']} ({k['kr']} kr., {k['film']} film, {k['saesoner']} sæsoner), gaver {k['gaver']}")
    L.append("")
    L.append(f"Alle tal gemt i {OUT}")
    return "\n".join(L)


def run():
    r = {"tidspunkt": NOW.isoformat(timespec="seconds"), "dage": DAYS}
    for key, fn, label in (("bibliotek", library, "Biblioteket"), ("oensker", wishes, "Ønsker i Seerr"),
                           ("oversaettelser", translations, "Oversættelser"), ("guide", guide, "Guidens ønsker")):
        say(f"{label} …")
        try:
            r[key] = fn()
        except Exception as e:  # noqa: BLE001
            r[key] = {"fejl": str(e)[:200]}
            say(f"  FEJL {str(e)[:160]}")
    with open(OUT, "w") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
    say("")
    say(human(r))
    return r


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        DAYS = int(sys.argv[1])
        SINCE = NOW - datetime.timedelta(days=DAYS)
    run()
