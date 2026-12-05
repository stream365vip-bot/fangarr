"""Start Fangarr lokalt med efterlignede apps og OPDIGTEDE testdata – til at se siderne og tage skærmbilleder.

    python tests/demo.py            (Fangarr på http://127.0.0.1:18080, stop med Ctrl+C)

Bruger en midlertidig database. Ingen rigtige kunder, intet til Telegram, ingen rigtige apps.
"""

import datetime
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import efterligning  # noqa: E402

MOCK, PORT = 18990, int(os.environ.get("DEMO_PORT", "18080"))
DATA = tempfile.mkdtemp(prefix="fangarr-demo-")
for k in list(os.environ):
    if k.endswith(("_URL", "_APIKEY", "_TOKEN")) or k in ("ARR_INSTANCES", "TELEGRAM_CHAT_ID"):
        os.environ.pop(k)
os.environ.update(efterligning.env(MOCK))
os.environ.update({"DATA_DIR": DATA, "DISK_PATH": DATA, "TZ": "Europe/Copenhagen"})

import httpx  # noqa: E402
import uvicorn  # noqa: E402

threading.Thread(target=lambda: uvicorn.run(efterligning.app, host="127.0.0.1", port=MOCK, log_level="warning"), daemon=True).start()

from app import main  # noqa: E402

main.background_loop = lambda: None
main._latest_version = lambda: ""
main.tg.start = lambda: None   # efterlignet Telegram – læs ikke tryk i baggrunden
main.beskeder.SEERR_URL = f"http://127.0.0.1:{MOCK}/seerr"   # efterlignet Seerr til Ønsker klar og Søgninger
main.beskeder.SEERR_APIKEY = "test"
main.nykunde.PLEX_URL, main.nykunde.PLEX_TOKEN = f"http://127.0.0.1:{MOCK}/pms", "test"   # 2.5: efterlignet Plex og plex.tv
main.nykunde.PLEX_TV = f"http://127.0.0.1:{MOCK}/plextv"
STAT = os.path.join(DATA, "guide-stat")
os.makedirs(STAT, exist_ok=True)
main.guide.STAT_DIR = STAT

NAVNE = ["Anna Testesen", "Bo Prøvesen", "Carla Eksempel", "Dan Demo", "Eva Fiktiv", "Finn Opdigt", "Gitte Prøve", "Hans Testmand"]


def seed():
    b = f"http://127.0.0.1:{PORT}"
    c = httpx.Client(base_url=b, timeout=30)
    for _ in range(100):
        try:
            c.get("/health"); break
        except httpx.HTTPError:
            time.sleep(0.1)
    rules = [
        {"name": "Danske serier", "media": "series", "instance": "sonarr2", "release_contains": ["NORDiC", "DANiSH"], "languages": ["Danish"],
         "root_folder": "/data/TV/TV", "quality_profile_id": 1, "monitor": "latestSeason", "wait": True, "allow_missing_genre": True, "active": True, "search": True},
        {"name": "Nordiske krimiserier", "media": "series", "instance": "sonarr2", "release_contains": ["NORDiC"], "languages": ["Swedish", "Norwegian"],
         "genres_any": ["Crime", "Thriller"], "min_rating": 6.5, "root_folder": "/data/TV/Serier", "quality_profile_id": 1, "monitor": "firstSeason", "active": True, "search": True},
        {"name": "Nye film", "media": "movie", "instance": "radarr", "release_contains": ["NORDiC"], "genres_none": ["Horror"], "year_min": 2024,
         "root_folder": "/data/Film/Film", "quality_profile_id": 1, "active": True, "search": True},
        {"name": "4K-udgaver", "media": "movie", "instance": "radarr4k", "release_contains": ["NORDiC"], "resolution": "2160p", "extra": True, "released_months": 12,
         "root_folder": "/data/Film/Film", "quality_profile_id": 4, "active": True, "search": True},
    ]
    for r in rules:
        c.post("/api/rules", json={**r, "tag": "auto-fangarr"})
    s = c.get("/api/state").json()["settings"]
    c.put("/api/settings", json={**s, "dry_run": False})

    now = datetime.datetime.now()
    t = lambda h: (now - datetime.timedelta(hours=h)).isoformat(timespec="seconds")
    con = sqlite3.connect(os.path.join(DATA, "fangarr.db"))
    log = [("series", "Testby.S01E01.NORDiC.1080p.WEB-GRP", "Testby", 2026, "tilføjet", "Danske serier", "tilføjet til sonarr2 › /data/TV/TV"),
           ("movie", "Den.Opdigtede.Film.2026.NORDiC.1080p.WEB-GRP", "Den Opdigtede Film", 2026, "tilføjet", "Nye film", "tilføjet til radarr › /data/Film/Film"),
           ("series", "Fjordmord.S01E01.NORDiC.1080p.WEB-GRP", "Fjordmord", 2026, "tilføjet", "Nordiske krimiserier", "tilføjet til sonarr2 › /data/TV/Serier"),
           ("series", "Bageduel.S02E01.DANiSH.720p.WEB-GRP", "Bageduel", 2025, "findes allerede", "", "findes allerede i sonarr2"),
           ("series", "Skovens.Folk.S01E01.NORDiC.1080p.WEB-GRP", "Skovens Folk", None, "venteliste", "Danske serier", "TheTVDB har ikke titlen endnu"),
           ("movie", "Gyserhuset.2026.NORDiC.1080p.WEB-GRP", "Gyserhuset", 2026, "afvist", "", "ingen regel passer: genre Gys er udelukket"),
           ("series", "Ukendt.Show.S01E01.NORDiC.1080p.WEB-GRP", "Ukendt Show", None, "fejl", "", "sonarr2 svarede ikke")]
    for i, (m, rel, title, y, d, rule, det) in enumerate(log):
        con.execute("INSERT INTO log (ts, media, release, title, year, decision, rule, detail, dry_run, info) VALUES (?,?,?,?,?,?,?,?,0,'')",
                    (t(i * 3 + 1), m, rel, title, y, d, rule, det))
    for i, (inst, m, title, rule) in enumerate([("sonarr2", "series", "Testby", "Danske serier"), ("radarr", "movie", "Den Opdigtede Film", "Nye film"),
                                                ("sonarr2", "series", "Fjordmord", "Nordiske krimiserier"), ("radarr4k", "movie", "Den Opdigtede Film", "4K-udgaver")]):
        con.execute("INSERT INTO added (ts, instance, media, arr_id, title, ext_id, rule) VALUES (?,?,?,?,?,?,?)", (t(i * 3 + 1), inst, m, 100 + i, title, "", rule))
    sugg = json.dumps([{"id": 4242, "title": "The Forest People", "year": 2026, "language": "Danish", "network": "DR1", "genres": ["Documentary"]}])
    con.execute("INSERT INTO waitlist (created, media, title, release, payload, attempts, next_try, status, reason, rule, suggestions) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (t(20), "series", "Skovens Folk", "Skovens.Folk.S01E01.NORDiC.1080p.WEB-GRP", "{}", 3, t(-2), "venter", "TheTVDB har ikke titlen endnu", "Danske serier", sugg))
    con.execute("INSERT INTO waitlist (created, media, title, release, payload, attempts, next_try, status, reason, rule, suggestions) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (t(30), "series", "Morgenmaden", "Morgenmaden.S01E03.DANiSH.720p.WEB-GRP", "{}", 5, t(-1), "venter", "mangler årstal hos TheTVDB", "Danske serier", "[]"))
    con.execute("INSERT INTO aliases (created, media, key, release_title, ext_id, title) VALUES (?,?,?,?,?,?)", (t(200), "series", "simonsiger", "Simon Siger", 1, "Simon Says (2026)"))
    con.execute("INSERT INTO ignored (created, media, key, title) VALUES (?,?,?,?)", (t(100), "series", "kokkeskolen", "Kokkeskolen"))
    con.commit()
    con.close()

    methods = ["MobilePay", "Revolut", "MobilePay", "Revolut", "MobilePay", "Andet", "MobilePay", "Revolut"]
    for i, n in enumerate(NAVNE):
        cu = c.post("/api/kunder/customers", json={"name": n, "method": methods[i], "freq": "maaned" if i % 3 else "kvartal"}).json()
        upd = {**cu, "cycle": "2" if i % 3 == 0 else "", "due_day": str(1 + i * 3), "status": "aktiv", "kind": "egen" if i == 7 else "kunde"}
        c.put(f"/api/kunder/customers/{cu['id']}", json=upd)
        c.post("/api/kunder/services", json={"customer_id": cu["id"], "service": "plex", "price": 75, "username": f"testbruger{i + 1}"})
        if i in (1, 4):
            c.post("/api/kunder/iptv", json={"customer_id": cu["id"], "label": f"Linje {i}", "expires": (now + datetime.timedelta(days=10 + i)).date().isoformat(), "cost": 45, "renew": 1})
    c.post("/api/kunder/customers", json={"name": "Ida Mangler", "method": "", "freq": ""})
    c.post("/api/kunder/logins", json={"service": "Spotify", "username": "familie@eksempel.dk", "password": "opdigtet"})
    c.post("/api/kunder/charges/generate", json={"period": now.strftime("%Y-%m")})
    ch = c.get("/api/kunder/charges").json()["charges"]
    for x in ch[:3]:
        c.post(f"/api/kunder/charges/{x['id']}", json={"action": "paid"})
    for x in ch[3:5]:
        c.post(f"/api/kunder/charges/{x['id']}", json={"action": "request"})
    st = c.get("/api/kunder/state").json()["settings"]
    c.put("/api/kunder/settings", json=st)
    soon = (now + datetime.timedelta(days=9)).date().isoformat()
    for u in [{"name": "Hetzner feeder", "amount": 1850, "per": "maaned", "notice": 0},
              {"name": "Hetzner Mediabox", "amount": 963, "per": "maaned", "notice": 0},
              {"name": "Domæne stream365.vip", "amount": 180, "per": "aar", "renews": soon, "notice": 14},
              {"name": "IPTV-leverandør (engros)", "amount": 2400, "per": "aar", "renews": "2027-03-01", "notice": 21}]:
        c.post("/api/udgifter", json=u)
    c.post("/api/huskeliste", json={"title": "Opdigtet: kør sb install plex-db på et stille tidspunkt", "due": now.date().isoformat(),
                                    "server": "Mediabox", "command": "pgrep -af backup.yml"})
    main.huskeliste.renewals_to_huske()   # "Forny domæne" på huskelisten, som baggrundsjobbet ville gøre
    c.put("/api/kunder/news", json={"text": "📣 Nyt: nu kan du selv ønske film og serier i Seerr."})
    c.put("/api/apps/config", json={"links": "", "extra": "Daglig | Uptime | https://uptime.eksempel.dk"})
    # 2.2: Plex-konti, ønsker klar, send-kø, prisændring, noter og guidens søgninger (alt opdigtet)
    for i, cu in enumerate(c.get("/api/kunder/customers").json()[:4]):
        main.kunder.run("UPDATE k_services SET plex_user_id=? WHERE customer_id=? AND service='plex'", (880000 + i, cu["id"]))
        main.kunder.run("UPDATE k_customers SET tg=? WHERE id=?", (f"demo{i + 1}" if i % 2 == 0 else "", cu["id"]))
    utc = datetime.datetime.utcnow().isoformat() + "Z"
    efterligning.SEERR["requests"] = [
        {"id": 1, "type": "movie", "media": {"tmdbId": 501, "status": 5}, "requestedBy": {"id": 1, "plexId": 880000}, "updatedAt": utc, "createdAt": utc},
        {"id": 2, "type": "tv", "seasons": [{"seasonNumber": 1}], "media": {"tmdbId": 601, "status": 5}, "requestedBy": {"id": 2, "plexId": 880001},
         "updatedAt": utc, "createdAt": utc},
        {"id": 3, "type": "movie", "media": {"tmdbId": 502, "status": 3}, "requestedBy": {"id": 3, "plexId": 880002}, "updatedAt": utc, "createdAt": utc},
        {"id": 4, "type": "movie", "media": {"tmdbId": 502, "status": 3}, "requestedBy": {"id": 4, "plexId": 880003}, "updatedAt": utc, "createdAt": utc}]
    main.kv_set("klar_init", True)
    main.beskeder.check_ready()
    tid = next(t["id"] for t in c.get("/api/beskeder/skabeloner").json()["templates"] if t["kind"] == "velkomst")
    q = c.post("/api/beskeder/koe", json={"template_id": tid, "who": "alle", "name": "Opdigtet: velkomst til alle"}).json()
    for it in q["items"][:2]:
        c.post(f"/api/beskeder/item/{it['id']}", json={"action": "sent"})
    nxt = (now.date().replace(day=1) + datetime.timedelta(days=40)).strftime("%Y-%m")
    plan = c.post("/api/beskeder/pris/plan", json={"service": "plex", "price": 85, "from": nxt, "only_price": 75}).json()
    c.post("/api/beskeder/pris", json={"service": "plex", "price": 85, "from": nxt, "only_price": 75, "queue": False,
                                       "confirm_ids": [x["id"] for x in plan["customers"]]})
    first = c.get("/api/kunder/customers").json()[0]["id"]
    c.post(f"/api/beskeder/tidslinje/{first}", json={"text": "Opdigtet note: spurgte om Chromecast"})
    day = now.strftime("%Y-%m-%d")
    lines = [("chromecast", "0"), ("chromecast", "0"), ("undertekster", "4"), ("apple tv", "0"), ("betaling", "2"), ("4k", "0")]
    with open(os.path.join(STAT, day + ".jsonl"), "w", encoding="utf-8") as f:
        for i, (q_, h) in enumerate(lines):
            f.write(json.dumps({"t": f"{day}T0{i}:00:00", "uid": str(100 + i), "user": f"testbruger{i}", "e": "search", "q": q_, "h": h}) + "\n")
    # 2.3: sikkerhedstjek (porte på 127.0.0.1, adresserne efterlignet), trackere fra den efterlignede qBittorrent, tjekliste
    def fake_check(client, url, kind):
        if kind == "widget":
            return "ok", "404 – forkert nøgle afvises"
        if "radarr" in url and kind == "api":
            return "fund", "svarer 401 uden login"
        return ("ok", "404 – findes ikke") if kind == "api" else ("ok", "302 → login")
    main.sikkerhed.check_url = fake_check
    c.put("/api/sikkerhed/indst", json={"hosts": f"feeder 127.0.0.1 22,80,443,{MOCK}", "ports": f"{MOCK - 3}-{MOCK + 3}"})
    main.sikkerhed.run(manual=True)
    c.get("/api/trackere?refresh_now=1")
    main.trackere.notify(*main.trackere.refresh())
    main.tjekliste.run(manual=True)
    # 2.4: overtrædelser fra den efterlignede Tracearr, afspilninger til Fejlsøg og nye konti fra mandagens analyse
    efterligning.TR_USERS[0]["accounts"][0]["external_user_id"] = "880000"
    efterligning.TR_USERS[1]["accounts"][0]["external_user_id"] = "880001"
    z = lambda d, h=0: (datetime.datetime.utcnow() - datetime.timedelta(days=d, hours=h)).strftime("%Y-%m-%dT%H:%M:%S.000Z")  # noqa: E731
    V = efterligning.tr_violation
    efterligning.TRACEARR["violations"] = [V("d1", "tu1", "Tv på flere adresser", z(12), "Fjordmord", acked=z(11)),
                                           V("d2", "tu1", "Tv på flere adresser", z(6), "Den Opdigtede Film", acked=z(5)),
                                           V("d3", "tu2", "Betaling", z(9), "Juleræset", acked=z(8)),
                                           V("d4", "tu2", "Flere end 6 mobile enheder", z(4)),
                                           V("d5", "tu3", "Chromecast på flere adresser", z(3), "Testby", acked=z(2))]
    main.blokeringer.sync()
    st = main.kv_get(main.blokeringer.STATE_KEY, {}); st["alert_from"] = main.iso(main.now() - datetime.timedelta(days=1))
    main.kv_set(main.blokeringer.STATE_KEY, st)
    efterligning.TRACEARR["violations"] += [V("d6", "tu1", "Tv på flere adresser", z(0, 3), "Fjordmord"),
                                            V("d7", "tu2", "Chromecast på flere adresser", z(0, 1), "Testby")]
    main.blokeringer.sync()
    efterligning.TRACEARR["history"] = {"tu1": [
        {"started_at": z(0, 1), "show_title": "Fjordmord", "season_number": 1, "episode_number": 3, "device": "Stuen", "product": "Plex for LG",
         "resolution": "1080p", "is_transcode": True, "video_decision": "transcode", "audio_decision": "copy",
         "transcode_info": {"videoReason": "båndbredden er sat for lavt i appen"}, "bitrate": 4200, "subtitle_info": {"language": "da", "codec": "srt"}, "percent_complete": 64},
        {"started_at": z(1), "media_title": "Den Opdigtede Film", "year": 2026, "device": "Telefon", "product": "Plex for Android",
         "resolution": "1080p", "is_transcode": False, "video_decision": "directplay", "bitrate": 9800, "percent_complete": 100}]}
    efterligning.TRACEARR["streams"] = [{"user": {"id": "tu1"}, "show_title": "Fjordmord", "season_number": 1, "episode_number": 4,
                                         "started_at": z(0), "device": "Stuen", "product": "Plex for LG", "is_transcode": False, "video_decision": "directplay"}]
    main.kv_set(main.SH_AUTO_NEW, [{"user_id": "880002", "name": NAVNE[2], "bucket": "bloker", "evenings": 4, "at": main.iso(main.now())}])
    # 2.5: en prøvekunde, hvis prøveperiode udløber i dag, en kunde med planlagt stop og en stoppet kunde
    def ny(name, **kw):
        f = c.post("/api/forloeb/forslag", json={"name": name}).json()
        return c.post("/api/forloeb/ny", json={"name": name, "method": "MobilePay", "price": 120, "tg": "@opdigtet", **f, **kw}).json(), f
    t, _ = ny("Ivan Prøvesen", trial_days=7)
    main.kunder.run("UPDATE k_customers SET trial_end=? WHERE id=?", (main.now().date().isoformat(), t["customer_id"]))
    s1, f1 = ny("Jonna Fiktiv", referred_by=first)
    efterligning.ptv_account(880100, f1["username"], f1["email"], f1["password"])
    c.post(f"/api/forloeb/{s1['customer_id']}/konto", json={})
    c.post(f"/api/forloeb/{s1['customer_id']}/stop", json={"confirm": True, "reason": "selv", "date": (main.now().date() + datetime.timedelta(days=20)).isoformat(), "farvel": True})
    s2, f2 = ny("Karl Opdigt")
    efterligning.ptv_account(880101, f2["username"], f2["email"], f2["password"])
    c.post(f"/api/forloeb/{s2['customer_id']}/konto", json={})
    c.post(f"/api/forloeb/{s2['customer_id']}/stop", json={"confirm": True, "reason": "betaling", "note": "opdigtet", "farvel": False})
    # 2.7: tre beskeder fra Min konto i guiden (Kunder › Fra guiden)
    import json as _j
    for kind, data in (("ven", {"name": "Per Opdigtsen", "method": "sms", "link": "sms:+4511223344", "show": "11 22 33 44", "note": "Han vil gerne have IPTV"}),
                       ("fejl", {"what": "titel", "device": "tv", "title": "Fjordmord", "text": "Der er ingen danske tekster på afsnit 4"}),
                       ("aendring", {"choice": "freq", "freq": "maaned", "text": "Fra januar", "label": "Skift hvor tit jeg betaler: månedlig"})):
        main.kunder.run("INSERT INTO g_msg (created, kind, customer_id, data, status) VALUES (?,?,?,?, 'ny')",
                        (main.iso(main.now()), kind, first, _j.dumps(data, ensure_ascii=False)))
    # 3.17.0: Buddys titelkatalog med opdigtede titler (Guide › Buddy)
    from app.buddy import titler as bt
    libs = [{"key": "1", "title": "Film", "type": "movie"}, {"key": "2", "title": "Serier", "type": "show"}]
    for d in (main.buddy.D, bt.D):
        d["plex_sections"] = lambda: libs
    film = [("Fjordens hemmelighed", 2019, "da", ["DK"], 104, 820, 7.1, [(53, "Thriller"), (80, "Krimi")], ["based on true story"]),
            ("Sidste tog til Vesterhav", 1984, "da", ["DK"], 92, 310, 6.8, [(35, "Komedie")], []),
            ("Iron Meridian", 2023, "en", ["US"], 148, 9100, 7.9, [(28, "Action"), (878, "Science fiction")], []),
            ("Støv over Nevada", 2011, "en", ["US", "DK"], 121, 2400, 7.3, [(18, "Drama")], []),
            ("La Maison Bleue", 2017, "fr", ["FR"], 98, 410, 7.6, [(18, "Drama"), (10749, "Romantik")], []),
            ("Kaptajn Karamel", 2021, "en", ["GB"], 88, 1900, 6.9, [(16, "Animation"), (10751, "Familie")], [])]
    serier = [("Tågebanken", 2020, "da", ["DK"], 1, 8, "Ended", "Miniseries", 640, 8.1, [(80, "Krimi"), (18, "Drama")]),
              ("Harbour Lights", 2014, "en", ["GB"], 6, 52, "Ended", "Scripted", 2100, 8.3, [(18, "Drama")]),
              ("Nova Station", 2022, "en", ["US"], 2, 18, "Returning Series", "Scripted", 1700, 7.8, [(10765, "Sci-Fi & Fantasy"), (10759, "Action & Adventure")])]
    for i, (t, y, lang, land, run, n, b, g, kw) in enumerate(film):
        f = bt.facts_from("movie", {"title": t, "releaseDate": f"{y}-03-01", "originalLanguage": lang, "runtime": run, "voteCount": n, "voteAverage": b,
                                    "genres": [{"id": a, "name": c} for a, c in g], "productionCountries": [{"iso_3166_1": x} for x in land],
                                    "keywords": [{"id": 1, "name": k} for k in kw], "overview": "En opdigtet film til skærmbillederne.",
                                    "releases": {"results": [{"iso_3166_1": "DK", "release_dates": [{"certification": "11"}]}]}})
        main.kunder.run("INSERT OR REPLACE INTO b_title (kind, tmdb, title, year, plex_key, bibliotek, i_plex, facts, facts_at, tmdb_marks, status, created) VALUES ('movie',?,?,?,?,'Film',1,?,?,?,'fakta',?)",
                        (9000 + i, t, y, str(100 + i), bt.dumps(f), main.iso(main.now()), bt.dumps(bt.marks("movie", f)), main.iso(main.now())))
    for i, (t, y, lang, land, s, a, st, typ, n, b, g) in enumerate(serier):
        f = bt.facts_from("tv", {"name": t, "firstAirDate": f"{y}-09-01", "originalLanguage": lang, "numberOfSeasons": s, "numberOfEpisodes": a, "status": st, "type": typ,
                                 "voteCount": n, "voteAverage": b, "genres": [{"id": x, "name": c} for x, c in g], "originCountry": land, "overview": "En opdigtet serie til skærmbillederne."})
        main.kunder.run("INSERT OR REPLACE INTO b_title (kind, tmdb, title, year, plex_key, bibliotek, i_plex, facts, facts_at, tmdb_marks, status, created) VALUES ('tv',?,?,?,?,'Serier',1,?,?,?,'fakta',?)",
                        (9500 + i, t, y, str(200 + i), bt.dumps(f), main.iso(main.now()), bt.dumps(bt.marks("tv", f)), main.iso(main.now())))
    main.kunder.run("INSERT OR REPLACE INTO b_title (kind, tmdb, title, year, bibliotek, i_plex, status, fejl, fejl_tekst, created) VALUES ('movie', 9099, 'Hjemmevideo 2003', 2003, 'Film', 1, 'sat_til_side', 3, 'TMDB kender ikke titlen', ?)", (main.iso(main.now()),))
    main.kunder.run("INSERT INTO b_job_run (type, start, slut, puls, status, titler, fejl) VALUES ('titler', ?, ?, ?, 'ok', 10, '10 titler i Plex · 9 fik fakta · 2 uden TMDB-nummer · 1 kender TMDB ikke')",
                    (main.iso(main.now() - datetime.timedelta(hours=17)), main.iso(main.now() - datetime.timedelta(hours=17) + datetime.timedelta(minutes=3)), main.iso(main.now())))
    main.kunder.run("INSERT INTO b_job_run (type, start, slut, puls, status, titler, fejl) VALUES ('titler', ?, ?, ?, 'fejl', 10, 'TMDB (gennem Seerr) svarer ikke – ConnectTimeout. Fortsætter ved næste kørsel.')",
                    (main.iso(main.now() - datetime.timedelta(hours=41)), main.iso(main.now() - datetime.timedelta(hours=41) + datetime.timedelta(minutes=1)), main.iso(main.now())))
    print("Testdata lagt ind.", flush=True)

    # 3.18.0: Buddys AI med en efterlignet AI (ingen rigtige kald) – mærkede titler, AI-log og modeltest
    import os as _os
    import re as _re
    from app.buddy import ai as bai, katalog as bk
    _os.environ["ANTHROPIC_API_KEY"] = "demo"

    def _post(payload, key):
        kind = "movie" if "Du mærker film" in payload["system"] else "tv"
        ids = _re.findall(r"^id: (\S+)$", payload["messages"][0]["content"], _re.M)
        son = "sonnet" in payload["model"]
        rows = []
        for n, i in enumerate(ids):
            keys = bk.ai_keys(kind)
            p = {k: [0, 0.3, 0.6, 1, 0, 0, None][(j * 7 + n * 3 + (1 if son and j % 9 == 0 else 0)) % 7] for j, k in enumerate(keys)}
            rows.append({"id": i, "kendskab": 0.3 if n == 1 and not son else 0.85, "beskrivelse": "En stille fortælling om et lille samfund, hvor en gammel sag dukker op igen.",
                         "p": p, "x": {"kult": 0.3, "kendt_dk": 0.6}, "a": {a["key"]: (0.3 if a["key"] == "misbrug" else 0) for a in bk.ADVARSLER}})
        return 200, {"content": [{"type": "text", "text": _j.dumps({"titler": rows})}], "usage": {"input_tokens": 4100, "output_tokens": 2300 if son else 2100}, "stop_reason": "end_turn"}
    bai.D["ai_post"] = _post
    bai.D["ai_pause"] = 0
    main.buddy.koer_test()
    main.buddy.gem_indst({"model": "claude-haiku-5-5"})
    main.kunder.run("UPDATE b_title SET created='2026-01-01' WHERE kind='movie' AND tmdb<9004")
    main.buddy.gem_indst({"loft_nat": 5})
    main.buddy.koer_ai()
    main.buddy.gem_indst({"loft_nat": 500})

    # 3.21.0: nøgleord på de opdigtede titler – nogle sorteret, nogle ikke – så fanen Nøgleord og lag D og E kan ses
    from app.buddy import ordsort as bo
    saet = [("world war ii", "1940s", "prison", "based on true story", "friendship"), ("world war ii", "1940s", "prison", "hilarious", "small town"),
            ("small town", "heist", "based on novel or book", "friendship", "road trip"), ("heist", "road trip", "new york city", "hilarious", "waitress")]
    for i, r in enumerate(main.kunder.rows("SELECT kind, tmdb, facts FROM b_title WHERE facts IS NOT NULL ORDER BY kind, tmdb")):
        f = _j.loads(r["facts"])
        f["noegleord"] = list(saet[i % 4]) + ["enligt ord %d" % i]
        if r["kind"] == "movie":
            f["samling"] = {"id": 77, "navn": "Opdigtet filmserie"} if i in (1, 2) else None
        main.kunder.run("UPDATE b_title SET facts=? WHERE kind=? AND tmdb=?", (_j.dumps(f), r["kind"], r["tmdb"]))
    bo.gem({"world war ii": "periode", "1940s": "periode", "prison": "miljoe", "small town": "miljoe", "heist": "emne", "based on true story": "produktion",
            "based on novel or book": "produktion", "friendship": "rolle"}, "ai", "claude-haiku-5-5", main.iso(main.now()))
    bo.gem({"road trip": "situation"}, "jesper", "", main.iso(main.now()))

    # 3.23.0: en opdigtet konto med Buddy i guiden og lidt måling, så fanerne I guiden og Måling kan ses
    from app.buddy import guide as bg
    main.kunder.run("INSERT OR REPLACE INTO k_plex (user_id, username, friendly_name) VALUES (9001, 'jesper_opdigtet', 'Jesper Opdigtet'), (9002, 'familien_opdigtet', 'Familien Opdigtet')")
    bg.gem({"konti": {"9001": {"on": True, "test": True, "navn": "Jesper Opdigtet"}}})
    T = [(r["kind"], r["tmdb"]) for r in main.kunder.rows("SELECT kind, tmdb FROM b_title WHERE kind='movie' ORDER BY tmdb LIMIT 6")]
    for i in range(4):
        L = bg.ny_liste(9001, "mere", T, anker=T[0], motor=3)
        bg.haendelse(9001, L, "synlig")
        if i < 2:
            bg.haendelse(9001, L, "aaben", *T[i])
        if i == 0:
            bg.haendelse(9001, L, "liste", *T[0])
    main.kunder.run("INSERT OR REPLACE INTO b_fulgt (uid, kind, tmdb, vist_at, startet_at, faerdig) VALUES (9001, ?, ?, '2026-01-01', '2026-01-02', 1)", T[0])


if __name__ == "__main__":
    threading.Thread(target=seed, daemon=True).start()
    uvicorn.run(main.app, host="127.0.0.1", port=PORT, log_level="warning")
