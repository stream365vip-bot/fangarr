"""2.8.2: præcis sporing – Oversætteren, Plex, rush og besked ved manglende tekster. Alt er opdigtet."""

import pytest

import efterligning
from app import find_spor, kunder
from test_28 import PID, REL, post, setup  # noqa: F401  (fixture)


@pytest.fixture
def spor(monkeypatch):
    st = {"reveal": {"waiting": [], "shown": [], "interval_seconds": 90}, "status": {}, "posts": [], "tg": [], "plex": None}
    monkeypatch.setitem(find_spor.D, "ov_enabled", lambda: True)
    monkeypatch.setitem(find_spor.D, "ov_get", lambda path, params=None: st["reveal"] if path == "/api/reveal" else st["status"])
    monkeypatch.setitem(find_spor.D, "ov_post", lambda path, body: (st["posts"].append((path, body)) or (200, {})))
    monkeypatch.setitem(find_spor.D, "telegram", lambda text: st["tg"].append(text))
    monkeypatch.setattr(find_spor, "plex_find", lambda kind, tmdb, title: st["plex"])
    monkeypatch.setattr(find_spor, "plex_link", lambda key: f"https://app.plex.tv/x/{key}")
    monkeypatch.setattr(find_spor, "_seerr_rescan", lambda: None)
    efterligning.ARR["movies"][333] = {"id": 333, "hasFile": True, "movieFile": {}}
    yield st
    efterligning.ARR["movies"].pop(333, None)


def wish(client):
    post(client, "check", {"type": "movie", "id": 701})
    post(client, "wish", {"type": "movie", "id": 701})
    r = efterligning.SEERR["requests"][-1]
    r["media"]["externalServiceId"] = 333
    return r


def mine(client):
    find_spor.PROG.clear()
    return post(client, "mine", {}).json()["wishes"][0]


def step(w, sid):
    return next(x for x in w["steps"] if x["id"] == sid)


def test_follows_oversaetter_and_rushes(client, spor):
    r = wish(client)
    spor["reveal"]["waiting"] = [{"key": "movie:333", "translation": "soeger", "reveal_by": "2026-11-30T15:18:00+00:00"}]
    w = mine(client)
    assert w["phase"] == "tekster" and step(w, "tekster")["state"] == "active" and "Søger danske tekster" in step(w, "tekster")["detail"]
    assert spor["posts"] == [("/api/rush", {"movie_id": 333})], "Oversætteren bedes gå i gang med det samme – én gang"
    mine(client)
    assert len(spor["posts"]) == 1
    spor["reveal"]["waiting"][0]["translation"] = "i_gang"
    w = mine(client)
    assert "Vi laver danske tekster" in step(w, "tekster")["detail"] and w["eta"] > 0
    spor["reveal"] = {"waiting": [], "shown": [{"key": "movie:333", "status": "vist"}], "interval_seconds": 90}
    w = mine(client)
    assert w["phase"] == "plex" and step(w, "plex")["detail"] == "Plex scanner mappen"
    spor["plex"] = {"key": "555", "library": "Film"}
    w = mine(client)
    assert w["phase"] == "klar" and w["plex"] == {"url": "https://app.plex.tv/x/555", "library": "Film"}
    assert w["total"] is not None and step(w, "klar")["detail"].startswith("Fra ønske til Plex: ")
    assert step(w, "klar")["detail"].endswith(" · I biblioteket Film")
    row = kunder.one("SELECT * FROM f_wish WHERE request_id=?", (r["id"],))
    assert row["ready_at"] and row["tr_start_at"] and row["tr_done_at"] and row["plex_lib"] == "Film"


def test_no_text_tells_jesper_and_customer(client, spor):
    wish(client)
    spor["reveal"]["waiting"] = [{"key": "movie:333", "translation": "sprunget_over",
                                  "translation_reason": "ingen engelsk tekstkilde (søgning efter engelsk fandt intet)",
                                  "reveal_by": "2026-11-30T15:18:00+00:00"}]
    w = mine(client)
    assert w["delayed"] is True and w["eta"] is None
    assert "kan ikke lave danske tekster" in step(w, "tekster")["detail"] and "forsinket" in step(w, "tekster")["detail"]
    assert len(spor["tg"]) == 1 and "uden danske tekster: Gamle Gård" in spor["tg"][0] and "Ida F. Opdigtet" in spor["tg"][0]
    mine(client)
    assert len(spor["tg"]) == 1, "kun én besked"
    spor["reveal"] = {"waiting": [], "shown": [{"key": "movie:333"}], "interval_seconds": 90}
    spor["plex"] = {"key": "9", "library": "Film"}
    mine(client)
    assert mine(client)["phase"] == "klar" and "I orden igen" in spor["tg"][-1]


def test_downloading_uses_qbit_speed(client, spor, monkeypatch):
    wish(client)
    efterligning.ARR["queue"] = {"radarr": [{"movieId": 333, "timeleft": "01:00:00", "size": 4 * 10**9, "sizeleft": 2 * 10**9,
                                             "downloadId": "ABC", "title": REL["title"]}]}
    monkeypatch.setattr(find_spor, "_qbit", lambda hashes: {"abc": {"hash": "abc", "dlspeed": 20 * 10**6, "total_size": 4 * 10**9, "amount_left": 2 * 10**9, "progress": 0.5}})
    try:
        w = mine(client)
    finally:
        efterligning.ARR["queue"] = {}
    assert w["phase"] == "hentes" and w["percent"] == 50 and w["rate"] == 0.5   # 0,5 % pr. sek. til den jævne bjælke
    assert step(w, "hentes")["detail"] == "50 %", "ingen størrelse eller hastighed (Jesper)"
    r2 = step(w, "finder")["rich"]
    assert r2["title"] == "Gamle Gård" and r2["year"] == "1998" and r2["tags"] == ["FULL HD", "WEB", "DANSK TALE"]
    assert step(w, "finder")["detail"] == "", "aldrig filnavnet"
    assert w["eta"] == 100 + 60 + 45 + 70, "rigtig hastighed fra qBittorrent i stedet for radarrs skøn"


def test_total_text():
    assert [find_spor.total_text(x) for x in (30, 47 * 60, 3600 + 12 * 60, 7200, 86400 + 3 * 3600)] == \
        ["under 1 min", "47 min", "1 t 12 min", "2 t", "1 døgn 3 t"]


def test_plex_confirm_on_file_and_added_time(client, spor, monkeypatch):
    """Bekræftelse fra Plex på selve filen, og den samlede tid regnes til det øjeblik, Plex fik filen."""
    r = wish(client)
    efterligning.ARR["movies"][333] = {"id": 333, "hasFile": True, "movieFile": {"path": "/data/Film/Gamle Gaard (1998)/gg.mkv"}}
    created = (find_spor._now() - find_spor.datetime.timedelta(minutes=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
    kunder.run("UPDATE f_wish SET created=? WHERE request_id=?", (created, r["id"]))
    added = int(find_spor._parse(created).timestamp()) + 600   # 10 min efter ønsket

    def plex_get(path, **params):
        if path == "/library/sections":
            return {"Directory": [{"key": "14", "title": "Film", "Location": [{"path": "/data/Film"}]}]}
        assert path == "/library/sections/14/all" and params["type"] == 1
        return {"Metadata": [{"ratingKey": "777", "addedAt": added, "Media": [{"Part": [{"file": "/data/Film/Gamle Gaard (1998)/gg.mkv"}]}]}]}
    monkeypatch.setattr(find_spor, "_plex_get", plex_get)
    monkeypatch.setitem(find_spor.D, "plex_url", "http://plex")
    monkeypatch.setitem(find_spor.D, "plex_token", "x")
    find_spor._sec["list"] = None
    spor["reveal"] = {"waiting": [], "shown": [{"key": "movie:333", "shown_at": created}], "interval_seconds": 90}
    w = mine(client)
    find_spor._sec["list"] = None
    assert w["phase"] == "klar" and w["plex"]["library"] == "Film" and w["total"] == 600
    assert step(w, "klar")["detail"] == "Fra ønske til Plex: 10 min · I biblioteket Film"


def test_plex_phase_does_not_loop(client, spor):
    """Når Plex-tiden er gået uden bekræftelse, står nedtællingen på 0 og venter – den lægger ikke tid til."""
    r = wish(client)
    spor["reveal"] = {"waiting": [], "shown": [{"key": "movie:333", "shown_at": "2026-11-29T10:00:00Z"}], "interval_seconds": 90}
    w = mine(client)
    assert w["phase"] == "plex" and w["eta"] == 0 and step(w, "plex")["detail"] == "Venter på bekræftelse fra Plex"


def test_qbit_done_moves_on_and_nudges_radarr(client, spor, monkeypatch):
    """Når qBittorrent er færdig, går ønsket videre til trin 4 med det samme, og radarr bedes importere nu."""
    wish(client)
    efterligning.ARR["calls"] = []
    efterligning.ARR["queue"] = {"radarr": [{"movieId": 333, "timeleft": "00:00:30", "size": 4 * 10**9, "sizeleft": 10**8,
                                             "downloadId": "ABC", "title": REL["title"], "trackedDownloadState": "downloading"}]}
    monkeypatch.setattr(find_spor, "_qbit", lambda hashes: {"abc": {"hash": "abc", "dlspeed": 0, "total_size": 4 * 10**9, "amount_left": 0, "progress": 1}})
    try:
        w = mine(client)
        mine(client)
    finally:
        efterligning.ARR["queue"] = {}
    assert w["phase"] == "server" and step(w, "hentes")["state"] == "done"
    row = kunder.one("SELECT info FROM f_wish ORDER BY created DESC LIMIT 1")
    assert '"nudged"' in row["info"], "radarr bedt om at tjekke færdige hentninger – kun én gang"


def test_plex_rescan_after_dir_cache(client, spor, monkeypatch):
    """Plex bedes scanne igen 62 sek. efter visningen (rclone på Mediabox husker mappelister i 1 min) og så hvert 30. sek."""
    r = wish(client)
    efterligning.ARR["movies"][333] = {"id": 333, "hasFile": True, "movieFile": {"path": "/data/Film/X (1998)/x.mkv"}}
    calls = []
    monkeypatch.setitem(find_spor.D, "plex_refresh", lambda folders: calls.append(folders) or 1)
    shown = (find_spor._now() - find_spor.datetime.timedelta(seconds=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    spor["reveal"] = {"waiting": [], "shown": [{"key": "movie:333", "shown_at": shown}], "interval_seconds": 90}
    mine(client)
    assert calls == [], "ikke før 62 sek."
    kunder.run("UPDATE f_wish SET shown_at=? WHERE request_id=?",
               ((find_spor._now() - find_spor.datetime.timedelta(seconds=70)).strftime("%Y-%m-%dT%H:%M:%SZ"), r["id"]))
    mine(client)
    mine(client)
    assert calls == [["/data/Film/X (1998)"]], "én ny scanning – og ikke igen før 30 sek."


def test_push_udgave(monkeypatch):
    """2.17.0: radarr fandt ikke selv en udgave (TL uden IMDb-nummer) – Fangarr giver den de bedste fra Prowlarr."""
    import json as _j
    from app import find, find_spor
    rels = [{"title": "Film.2016.1080p.BluRay.x264-GRP", "indexer": "TorrentLeech", "downloadUrl": "http://prowlarr:9696/1/download?x", "size": 4},
            {"title": "Film.2016.720p.BluRay.x264-GRP", "indexer": "TorrentLeech", "downloadUrl": "http://prowlarr:9696/1/download?y", "size": 2}]
    monkeypatch.setattr(find, "push_candidates", lambda kind, tmdb: rels)
    monkeypatch.setattr(find, "_arr_inst", lambda kind: {"url": "http://radarr:7878", "apikey": "k", "name": "radarr"})
    monkeypatch.setattr(find, "prowlarr_ok", lambda: True)
    sent = []

    class R:
        def __init__(s, j): s.status_code = 200; s._j = j; s.content = b"x"
        def json(s): return s._j

    def post(url, **k):
        sent.append(k["json"])
        return R([{"rejected": True, "rejections": ["Not wanted in profile"]}] if "1080p" in k["json"]["title"] else [{"rejected": False}])
    monkeypatch.setattr(find_spor.httpx, "post", post)
    from app import kunder
    kunder.run("DELETE FROM f_wish WHERE request_id=999")
    kunder.run("INSERT INTO f_wish (request_id, created, info) VALUES (999, '2026-01-01T00:00:00Z', '{}')")
    row = {"request_id": 999, "created": "2026-01-01T00:00:00Z", "info": "{}", "customer_id": None}
    info = find_spor._push(row, "movie", {"externalServiceId": 55, "tmdbId": 1}, "Film")
    assert [x["title"] for x in sent] == [rels[0]["title"], rels[1]["title"]] and sent[0]["movieId"] == 55
    assert info["pushed"]["title"] == rels[1]["title"]
    sent.clear()
    find_spor._push(row, "movie", {"externalServiceId": 55, "tmdbId": 1}, "Film")
    assert sent == []          # allerede givet videre


def test_disc_udgivelser_brugbare_ikke():
    from app import find
    s = find.settings()
    assert not find._usable({"title": "Sherlock The Abominable Bride 2016 1080p BluRay REMUX AVC TrueHD 7 1 Atmos-SweetY", "seeders": 8, "size": 22 * 10**9}, s)
    assert find._usable({"title": "Sherlock.The.Abominable.Bride.2016.1080p.BluRay.x264-GRP", "seeders": 8, "size": 4 * 10**9}, s)


def test_fortryd_oensket(client, spor):
    """2.19.0: "Fortryd ønsket" vises før hentningen; fortrydes det, stopper sporingen, og efter "hentes ikke" kommer én
    afsluttende besked."""
    r = wish(client)
    r["media"].pop("externalServiceId")
    w = mine(client)
    assert w["can_cancel"] and w["phase"] in ("finder", "soeger")
    info = find_spor._info({"request_id": r["id"]})
    info["stuck_at"] = "2026-11-30T14:22:46Z"
    kunder.run("UPDATE f_wish SET info=? WHERE request_id=?", (find_spor.json.dumps(info), r["id"]))
    assert find_spor.cancelled(r["id"], "Gamle Gård")
    assert not kunder.one("SELECT 1 FROM f_wish WHERE request_id=?", (r["id"],))
    assert spor["tg"][-1].startswith("✅ I orden igen: Gamle Gård – kunden har fortrudt")
    assert not find_spor.cancelled(r["id"], "Gamle Gård") and len([t for t in spor["tg"] if "fortrudt" in t]) == 1


def test_ingen_seedere_naeste_udgave(client, spor, monkeypatch):
    """2.21.0: 0 B hentet og ingen seedere i doed_min → udgaven blokeres i radarr, og Fangarr må give den næste."""
    r = wish(client)
    efterligning.ARR["queue"] = {"radarr": [{"id": 55, "movieId": 333, "size": 7 * 10**9, "sizeleft": 7 * 10**9, "timeleft": "00:00:00",
                                             "downloadId": "DEAD", "title": "Gamle.Gaard.1998.1080p.WEB-DL.DDP5.1-GRP"}]}
    efterligning.ARR["calls"] = []
    t = {"hash": "dead", "dlspeed": 0, "total_size": 7 * 10**9, "amount_left": 7 * 10**9, "progress": 0, "downloaded": 0, "num_seeds": 0}
    monkeypatch.setattr(find_spor, "_qbit", lambda hashes: {"dead": dict(t)})
    try:
        w = mine(client)
        assert w["phase"] == "hentes", "det første minut ventes der bare"
        info = find_spor._info({"request_id": r["id"]})
        info["noseed_since"] = "2026-01-01T00:00:00Z"
        kunder.run("UPDATE f_wish SET info=? WHERE request_id=?", (find_spor.json.dumps(info), r["id"]))
        w = mine(client)
        assert w["phase"] == "finder" and "prøver en anden" in step(w, "finder")["detail"]
        assert efterligning.ARR["calls"][-1] == ("DELETE queue", "radarr", 55, {"removeFromClient": "true", "blocklist": "true", "skipRedownload": "false"})
        info = find_spor._info({"request_id": r["id"]})
        assert info["dead"] == ["Gamle.Gaard.1998.1080p.WEB-DL.DDP5.1-GRP"] and not info.get("pushed") and not info.get("noseed_since")
        # seedere igen → intet fjernes
        efterligning.ARR["queue"] = {"radarr": [{"id": 56, "movieId": 333, "size": 4 * 10**9, "sizeleft": 4 * 10**9, "downloadId": "OK", "title": "x"}]}
        monkeypatch.setattr(find_spor, "_qbit", lambda hashes: {"ok": dict(t, hash="ok", num_seeds=4)})
        n = len(efterligning.ARR["calls"])
        assert mine(client)["phase"] == "hentes" and len(efterligning.ARR["calls"]) == n
    finally:
        efterligning.ARR["queue"] = {}


def test_kan_skaffes_tjekkes_igen(client, spor):
    """2.21.0: et gammelt "kan skaffes" tjekkes igen, før kunden kan ønske – ingen seedere nu → kan ikke ønskes."""
    post(client, "check", {"type": "movie", "id": 701})
    kunder.run("UPDATE f_avail SET checked='2026-01-01T00:00:00Z' WHERE key='movie:701'")
    assert post(client, "title", {"type": "movie", "id": 701}).json()["avail"]["found"] is None, "kortet beder om et nyt tjek"
    efterligning.PROWLARR["results"] = {}
    r = post(client, "wish", {"type": "movie", "id": 701})
    assert r.status_code == 409 and "ingen, der deler den" in r.json()["detail"]
    assert post(client, "check", {"type": "movie", "id": 701}).json()["found"] is False


def test_fortryd_ved_0_bytes(client, spor, monkeypatch):
    """2.22.0: står ønsket i køen med 0 B hentet, kan det fortrydes – hentningen fjernes uden blokering. Er der hentet
    noget, røres intet."""
    r = wish(client)
    efterligning.ARR["queue"] = {"radarr": [{"id": 77, "movieId": 333, "size": 5, "sizeleft": 5, "downloadId": "ZERO", "title": "x"}]}
    efterligning.ARR["calls"] = []
    t = {"hash": "zero", "downloaded": 0, "progress": 0, "num_seeds": 0, "total_size": 5 * 10**9, "amount_left": 5 * 10**9}
    monkeypatch.setattr(find_spor, "_qbit", lambda hashes: {"zero": dict(t)})
    try:
        w0 = mine(client); assert w0["can_cancel"], (w0["phase"], w0.get("percent"), w0.get("noseed"))
        monkeypatch.setattr(find_spor, "_qbit", lambda hashes: {"zero": dict(t, downloaded=1024, progress=0.001)})
        assert not find_spor.drop_unstarted(r) and not efterligning.ARR["calls"]
        monkeypatch.setattr(find_spor, "_qbit", lambda hashes: {"zero": dict(t)})
        assert find_spor.drop_unstarted(r)
        assert efterligning.ARR["calls"][-1] == ("DELETE queue", "radarr", 77, {"removeFromClient": "true", "blocklist": "false", "skipRedownload": "true"})
    finally:
        efterligning.ARR["queue"] = {}
