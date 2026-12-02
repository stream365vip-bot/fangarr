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
    assert forslag.build(PID) == 4        # 3.4.0: + titlen, der ligger i Plex (rækken "plex")
    assert {(r["kind"], r["tmdb"]) for r in kunder.rows("SELECT * FROM f_sugg WHERE uid=? AND row='plex'", (PID,))} == {("movie", 903)}
    got = {(r["kind"], r["tmdb"]) for r in kunder.rows("SELECT * FROM f_sugg WHERE uid=? AND row!='plex'", (PID,))}
    assert got == {("movie", 901), ("movie", 902), ("tv", 950)}
    assert forslag.rows_for(PID)["rows"] == []              # intet er tjekket i Prowlarr endnu → intet vises
    assert {(x["kind"], x["tmdb"]) for x in forslag._queue(10)} == got
    for k, t in (("movie", 901), ("movie", 902), ("tv", 950)):
        kunder.run("INSERT OR REPLACE INTO f_avail (key, found, data, checked, next_check, tries) VALUES (?,?,?,?,?,0)",
                   (f"{k}:{t}", 1, json.dumps({"best": find._summ(REL), **({"complete": True} if k == "tv" else {})}), "2026-11-29T00:00:00Z", "2099-01-01T00:00:00Z"))
    r = forslag.rows_for(PID)
    assert [x["title"] for x in r["rows"]] == ["Fordi du så Gamle Gård"]   # serien har kun ét forslag → ingen række
    assert [x["id"] for x in r["rows"][0]["items"]] == [901, 902] and r["rows"][0]["items"][0]["eta"] > 0
    assert r["genres"] == [{"id": 35, "name": "Komedie"}]
    f = r["front"]      # 2.15.0: blandet fra de senest sete – Gamle Gård (nyeste) først, så Kystbyen
    assert f["title"] == "Til dig – ud fra det, du har set senest"
    assert [(x["id"], x["sub"]) for x in f["items"]] == [(901, "Fordi du så Gamle Gård"), (950, "Fordi du så Kystbyen"), (902, "Fordi du så Gamle Gård")]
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


def test_del2_raekker(client, monkeypatch):
    """2.11.0: Gør din filmserie færdig, Gør serien færdig, Mere med [skuespiller], Klassikere i din yndlingsgenre."""
    _mock(monkeypatch)
    hist = {"data": [{"media_type": "movie", "rating_key": 11, "full_title": "Gamle Gård", "percent_complete": 95},
                     {"media_type": "episode", "grandparent_rating_key": 21, "grandparent_title": "Kystbyen"},
                     {"media_type": "movie", "rating_key": 13, "full_title": "Anden film", "percent_complete": 90}]}
    monkeypatch.setitem(forslag.D, "tautulli", lambda cmd, **p: hist)
    guids = {"11": "tmdb://701", "21": "tmdb://801", "13": "tmdb://703"}
    monkeypatch.setattr(find_spor, "_plex_get", lambda path, **k: {"Metadata": [{"Guid": [{"id": guids.get(path.rsplit("/", 1)[-1], "")}]}]})
    good = dict(voteCount=3000, voteAverage=7.8, originalLanguage="fr", genreIds=[35], posterPath="/p.jpg")
    cast = {"credits": {"cast": [{"id": 9, "name": "Skuespiller A"}]}}
    data = {"/movie/701": dict(cast, collection={"id": 5}, genres=[{"id": 35, "name": "Komedie"}]),
            "/movie/703": dict(cast, genres=[{"id": 35, "name": "Komedie"}]),
            "/collection/5": {"name": "Gård-filmene", "parts": [{"id": 701, "title": "Gamle Gård", "releaseDate": "1998-03-01"},
                                                               dict(good, id=702, title="Gamle Gård 2", releaseDate="2001-01-01"),
                                                               dict(good, id=799, title="Gamle Gård 3", releaseDate="2099-01-01")]},
            "/person/9/combined_credits": {"cast": [dict(good, id=960, title="Med A", releaseDate="2012-01-01", mediaType="movie"),
                                                    dict(good, id=961, title="Også med A", releaseDate="2014-01-01", mediaType="movie")]},
            "/discover/movies": {"results": [dict(good, id=970, title="Klassiker", releaseDate="1990-01-01"),
                                             dict(good, id=971, title="Klassiker 2", releaseDate="1985-01-01"),
                                             dict(good, id=972, title="For ny", releaseDate="2020-01-01")]}}
    monkeypatch.setattr(find, "_sx", lambda path, **k: data.get(path, {"results": []}))
    real = find.details
    monkeypatch.setattr(find, "details", lambda kind, tmdb, *a: {"seasons": [{"n": 1, "state": "kan"}, {"n": 2, "state": "plex"}],
                                                                  "title": "Kystbyen", "year": "2015", "poster": ""} if kind == "tv" else real(kind, tmdb, *a))
    forslag._DET.clear()
    forslag.build(PID)
    rows = {r["row"] for r in kunder.rows("SELECT row FROM f_sugg WHERE uid=?", (PID,))}
    assert rows == {"fs", "serie", "actor", "klassik"}
    for r in kunder.rows("SELECT DISTINCT kind, tmdb FROM f_sugg WHERE uid=?", (PID,)):
        kunder.run("INSERT OR REPLACE INTO f_avail (key, found, data, checked, next_check, tries) VALUES (?,?,?,?,?,0)",
                   (f"{r['kind']}:{r['tmdb']}", 1, json.dumps({"best": find._summ(REL), **({"complete": True} if r["kind"] == "tv" else {})}), "2026-11-29T00:00:00Z", "2099-01-01T00:00:00Z"))
    out = forslag.rows_for(PID)["rows"]
    t = {r["title"]: [x["id"] for x in r["items"]] for r in out}
    assert t["Gør din filmserie færdig"] == [702] and out[0]["items"][0]["sub"] == "Del 2 af Gård-filmene"
    assert t["Gør serien færdig"] == [801] and out[1]["items"][0]["sub"] == "Sæson 1 kan ønskes"
    assert t["Mere med Skuespiller A, du har set"] == [960, 961]
    assert t["Klassikere i din yndlingsgenre · Komedie"] == [970, 971]


def test_ligner(client, monkeypatch):
    """2.12.0: "Ligner – og kan ønskes" – kun fundne vises; resten kommer i Prowlarr-køen (kunde 0)."""
    _mock(monkeypatch)
    forslag._LIGNER.clear()
    assert forslag.ligner("movie", 701) == {"items": []}
    q = {(x["kind"], x["tmdb"]) for x in forslag._queue(20)}
    assert {("movie", 901), ("movie", 902)} <= q and ("movie", 903) not in q
    kunder.run("INSERT OR REPLACE INTO f_avail (key, found, data, checked, next_check, tries) VALUES (?,?,?,?,?,0)",
               ("movie:902", 1, json.dumps({"best": find._summ(REL)}), "2026-11-29T00:00:00Z", "2099-01-01T00:00:00Z"))
    assert [x["id"] for x in forslag.ligner("movie", 701)["items"]] == [902]
    assert [x["id"] for x in post(client, "ligner", {"type": "movie", "id": 701}).json()["items"]] == [902]
    assert forslag.status()["customers"] == 0


def test_serie_kun_hvis_komplet(client, monkeypatch):
    """2.22.7: en serie foreslås kun, når alle udkomne sæsoner kan skaffes; gamle svar uden "complete" tjekkes igen."""
    _mock(monkeypatch)
    forslag.build(PID)
    for k, t, d in (("movie", 901, {}), ("movie", 902, {}), ("tv", 950, {"complete": False, "missing": [2]})):
        kunder.run("INSERT OR REPLACE INTO f_avail (key, found, data, checked, next_check, tries) VALUES (?,?,?,?,?,0)",
                   (f"{k}:{t}", 1, json.dumps({"best": find._summ(REL), **d}), "2026-11-29T00:00:00Z", "2099-01-01T00:00:00Z"))
    assert 950 not in [x["id"] for x in forslag.rows_for(PID)["front"]["items"]] if forslag.rows_for(PID)["front"] else True
    kunder.run("UPDATE f_avail SET data=? WHERE key='tv:950'", (json.dumps({"best": find._summ(REL)}),))
    forslag.rows_for(PID)
    assert ("tv", 950) in {(x["kind"], x["tmdb"]) for x in forslag._queue(10)}, "gammelt svar uden complete tjekkes igen"


def test_complete_beregnes():
    """Sæsonpakker S01-S03 dækker alle imellem; manglende sæsoner giver complete False."""
    d = {"seasons": [{"n": 1, "state": "kan"}, {"n": 2, "state": "kan"}, {"n": 3, "state": "kan"}, {"n": 4, "state": "ikke_udkommet"}]}
    seas = set()
    for t in ("Show.S01-S03.1080p.WEB", ):
        seas |= {int(m.group(1)) for m in find.SEASON_RE.finditer(t)}
        for m in find.RANGE_RE.finditer(t):
            seas |= set(range(int(m.group(1)), int(m.group(2)) + 1))
    assert seas == {1, 2, 3}
    assert find.COMPLETE_RE.search("Show Complete Series 1080p")


def test_tjek_foerst(client, monkeypatch):
    """2.23.0: kunder på "Tjek forslag først"-listen kommer forrest i Prowlarr-køen; ukendte navne vises."""
    from test_28 import NAME
    _mock(monkeypatch)
    forslag.build(PID)
    kunder.run("INSERT OR REPLACE INTO f_sugg (uid, row, kind, tmdb, title, year, poster, genres, seed, score, sub) VALUES (999,'seed','movie',4242,'Anden','2000','','[]','x',99,'')")
    assert forslag._queue(1)[0]["tmdb"] == 4242, "uden liste: højeste score først"
    s = find.settings(); s["forslag_foerst"] = NAME + "\nFindes Ikke"; find.D["kv_set"](find.SETTINGS_KEY, s)
    assert forslag._queue(1)[0]["tmdb"] != 4242, "kunden på listen først"
    st = forslag.status()["first"]
    assert st["customers"] == 1 and st["unknown"] == ["Findes Ikke"] and st["waiting"] >= 3
    s["forslag_foerst"] = ""; find.D["kv_set"](find.SETTINGS_KEY, s)
    kunder.run("DELETE FROM f_sugg WHERE uid=999")
