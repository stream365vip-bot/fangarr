"""2.8.0: Find og ønsk – søg, titelkort, Prowlarr-tjek med hukommelse, ønske i kundens navn. Alt er opdigtet."""

import pytest
import json

import efterligning
from app import beskeder, find, kob, kunder, main, oensker

TOKEN = "t" * 40
H = {"X-Nyt-Token": TOKEN}
PID = 7301
SID = 77
NAME = "Ida F. Opdigtet"
OLD = {"title": "Gamle Gård", "originalTitle": "Gamle Gård", "originalLanguage": "da", "releaseDate": "1998-03-01", "runtime": 112,
       "overview": "Tre søskende arver en gård.", "genres": [{"name": "Komedie"}], "voteAverage": 7.4, "voteCount": 900,
       "externalIds": {"imdbId": "tt0000001"}, "credits": {"cast": [{"name": "Skuespiller A", "character": "Bonde"}]},
       "relatedVideos": [{"site": "YouTube", "type": "Trailer", "key": "abc"}], "mediaInfo": {}}
NEW = {"title": "Fjeldet", "originalLanguage": "en", "releaseDate": "2099-10-15", "voteCount": 50, "mediaInfo": {}}
SERIE = {"name": "Kystbyen", "originalName": "Kystbyen", "originalLanguage": "sv", "firstAirDate": "2015-01-01", "voteCount": 300,
         "externalIds": {"tvdbId": 555}, "seasons": [{"seasonNumber": 1, "episodeCount": 8, "airDate": "2015-01-01"},
                                                     {"seasonNumber": 2, "episodeCount": 8, "airDate": "2016-01-01"},
                                                     {"seasonNumber": 3, "episodeCount": 8, "airDate": "2099-01-01"}],
         "mediaInfo": {"status": 4, "seasons": [{"seasonNumber": 1, "status": 5}]}}
REL = {"title": "Gamle.Gaard.1998.DANiSH.1080p.WEB-DL", "size": 4 * 10**9, "seeders": 25, "indexer": "NordicBytes"}


@pytest.fixture(autouse=True)
def setup(client, monkeypatch):
    monkeypatch.setattr(kob, "TOKEN", TOKEN)
    kob._rate.clear()
    find._live.clear()
    from app import find_spor
    find_spor.PROG.clear()
    url = main.os.environ["UPTIME_URL"].replace("/uptime", "/seerr")
    for m in (beskeder, oensker):
        monkeypatch.setattr(m, "SEERR_URL", url)
        monkeypatch.setattr(m, "SEERR_APIKEY", "test")
    monkeypatch.setattr(find, "PROWLARR_URL", main.os.environ["UPTIME_URL"].replace("/uptime", "/prowlarr"))
    monkeypatch.setattr(find, "PROWLARR_APIKEY", "test")
    monkeypatch.setattr(find, "_plast", [0.0])
    monkeypatch.setattr(find, "_IDX", {"at": 0.0, "groups": None})
    efterligning.PROWLARR["indexers"] = []
    monkeypatch.setattr(find.time, "sleep", lambda s: None)
    monkeypatch.setattr(oensker, "kick", lambda *a, **k: None)   # ingen rigtig synkronisering med Seerr i testen
    run = kunder.run
    for o in kunder.rows("SELECT id FROM k_customers WHERE name=?", (NAME,)):
        for t in ("k_services", "k_events", "s_pkg", "s_buy"):
            run(f"DELETE FROM {t} WHERE {'customer_id' if t != 's_pkg' else 'plex_user_id'}=?", (o["id"] if t != "s_pkg" else PID,))
    run("DELETE FROM k_customers WHERE name=?", (NAME,))
    run("DELETE FROM s_pkg WHERE plex_user_id=?", (PID,))
    run("DELETE FROM s_buy WHERE plex_user_id=?", (PID,))
    run("DELETE FROM f_avail")
    cid = run("INSERT INTO k_customers (name, status, kind, method, freq, cycle, due_day, created) VALUES (?,'aktiv','kunde','MobilePay','kvartal',2,1,'2026-11-12')", (NAME,))
    run("INSERT INTO k_services (customer_id, service, price, plex_user_id, username, active) VALUES (?,?,?,?,?,1)", (cid, "plex", 120, PID, "s365ifo"))
    run("INSERT INTO s_pkg (plex_user_id, customer_id, package, started) VALUES (?,?,?,?)", (PID, cid, "lille", "2026-11-20"))
    main.kv_set("oensker_state", {"at": "x", "can": [{"seerr_id": SID, "plex_user_id": PID}], "usage": {}})
    efterligning.SEERR["requests"] = []
    efterligning.SEERR["posted"] = []
    efterligning.SEERR["media"] = {("movie", 701): OLD, ("movie", 702): NEW, ("tv", 801): SERIE}
    efterligning.PROWLARR["results"] = {"{ImdbId:tt0000001}": [REL],
                                        "{TvdbId:555}": [{"title": "Kystbyen.S02.SWEDiSH.1080p.WEB", "size": 8 * 10**9, "seeders": 12}]}
    efterligning.PROWLARR["queries"] = []
    yield cid
    efterligning.SEERR["media"] = {}
    efterligning.SEERR["requests"] = []


def post(client, path, body):
    return client.post(f"/api/konto/find/{path}", json={"uid": PID, **body}, headers=H)


def test_needs_token(client):
    assert client.post("/api/konto/find/search", json={"uid": PID, "q": "gård"}).status_code == 404


def test_search(client):
    r = post(client, "search", {"q": "gamle"}).json()
    assert r["results"][0]["title"] == "Gamle Gård" and r["results"][0]["year"] == "1998"


def test_new_film_comes_automatically(client):
    d = post(client, "title", {"type": "movie", "id": 702}).json()
    assert d["state"] == "auto" and d["avail"] is None
    assert post(client, "wish", {"type": "movie", "id": 702}).status_code == 409
    assert not efterligning.PROWLARR["queries"], "ingen søgning i Prowlarr for titler, der kommer af sig selv"


def test_check_is_remembered_and_wish(client, setup):
    d = post(client, "title", {"type": "movie", "id": 701}).json()
    assert d["state"] == "kan" and d["avail"]["found"] is None and d["trailer"].endswith("abc")
    assert "requests" not in str(d.get("mediaInfo", "")), "intet om andres ønsker"
    c = post(client, "check", {"type": "movie", "id": 701}).json()
    assert c["found"] is True and c["wish"]["dansk"] is True and c["wish"]["eta"] > 0
    assert c["wish"]["left"]["film"] == 3
    n = len(efterligning.PROWLARR["queries"])
    post(client, "check", {"type": "movie", "id": 701})
    assert len(efterligning.PROWLARR["queries"]) == n, "fundne titler søges ikke igen"
    w = post(client, "wish", {"type": "movie", "id": 701})
    assert w.status_code == 200, w.text
    assert efterligning.SEERR["posted"][-1] == {"mediaType": "movie", "mediaId": 701, "userId": SID}
    assert w.json()["eta"] > 0
    # 2.22.4: hvornår det brugte ønske kommer tilbage (30 dage efter ønsket)
    left = post(client, "mine", {}).json()["left"]
    assert left["film"] == 2 and left["quota"]["film"] >= 1 and left["renew"]["film"] == "2026-12-29"
    ev = [e["text"] for e in kunder.rows("SELECT text FROM k_events WHERE customer_id=?", (setup,))]
    assert any("Ønskede Gamle Gård (1998) i guiden" in t for t in ev)
    assert post(client, "title", {"type": "movie", "id": 701}).json()["state"] == "mine"


def test_not_found_backoff(client):
    efterligning.PROWLARR["results"] = {}
    c = post(client, "check", {"type": "movie", "id": 701}).json()
    assert c["found"] is False
    row = kunder.one("SELECT * FROM f_avail WHERE key='movie:701'")
    assert row["tries"] == 1 and row["next_check"] > row["checked"]
    assert post(client, "wish", {"type": "movie", "id": 701}).status_code == 409, "kan ikke ønskes, når vi ikke kan skaffe den"


def test_no_quota_needs_buy(client, setup):
    kunder.run("DELETE FROM s_pkg WHERE plex_user_id=?", (PID,))
    post(client, "check", {"type": "movie", "id": 701})
    r = post(client, "wish", {"type": "movie", "id": 701})
    assert r.status_code == 402 and r.json()["detail"]["need"] == 1
    assert not efterligning.SEERR["posted"]


def test_series_seasons(client):
    d = post(client, "title", {"type": "tv", "id": 801}).json()
    st = {s["n"]: s["state"] for s in d["seasons"]}
    assert st == {1: "plex", 2: "kan", 3: "ikke_udkommet"}
    c = post(client, "check", {"type": "tv", "id": 801}).json()
    assert c["found"] and next(s for s in c["seasons"] if s["n"] == 2)["found"] is True
    assert post(client, "wish", {"type": "tv", "id": 801, "seasons": [3]}).status_code == 400
    w = post(client, "wish", {"type": "tv", "id": 801, "seasons": [2]})
    assert w.status_code == 402, "pakken Lille har ingen sæsoner"


def test_mine_progress(client):
    post(client, "check", {"type": "movie", "id": 701})
    w = post(client, "wish", {"type": "movie", "id": 701})
    assert w.status_code == 200, w.text
    efterligning.SEERR["requests"][-1]["media"]["externalServiceId"] = 333
    efterligning.ARR["queue"] = {"radarr": [{"movieId": 333, "timeleft": "00:20:00", "size": 100, "sizeleft": 40, "title": REL["title"]}]}
    m = post(client, "mine", {}).json()
    efterligning.ARR["queue"] = {}
    w = m["wishes"][0]
    # 2.8.2: resttid + 1 min import + (dansk: ingen oversættelse) + halv Oversætter-runde (45 s) + Plex (70 s)
    assert w["phase"] == "hentes" and w["percent"] == 60 and w["eta"] == 20 * 60 + 60 + 45 + 70
    assert [x["state"] for x in w["steps"]][:4] == ["done", "done", "active", "todo"]


def test_admin(client):
    r = client.put("/api/find/settings", json={"speed_mb_s": 30, "auto_langs": "da,en,sv"}).json()
    assert r["settings"]["speed_mb_s"] == 30 and r["settings"]["auto_langs"] == "da,en,sv" and r["prowlarr"] is True
    client.put("/api/find/settings", json={"speed_mb_s": 20, "auto_langs": "da,en"})




def test_extra_while_waiting(client):
    """2.9.0: Vidste du?, Også med … på Stream365, Mens du venter kan du se …, filmserien – kun titler i Plex."""
    from app import find
    find._EXTRA.clear()
    m = dict(OLD, budget=4 * 10**7, revenue=12 * 10**7, tagline="Tre søskende. Én gård.", collection={"id": 5, "name": "Gård-filmene"},
             credits={"cast": [{"id": 9, "name": "Skuespiller A", "character": "Bonde"}], "crew": [{"job": "Director", "name": "Instruktør X"}]},
             releases={"results": [{"iso_3166_1": "DK", "release_dates": [{"type": 3, "release_date": "1998-03-01T00:00:00.000Z"}]}]})
    efterligning.SEERR["media"][("movie", 701)] = m
    on = {"status": 5}
    efterligning.SEERR["extra"] = {
        "/movie/701/ratingscombined": {"imdb": {"criticsScore": 7.4}, "rt": {"criticsScore": 85}},
        "/person/9/combined_credits": {"cast": [{"id": 11, "mediaType": "movie", "title": "Fjorden", "releaseDate": "2015-01-01", "mediaInfo": on},
                                                {"id": 12, "mediaType": "tv", "name": "Kystvagten", "firstAirDate": "2010-01-01", "mediaInfo": on},
                                                {"id": 13, "mediaType": "movie", "title": "Ikke på Plex", "mediaInfo": {}}]},
        "/movie/701/recommendations": {"results": [{"id": 21, "mediaType": "movie", "title": "Høstfest", "mediaInfo": on},
                                                   {"id": 22, "mediaType": "movie", "title": "Mangler", "mediaInfo": {"status": 1}}]},
        "/collection/5": {"name": "Gård-filmene", "parts": [{"id": 701, "title": "Gamle Gård", "releaseDate": "1998-03-01"},
                                                            {"id": 702, "title": "Gamle Gård 2", "releaseDate": "2001-01-01", "mediaInfo": on},
                                                            {"id": 703, "title": "Gamle Gård 3", "releaseDate": "2004-01-01"}]}}
    try:
        x = post(client, "extra", {"type": "movie", "id": 701}).json()
    finally:
        efterligning.SEERR["extra"] = {}
    assert "Instrueret af Instruktør X." in x["facts"] and "Havde premiere i biografen 1. marts 1998." in x["facts"]
    assert "Kostede ca. 40 mio. dollars at lave og tjente 120 mio. dollars i biografen." in x["facts"]
    assert "7,4 på IMDb · 85 % på Rotten Tomatoes." in x["facts"]
    assert "Med Skuespiller A i de store roller." in x["facts"] and "Er en del af Gård-filmene." in x["facts"]
    assert len(x["facts"]) >= 6
    assert x["also"]["name"] == "Skuespiller A" and [t["title"] for t in x["also"]["titles"]] == ["Fjorden", "Kystvagten"]
    assert [t["title"] for t in x["similar"]] == ["Høstfest"]
    assert [p["state"] for p in x["collection"]["parts"]] == ["denne", "plex", "kan"]
    assert "requests" not in str(x) and "requestedBy" not in str(x), "intet om andre brugere"


def test_series_without_season_dates(client):
    """Serie fra 2015, hvor TMDB mangler sæsonernes datoer, må ikke stå som "ikke udkommet"."""
    efterligning.SEERR["media"][("tv", 802)] = {"name": "Jordegern", "originalLanguage": "en", "firstAirDate": "2015-03-30",
                                               "lastAirDate": "2018-08-01", "status": "Ended", "numberOfSeasons": 2, "externalIds": {"tvdbId": 556},
                                               "seasons": [{"seasonNumber": 1, "episodeCount": 52}, {"seasonNumber": 2, "episodeCount": 52}],
                                               "mediaInfo": {}}
    d = post(client, "title", {"type": "tv", "id": 802}).json()
    assert d["state"] == "kan" and [s["state"] for s in d["seasons"]] == ["kan", "kan"]


def test_person_soeg(client):
    """2.13.0: personsøgning – skuespilleren øverst i søgningen og en side med det, der ligger på Stream365, og det, der kan ønskes."""
    from app import find
    find._PERSON.clear()
    efterligning.SEERR["extra"] = {
        "/search": {"results": [{"mediaType": "person", "id": 9, "name": "Skuespiller A",       # som Seerr: uden knownForDepartment
                                 "knownFor": [{"title": "Gamle Gård"}]},
                                {"mediaType": "person", "id": 10, "name": "Ukendt person"},
                                {"mediaType": "movie", "id": 701, "title": "Gamle Gård", "releaseDate": "1998-03-01"}]},
        "/person/9": {"name": "Skuespiller A", "biography": "Dansk skuespiller.", "knownForDepartment": "Acting", "birthday": "1970-01-02"},
        "/person/9/combined_credits": {"cast": [
            {"mediaType": "movie", "id": 701, "title": "Gamle Gård", "releaseDate": "1998-03-01", "voteCount": 900, "mediaInfo": {"status": 5}},
            {"mediaType": "movie", "id": 710, "title": "Fjorden", "releaseDate": "2005-01-01", "voteCount": 400, "originalLanguage": "sv"},
            {"mediaType": "movie", "id": 711, "title": "Kommer snart", "releaseDate": "2099-01-01", "voteCount": 0},
            {"mediaType": "tv", "id": 712, "name": "Aftenshowet", "firstAirDate": "2010-01-01", "voteCount": 50, "character": "Self"}]}}
    try:
        j = post(client, "search", {"q": "skuespiller"}).json()
        assert j["people"] == [{"id": 9, "name": "Skuespiller A", "photo": "", "job": "Skuespiller", "known": ["Gamle Gård"]}]
        p = post(client, "person", {"id": 9}).json()
    finally:
        efterligning.SEERR["extra"] = {}
    rows = {r["title"].split(" –")[0]: [x["id"] for x in r["items"]] for r in p["rows"]}
    assert rows == {"På Stream365": [701], "Ikke på Stream365 endnu": [710], "Kommer af sig selv eller er på vej": [711]}
    assert p["name"] == "Skuespiller A" and p["born"] == "1970-01-02"


def test_foelg_og_kalender(client):
    """2.14.0: Giv mig besked – følg en titel, status i kalenderen og i Min konto."""
    from app import foelg
    kunder.run("DELETE FROM f_follow")
    foelg._ST.clear()
    assert post(client, "title", {"type": "movie", "id": 702}).json()["following"] is False
    assert post(client, "follow", {"type": "movie", "id": 702, "title": "Fjeldet", "on": True}).json() == {"following": True}
    assert post(client, "follow", {"type": "movie", "id": 701, "title": "Gamle Gård", "on": True}).json() == {"following": True}
    assert post(client, "title", {"type": "movie", "id": 702}).json()["following"] is True
    k = post(client, "kalender", {}).json()["follows"]
    by = {x["id"]: x for x in k}
    assert by[702]["text"].startswith("Kommer af sig selv") and not by[702]["ready"]     # engelsk og ikke udkommet
    assert by[701]["text"] == "Vi tjekker, om den kan skaffes"
    assert kunder.one("SELECT 1 FROM f_sugg WHERE uid=0 AND row='foelg' AND tmdb=701")      # lagt i Prowlarr-køen
    kunder.run("INSERT OR REPLACE INTO f_avail (key, found, data, checked, next_check, tries) VALUES ('movie:701',1,'{}','x','2099-01-01T00:00:00Z',0)")
    foelg._ST.clear()
    k = post(client, "kalender", {}).json()["follows"]
    assert k[0]["id"] == 701 and k[0]["ready"] and k[0]["text"] == "Kan ønskes nu"
    assert post(client, "follow", {"type": "movie", "id": 702, "on": False}).json() == {"following": False}
    assert [x["id"] for x in post(client, "kalender", {}).json()["follows"]] == [701]
    # i Plex i over 14 dage → fjernes af sig selv
    efterligning.SEERR["media"][("movie", 701)] = dict(OLD, mediaInfo={"status": 5})
    foelg._ST.clear()
    assert post(client, "kalender", {}).json()["follows"][0]["plex"]
    kunder.run("UPDATE f_follow SET plex_since='2026-01-01T00:00:00Z' WHERE tmdb=701")
    assert post(client, "kalender", {}).json()["follows"] == []


def test_tl_sidst():
    """30. nov.: dansk først, så SuperBits/NordicBytes før TorrentLeech."""
    from app import find
    sb = {"title": "Film.2020.1080p.WEB-DL.NORDiC", "indexer": "SuperBits", "seeders": 5}
    tl = {"title": "Film.2020.1080p.WEB-DL.NORDiC", "indexer": "TorrentLeech", "seeders": 90}
    tl_eng = {"title": "Film.2020.1080p.WEB-DL", "indexer": "TorrentLeech", "seeders": 90}
    nb_eng = {"title": "Film.2020.720p.WEB-DL", "indexer": "NordicBytes", "seeders": 2}
    assert max([tl, sb], key=find._score) is sb
    assert max([tl_eng, sb], key=find._score) is sb
    assert max([tl_eng, nb_eng], key=find._score) is nb_eng


def test_tl_venter_ikke(client):
    """2.18.0: findes titlen på SuperBits/NordicBytes, svares der uden at søge på TorrentLeech."""
    efterligning.PROWLARR["indexers"] = [{"id": 1, "name": "SuperBits"}, {"id": 2, "name": "NordicBytes"},
                                         {"id": 3, "name": "TorrentLeech"}, {"id": 4, "name": "Slukket", "enable": False}]
    efterligning.PROWLARR["results"] = {"{ImdbId:tt0000001}": [dict(REL, indexerId=2)]}
    assert post(client, "check", {"type": "movie", "id": 701}).json()["found"]
    assert find._best_for("movie", 701)["indexer"] == "NordicBytes"
    assert efterligning.PROWLARR["queries"] == [("{ImdbId:tt0000001}", "movie", (1, 2))], "TL søges ikke"


def test_tl_bagefter(client):
    """2.18.0: kun på TorrentLeech → først begge nordiske søgninger (id og titel), så TL."""
    efterligning.PROWLARR["indexers"] = [{"id": 1, "name": "SuperBits"}, {"id": 3, "name": "TorrentLeech"}]
    tl = {"title": "Gamle.Gaard.1998.1080p.BluRay.x264-GRP", "size": 9 * 10**9, "seeders": 40, "indexer": "TorrentLeech", "indexerId": 3}
    efterligning.PROWLARR["results"] = {"{ImdbId:tt0000001}": [tl]}
    assert post(client, "check", {"type": "movie", "id": 701}).json()["found"]
    assert find._best_for("movie", 701)["indexer"] == "TorrentLeech"
    assert efterligning.PROWLARR["queries"] == [("{ImdbId:tt0000001}", "movie", (1,)), ("Gamle Gård 1998", "movie", (1,)),
                                                ("{ImdbId:tt0000001}", "movie", (3,))]


def test_serie_komplet_i_tjekket(client):
    """2.22.7: tjekket gemmer, om alle manglende udkomne sæsoner kan skaffes (sæson 1 i Plex, 2 fundet, 3 ikke udkommet)."""
    post(client, "check", {"type": "tv", "id": 801})
    d = json.loads(kunder.one("SELECT data FROM f_avail WHERE key='tv:801'")["data"])
    assert d["complete"] is True and d["missing"] == []
    efterligning.PROWLARR["results"] = {"{TvdbId:555}": [{"title": "Kystbyen.S03E01.SWEDiSH.1080p.WEB", "size": 2 * 10**9, "seeders": 12}]}
    kunder.run("DELETE FROM f_avail")
    post(client, "check", {"type": "tv", "id": 801})
    d = json.loads(kunder.one("SELECT data FROM f_avail WHERE key='tv:801'")["data"])
    assert d["complete"] is False and d["missing"] == [2]
