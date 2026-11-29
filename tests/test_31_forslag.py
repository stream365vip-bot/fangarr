"""2.10.0: "Fordi du så …" – forslag ud fra kundens egen historik, kun kendte titler, kun fundet i Prowlarr. Alt er opdigtet."""
import json

from test_28 import PID, REL, post, setup  # noqa: F401  (setup er autouse)
from app import find, find_spor, forslag, kunder


def _mock(monkeypatch):
    hist = {"data": [{"media_type": "movie", "rating_key": 11, "full_title": "Gamle Gård", "percent_complete": 95},
                     {"media_type": "episode", "grandparent_rating_key": 21, "grandparent_title": "Kystbyen"},
                     {"media_type": "movie", "rating_key": 12, "full_title": "Halvt set", "percent_complete": 10}]}
    monkeypatch.setitem(forslag.D, "tautulli", lambda cmd, **p: hist if p.get("user_id") == PID else {})
    monkeypatch.setitem(forslag.D, "tautulli_enabled", lambda: True)
    guids = {"11": "tmdb://701", "21": "tmdb://801"}
    monkeypatch.setattr(find_spor, "_plex_get", lambda path, **k: {"Metadata": [{"Guid": [{"id": guids.get(path.rsplit("/", 1)[-1], "")}]}]})
    good = dict(voteCount=900, voteAverage=7.2, releaseDate="2010-05-01", originalLanguage="fr", genreIds=[35], posterPath="/p.jpg")
    res = {"/movie/701/recommendations": [dict(good, id=901, title="God A"), dict(good, id=902, title="God B"),
                                          dict(good, id=903, title="I Plex", mediaInfo={"status": 5}),
                                          dict(good, id=904, title="Ukendt", voteCount=40),
                                          dict(good, id=905, title="Kommer selv", originalLanguage="en", releaseDate=find.datetime.date.today().isoformat()),
                                          dict(good, id=701, title="Gamle Gård")],
           "/tv/801/recommendations": [{"id": 950, "name": "Serie A", "voteCount": 300, "voteAverage": 7.0, "firstAirDate": "2012-01-01",
                                        "originalLanguage": "sv", "genreIds": [18], "mediaType": "tv"}]}
    monkeypatch.setattr(find, "_sx", lambda path, **k: {"results": res.get(path, [])})
    kunder.run("DELETE FROM f_rk")
    kunder.run("DELETE FROM f_sugg")
    kunder.run("DELETE FROM f_sugg_run")


def test_build_og_raekker(client, monkeypatch):
    _mock(monkeypatch)
    assert forslag.build(PID) == 3
    got = {(r["kind"], r["tmdb"]) for r in kunder.rows("SELECT * FROM f_sugg WHERE uid=?", (PID,))}
    assert got == {("movie", 901), ("movie", 902), ("tv", 950)}
    assert forslag.rows_for(PID)["rows"] == []              # intet er tjekket i Prowlarr endnu → intet vises
    assert {(x["kind"], x["tmdb"]) for x in forslag._queue(10)} == got
    for k, t in (("movie", 901), ("movie", 902), ("tv", 950)):
        kunder.run("INSERT OR REPLACE INTO f_avail (key, found, data, checked, next_check, tries) VALUES (?,?,?,?,?,0)",
                   (f"{k}:{t}", 1, json.dumps({"best": find._summ(REL)}), "2026-11-29T00:00:00Z", "2099-01-01T00:00:00Z"))
    r = forslag.rows_for(PID)
    assert [x["title"] for x in r["rows"]] == ["Fordi du så Gamle Gård"]   # serien har kun ét forslag → ingen række
    assert [x["id"] for x in r["rows"][0]["items"]] == [901, 902] and r["rows"][0]["items"][0]["eta"] > 0
    assert r["genres"] == [{"id": 35, "name": "Komedie"}]
    g = forslag.rows_for(PID, 35)
    assert g["rows"][0]["title"] == "Komedie til dig" and len(g["rows"][0]["items"]) == 2
    j = post(client, "forslag", {}).json()
    assert j["rows"][0]["title"] == "Fordi du så Gamle Gård"
    assert "Ida" not in json.dumps(j)
    assert forslag._queue(10) == []


def test_budget(client, monkeypatch):
    s = find.settings()
    s["forslag_start"] = find.datetime.date.today().isoformat()
    find.D["kv_set"](find.SETTINGS_KEY, s)
    forslag._state["checks"] = []
    assert forslag._budget() == 20                       # opstart: hele døgnet
    s["forslag_start"] = "2026-01-01"
    find.D["kv_set"](find.SETTINGS_KEY, s)
    monkeypatch.setattr(forslag, "_now_local", lambda: find.datetime.datetime(2026, 12, 20, 14, 0))
    assert forslag._budget() == 0                        # efter opstart: ikke om dagen
    monkeypatch.setattr(forslag, "_now_local", lambda: find.datetime.datetime(2026, 12, 20, 2, 0))
    assert forslag._budget() == 60
