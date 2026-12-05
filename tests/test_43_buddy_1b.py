"""3.17.0 (Buddy etape 1b): titelkataloget fra Plex og TMDB, de punkter Fangarr selv regner ud, og jobstyringen. Ingen AI.

Plex og TMDB er efterlignet med små funktioner – der er ingen kald ud af huset.
"""
import datetime
import json

import pytest

from app import buddy, main
from app.buddy import titler

T = datetime.date(2026, 12, 4)


def film(**k):
    d = {"title": "Testfilmen", "releaseDate": "2015-03-01", "originalLanguage": "en", "runtime": 110, "voteCount": 2000, "voteAverage": 7.0,
         "genres": [{"id": 18, "name": "Drama"}], "productionCountries": [{"iso_3166_1": "US"}], "keywords": [], "overview": "En film."}
    d.update(k)
    return titler.facts_from("movie", d)


def serie(**k):
    d = {"name": "Testserien", "firstAirDate": "2019-01-01", "originalLanguage": "en", "numberOfSeasons": 2, "numberOfEpisodes": 16, "status": "Returning Series",
         "type": "Scripted", "voteCount": 400, "voteAverage": 7.5, "genres": [{"id": 18, "name": "Drama"}], "originCountry": ["US"], "overview": "En serie."}
    d.update(k)
    return titler.facts_from("tv", d)


def M(kind, f):
    return titler.marks(kind, f, T)


def test_film_genrer_og_form():
    m = M("movie", film(genres=[{"id": 28, "name": "Action"}, {"id": 53, "name": "Thriller"}, {"id": 9648, "name": "Mysterie"}]))
    assert (m["action"], m["thriller"], m["mysterie"], m["krimi"], m["drama"], m["gys"]) == (1, 1, 1, 0, 0, 0)
    assert (m["film"], m["serie"], m["miniserie"], m["lang_serie"]) == (1, 0, 0, 0)
    assert (m["kort_spilletid"], m["lang_spilletid"]) == (0, 0)                       # 110 min rammer ingen af dem
    assert M("movie", film(runtime=89))["kort_spilletid"] == 1 and M("movie", film(runtime=90))["kort_spilletid"] == 0 and M("movie", film(runtime=150))["lang_spilletid"] == 1
    assert "sand_historie" not in m                                                    # afgøres af AI, når nøgleordet mangler
    assert M("movie", film(keywords=[{"id": 1, "name": "Based on True Story"}]))["sand_historie"] == 1
    h = M("movie", film(genres=[{"id": 36, "name": "Historie"}]))
    assert (h["historisk"], h["krig"], h["western"], h["musik"]) == (1, 0, 0, 0)                 # katalog 4: hver for sig
    k = M("movie", film(genres=[{"id": 10752, "name": "Krig"}, {"id": 37, "name": "Western"}, {"id": 10402, "name": "Musik"}, {"id": 80, "name": "Krimi"}]))
    assert (k["historisk"], k["krig"], k["western"], k["musik"], k["krimi"], k["mysterie"]) == (0, 1, 1, 1, 1, 0)


def test_serie_genrer_gaar_til_ai():
    m = M("tv", serie(genres=[{"id": 10759, "name": "Action & Adventure"}, {"id": 18, "name": "Drama"}]))
    assert "action" not in m and "eventyr" not in m                                    # sammenlagt genre: AI skiller dem ad
    assert m["scifi"] == 0 and m["fantasy"] == 0 and m["krig"] == 0 and m["western"] == 0 and m["mysterie"] == 0 and "historisk" not in m and "musik" not in m          # genren mangler: 0
    assert not {"thriller", "gys", "romantik"} & set(m)                                # findes ikke for serier hos TMDB: altid AI
    assert (m["film"], m["serie"], m["drama"], m["kort_spilletid"]) == (0, 1, 1, 0)
    assert "krig" not in M("tv", serie(genres=[{"id": 10768, "name": "War & Politics"}]))
    assert M("tv", serie(genres=[{"id": 37, "name": "Western"}, {"id": 9648, "name": "Mystery"}]))["western"] == 1


def test_serie_form():
    assert M("tv", serie())["miniserie"] == 0 and M("tv", serie())["lang_serie"] == 0  # 2 sæsoner, 16 afsnit: ingen af dem
    assert M("tv", serie(type="Miniseries"))["miniserie"] == 1
    assert M("tv", serie(numberOfSeasons=1, numberOfEpisodes=8, status="Ended"))["miniserie"] == 1
    assert M("tv", serie(numberOfSeasons=1, numberOfEpisodes=8))["miniserie"] == 0     # ikke afsluttet
    assert M("tv", serie(numberOfSeasons=2, numberOfEpisodes=40))["lang_serie"] == 1
    assert M("tv", serie(numberOfSeasons=3, numberOfEpisodes=22))["lang_serie"] == 1
    assert M("tv", serie(numberOfSeasons=3, numberOfEpisodes=9))["lang_serie"] == 0


def test_nordisk_britisk_sprog():
    assert M("movie", film(originalLanguage="da", productionCountries=[{"iso_3166_1": "DK"}]))["nordisk"] == 1
    assert M("movie", film(originalLanguage="en", productionCountries=[{"iso_3166_1": "DK"}, {"iso_3166_1": "US"}]))["nordisk"] == 0.6
    assert M("movie", film())["nordisk"] == 0
    assert M("movie", film(productionCountries=[{"iso_3166_1": "IE"}]))["britisk"] == 1
    assert M("movie", film(originalLanguage="fr"))["andre_sprog"] == 1 and M("movie", film(originalLanguage="sv"))["andre_sprog"] == 0
    assert M("tv", serie(originCountry=["GB"]))["britisk"] == 1                         # serier: oprindelsesland, når produktionsland mangler


def test_kendt_eller_overset_er_ikke_punkter_men_faste_graenser():
    """3.17.1: ingen punkter om kendt/bedømt. udbredelse() bruger faste grænser og siger None, hvor TMDB's tal ikke kan bruges."""
    assert not {"kendt", "mindre_kendt", "hoejt_bedoemt", "kult"} & set(M("movie", film())) and not {"kendt", "mindre_kendt", "hoejt_bedoemt"} & set(M("tv", serie()))
    U = lambda kind, f: titler.udbredelse(kind, f, T)
    assert U("movie", film(voteCount=5000)) == "kendt" and U("movie", film(voteCount=4999)) == "mellem"
    assert U("movie", film(voteCount=250)) == "mellem" and U("movie", film(voteCount=249)) == "overset"
    assert U("tv", serie(voteCount=1200)) == "kendt" and U("tv", serie(voteCount=30)) == "mellem" and U("tv", serie(voteCount=29)) == "overset"
    assert U("movie", film(voteCount=20, releaseDate="2026-09-01")) is None               # under 1 år gammel: ved ikke endnu
    assert U("movie", film(voteCount=9000, originalLanguage="da")) is None               # nordisk: TMDB's tal siger intet
    assert U("movie", film(voteCount=9000, productionCountries=[{"iso_3166_1": "SE"}])) is None
    assert U("movie", titler.facts_from("movie", {"title": "Tom"})) is None


def test_alder():
    assert M("movie", film(releaseDate="1989-12-31"))["aeldre"] == 1 and M("movie", film(releaseDate="1990-01-01"))["aeldre"] == 0
    assert M("movie", film(releaseDate="2022-01-01"))["ny"] == 1 and M("movie", film(releaseDate="2021-01-01"))["ny"] == 0


def test_manglende_data_er_ved_ikke_og_ikke_nul():
    m = M("movie", titler.facts_from("movie", {"title": "Tom"}))
    for k in ("drama", "action", "animation", "nordisk", "britisk", "andre_sprog", "kort_spilletid", "lang_spilletid", "aeldre", "ny", "krimi", "mysterie", "western", "historisk", "krig", "musik"):
        assert m[k] is None, k
    assert m["film"] == 1
    assert titler.facts_from("movie", {"title": "Tom"})["dato"] == ""


def test_alle_tmdb_punkter_er_daekket():
    """Hvert punkt med kilden TMDB skal få en værdi for en film – og for en serie, medmindre AI'en afgør det."""
    from app.buddy import katalog
    mf, ms = M("movie", film()), M("tv", serie())
    for p in katalog.PUNKTER:
        if p["kilde"] == "tmdb":
            assert p["key"] in mf, p["key"]
            assert p["key"] in ms or p["serie_ai"], p["key"]
    assert not set(mf) - {p["key"] for p in katalog.PUNKTER} and not set(ms) - {p["key"] for p in katalog.PUNKTER}


# ---------------------------------------------------------------- natjobbet med efterlignet Plex og TMDB

PLEX = {"1": [{"ratingKey": 11, "title": "Den gamle film", "year": 1975, "Guid": [{"id": "imdb://tt1"}, {"id": "tmdb://101"}]},
              {"ratingKey": 12, "title": "Uden nummer", "year": 2020, "Guid": [{"id": "imdb://tt2"}]},
              {"ratingKey": 13, "title": "Findes ikke hos TMDB", "year": 2021, "Guid": [{"id": "tmdb://404"}]}],
        "2": [{"ratingKey": 21, "title": "Krimiserien", "year": 2019, "Guid": [{"id": "tmdb://201"}]}]}
TMDB = {("movie", 101): {"title": "Den gamle film", "releaseDate": "1975-05-01", "originalLanguage": "da", "runtime": 88, "voteCount": 120, "voteAverage": 7.1,
                         "genres": [{"id": 35, "name": "Komedie"}], "productionCountries": [{"iso_3166_1": "DK"}], "overview": ""},
        ("tv", 201): {"name": "Krimiserien", "firstAirDate": "2019-02-01", "originalLanguage": "en", "numberOfSeasons": 1, "numberOfEpisodes": 6, "status": "Ended",
                      "type": "Miniseries", "voteCount": 2000, "voteAverage": 8.2, "genres": [{"id": 80, "name": "Krimi"}], "originCountry": ["GB"], "overview": "Krimi."}}
STATE = {"nede": False, "kald": []}


def _plex_get(path, **p):
    key = path.split("/")[3]
    rows = PLEX[key]
    start, size = p["X-Plex-Container-Start"], p["X-Plex-Container-Size"]
    return {"totalSize": len(rows), "Metadata": rows[start:start + size]}


def _tmdb(path, language="da"):
    STATE["kald"].append((path, language))
    if STATE["nede"]:
        raise RuntimeError("nede")
    _, kind, tmdb = path.split("/")
    d = TMDB.get((kind, int(tmdb)))
    if d and language == "en":
        return {**d, "overview": "An old film."}
    return d


@pytest.fixture()
def kat(client, monkeypatch):
    con = main.db()
    with con:
        con.execute("DELETE FROM b_title")
        con.execute("DELETE FROM b_job_run")
    con.close()
    main.kv_set("buddy", "{}")
    main.kv_set("buddy_fejl_i_traek", "0")
    STATE.update(nede=False, kald=[])
    beskeder = []
    for d in (buddy.D, titler.D):
        monkeypatch.setitem(d, "plex_sections", lambda: [{"key": "1", "title": "Film", "type": "movie"}, {"key": "2", "title": "Serier", "type": "show"},
                                                           {"key": "9", "title": "Musik", "type": "artist"}])
        monkeypatch.setitem(d, "plex_get", _plex_get)
        monkeypatch.setitem(d, "tmdb", _tmdb)
        monkeypatch.setitem(d, "pause", 0)
        monkeypatch.setitem(d, "telegram", beskeder.append)
    monkeypatch.setattr(titler, "SIDE", 2)                      # så bladringen i Plex også bliver prøvet
    return beskeder


def test_koersel(kat, client):
    res = buddy.koer()
    assert res == {"plex": 3, "uden_tmdb": 1, "fakta": 2, "ukendt": 1, "ude": 0, "samling": 0}
    t = client.get("/api/buddy/titel/movie/101").json()
    assert t["title"] == "Den gamle film" and t["bibliotek"] == "Film" and t["status"] == "fakta"
    assert t["fakta"]["tekst_en"] == "An old film."                                   # dansk tekst manglede: engelsk hentet
    v = {p["key"]: (p["v"], p["tilstand"]) for p in t["punkter"]}
    assert v["komedie"] == (1, "tmdb") and v["nordisk"] == (1, "tmdb") and v["aeldre"] == (1, "tmdb") and v["kort_spilletid"] == (1, "tmdb")
    assert "mindre_kendt" not in v and "kult" not in v and v["moerk"] == (None, "ai") and v["sand_historie"] == (None, "ai")
    s = {p["key"]: (p["v"], p["tilstand"]) for p in client.get("/api/buddy/titel/tv/201").json()["punkter"]}
    assert s["miniserie"] == (1, "tmdb") and s["britisk"] == (1, "tmdb") and s["historisk"] == (None, "ai") and s["gys"] == (None, "ai") and s["action"] == (0, "tmdb")
    u = client.get("/api/buddy/fordeling").json()["udbredelse"]                         # 3.17.1: kendt/overset med faste grænser
    assert u["version"] == 1 and u["film"]["uden"] == 1 and sum(u["serier"].values()) == 1  # den danske film har ingen brugbare tal
    d = client.get("/api/buddy").json()
    assert d["status"]["i_plex"] == 3 and d["status"]["fakta"] == 2 and d["status"]["mangler"] == 1 and d["koerer"] is False
    assert d["koersler"][0]["status"] == "ok" and "1 uden TMDB-nummer" in d["koersler"][0]["fejl"]
    assert not kat                                                                      # ingen besked ved en almindelig kørsel


def test_ukendt_titel_saettes_til_side_efter_tre_koersler(kat, client):
    for _ in range(3):
        buddy.koer()
    t = client.get("/api/buddy/titel/movie/404").json()
    assert t["status"] == "sat_til_side" and t["fejl"] == 3 and t["fejl_tekst"] == "TMDB kender ikke titlen"
    n = len(STATE["kald"])
    buddy.koer()
    assert len(STATE["kald"]) == n                                                      # spørges ikke igen
    assert [x["tmdb"] for x in client.get("/api/buddy/titler?vis=til_side").json()["titler"]] == [404]


def test_tmdb_nede_giver_fejl_uden_at_titlerne_faar_skylden(kat, client, monkeypatch):
    monkeypatch.setattr(titler, "STOP_EFTER", 2)
    STATE["nede"] = True
    buddy.koer()
    d = client.get("/api/buddy").json()
    assert d["koersler"][0]["status"] == "fejl" and "svarer ikke" in d["koersler"][0]["fejl"]
    assert client.get("/api/buddy/titel/movie/101").json()["fejl"] == 0
    assert not kat                                                                      # én fejl: ingen besked
    buddy.koer()
    assert len(kat) == 1 and "fejlet to gange i træk" in kat[0]
    buddy.koer()
    assert len(kat) == 1                                                                # ikke en besked pr. nat
    STATE["nede"] = False
    buddy.koer()
    assert len(kat) == 2 and "i orden igen" in kat[1]
    assert client.get("/api/buddy").json()["status"]["fakta"] == 2


def test_laas_mod_dobbeltkoersel(kat, client):
    rid = buddy._job_start("titler")
    assert rid and buddy._job_start("titler") is None and buddy.koer() is None
    assert client.post("/api/buddy/koer").status_code == 409
    gammel = (datetime.datetime.now() - datetime.timedelta(minutes=20)).isoformat(timespec="seconds")
    con = main.db()
    with con:
        con.execute("UPDATE b_job_run SET puls=? WHERE id=?", (gammel, rid))
    con.close()
    assert buddy.koer() is not None                                                     # en død kørsel spærrer ikke
    r = {x["id"]: x for x in client.get("/api/buddy").json()["koersler"]}
    assert r[rid]["status"] == "afbrudt"


def test_titel_der_forsvinder_fra_plex(kat, client, monkeypatch):
    buddy.koer()
    monkeypatch.setitem(PLEX, "2", [])
    buddy.koer()
    assert client.get("/api/buddy/titel/tv/201").json()["i_plex"] is False
    assert client.get("/api/buddy").json()["status"]["i_plex"] == 2
    assert [x["tmdb"] for x in client.get("/api/buddy/titler?vis=ude").json()["titler"]] == [201]


def test_plex_fejl_fjerner_ingen_titler(kat, client, monkeypatch):
    buddy.koer()

    def nede(path, **p):
        raise RuntimeError("Plex nede")
    for d in (buddy.D, titler.D):
        monkeypatch.setitem(d, "plex_get", nede)
    buddy.koer()
    d = client.get("/api/buddy").json()
    assert d["koersler"][0]["status"] == "fejl" and d["status"]["i_plex"] == 3


def test_valg_af_biblioteker_og_natjob(kat, client):
    b = client.get("/api/buddy/biblioteker").json()["biblioteker"]
    assert [(x["title"], x["valgt"]) for x in b] == [("Film", True), ("Serier", True)]   # musik er ikke med
    r = client.post("/api/buddy/indstillinger", json={"libs": ["1"], "job": False}).json()
    assert (r["job"], r["libs"]) == (False, ["1"])
    assert buddy.koer()["plex"] == 2
    assert [x["valgt"] for x in client.get("/api/buddy/biblioteker").json()["biblioteker"]] == [True, False]


def test_soegning_fordeling_og_hent_igen(kat, client):
    buddy.koer()
    assert [x["title"] for x in client.get("/api/buddy/titler?q=krimi").json()["titler"]] == ["Krimiserien"]
    assert len(client.get("/api/buddy/titler").json()["titler"]) == 3
    f = client.get("/api/buddy/fordeling").json()
    p = {x["key"]: x for x in f["punkter"]}
    assert f["film"] == 1 and f["serier"] == 1 and p["nordisk"]["film"] == 1 and p["miniserie"]["serier"] == 1 and p["gys"]["ai"] == 1
    assert client.post("/api/buddy/titel/movie/404/igen").status_code == 404
    TMDB[("movie", 404)] = {"title": "Nu findes den", "releaseDate": "2021-01-01", "originalLanguage": "en", "genres": [{"id": 27, "name": "Gys"}], "overview": "Gys."}
    try:
        t = client.post("/api/buddy/titel/movie/404/igen").json()
        assert t["status"] == "fakta" and {p["key"]: p["v"] for p in t["punkter"]}["gys"] == 1
    finally:
        TMDB.pop(("movie", 404))
    assert client.get("/api/buddy/titel/movie/999").status_code == 404


def test_stop_knappen_er_ikke_en_fejl(kat, client, monkeypatch):
    orig = titler.hent_fakta

    def stop_efter_foerste(kind, tmdb):
        buddy._stop.set()
        return orig(kind, tmdb)
    monkeypatch.setattr(titler, "hent_fakta", stop_efter_foerste)
    buddy.koer()
    r = client.get("/api/buddy").json()["koersler"][0]
    assert r["status"] == "afbrudt" and "Stoppet med knappen" in r["fejl"]
    assert main.kv_get("buddy_fejl_i_traek") in ("0", 0, None, "") and not kat
    monkeypatch.setattr(titler, "hent_fakta", orig)
    assert buddy.koer()["fakta"] >= 1                           # næste kørsel fortsætter, hvor den slap


def test_nyt_katalog_regner_titlerne_om_ved_opstart(kat, client):
    """3.17.1: gamle mærker (fx "kendt") forsvinder, når Fangarr starter med et nyt katalog – uden at hente fakta igen."""
    buddy.koer()
    buddy._run("UPDATE b_title SET tmdb_marks=? WHERE kind='movie' AND tmdb=101", ('{"kendt":1,"krimi":1}',))
    main.kv_set("buddy_katalog", "3")
    buddy.init()
    m = json.loads(buddy._rows("SELECT tmdb_marks FROM b_title WHERE kind='movie' AND tmdb=101")[0]["tmdb_marks"])
    assert "kendt" not in m and "mysterie" in m and main.kv_get("buddy_katalog") == str(buddy.katalog.KATALOG_VERSION)
