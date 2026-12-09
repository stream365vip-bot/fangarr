"""3.4.0: forsidens hylder – oprettelse, MDBList, Plex, status, rækkefølge, skjul det sete og automatiske hylder. Alt er opdigtet."""
import datetime
import json

import pytest

from app import forslag, hylder, kunder
from test_28 import PID, post, setup  # noqa: F401


@pytest.fixture(autouse=True)
def rent(setup, monkeypatch):  # noqa: F811
    kunder.run("DELETE FROM g_shelf_item")
    kunder.run("DELETE FROM g_shelf")
    kunder.run("DELETE FROM f_sugg")
    hylder._seen.clear()
    monkeypatch.setattr(hylder, "_seen_set", lambda uid: {("movie", 3)})
    yield setup


ST = {1: ("plex", ""), 2: ("kan", ""), 3: ("plex", ""), 4: ("udkommer", "2099-12-18"), 5: ("auto", ""), 6: ("paavej", "")}


def _fake_status(kind, tmdb, s, today):
    st, start = ST.get(int(tmdb), ("kan", ""))
    return st, start, f"Titel {tmdb}", "2020", f"https://img/{tmdb}.jpg"


def test_gem_og_fejl(client):
    r = client.post("/api/hylder", json={"name": "", "source": "manuel", "param": "film:1"})
    assert r.status_code == 400 and "navn" in r.json()["detail"]
    r = client.post("/api/hylder", json={"name": "Test", "source": "mdblist", "param": "https://example.com/x"})
    assert r.status_code == 400 and "MDBList" in r.json()["detail"]
    assert hylder._mdb_path("https://mdblist.com/lists/bruger/gyser-klassikere") == "bruger/gyser-klassikere"
    assert hylder._mdb_path("mdblist.com/lists/12345") == "12345"
    # 3.11.1: æøå i listenavnet (Jespers liste 3. dec.) – skrevet direkte eller som %C3%A5
    assert hylder._mdb_path("https://mdblist.com/lists/skyn3t/nyt-på-netflix-serier") == "skyn3t/nyt-på-netflix-serier"
    assert hylder._mdb_path("https://mdblist.com/lists/skyn3t/nyt-p%C3%A5-netflix-serier") == "skyn3t/nyt-på-netflix-serier"
    assert hylder._mdb_path("https://mdblist.com/lists/skyn3t/børn-og-æbler/") == "skyn3t/børn-og-æbler"
    assert hylder._mdb_path("https://mdblist.com/lists/a/b%2F..%2Fc") == "" and hylder._mdb_path("https://mdblist.com/lists/a/b c") == ""
    assert hylder._mdb_path("https://example.com/lists/a/b") == ""
    assert hylder._manual_ids("https://www.themoviedb.org/movie/550-fight-club\nserie: 1399\nsludder") == [("movie", 550), ("tv", 1399)]


def test_mdblist_og_status(client, monkeypatch):
    monkeypatch.setenv("MDBLIST_APIKEY", "x")
    monkeypatch.setattr(hylder, "_status", _fake_status)

    class R:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"movies": [{"ids": {"tmdb": 2}, "title": "B", "rank": 2}, {"ids": {"tmdb": 1}, "title": "A", "rank": 1},
                               {"ids": {"tmdb": 3}, "rank": 3}, {"ids": {"tmdb": 4}, "rank": 4}],
                    "shows": [{"tmdb_id": 5, "mediatype": "show", "rank": 5}, {"ids": {"tmdb": 6}, "rank": 6}]}
    monkeypatch.setattr(hylder.httpx, "get", lambda url, params=None, timeout=None: R())
    r = client.post("/api/hylder", json={"name": "Gyser", "source": "mdblist", "param": "https://mdblist.com/lists/a/b",
                                         "view": "list", "head": "both", "icon": "spoegelse"}).json()
    assert r["error"] == "" and r["stats"] == {"total": 6, "plex": 2, "kan": 1, "andet": 3}
    sid = r["id"]
    # "kan ønskes" lægges i Prowlarr-køen
    assert kunder.one("SELECT COUNT(*) n FROM f_sugg WHERE uid=0 AND row='hylde' AND tmdb=2")["n"] == 1
    d = post(client, "hylder", {}).json()
    sh = next(x for x in d["shelves"] if x["shelf"] == sid)
    assert sh["view"] == "list" and sh["head"] == "both" and sh["icon"] == "spoegelse"
    ids = [x["id"] for x in sh["items"]]
    assert ids[0] == 1 and 3 not in ids          # i Plex øverst; 3 er set af kunden → skjult
    badges = {x["id"]: x["badge"] for x in sh["items"]}
    assert badges[1] == "SE NU" and badges[4].startswith("UDKOMMER 18. DEC") and badges[5] == "KOMMER AUTOMATISK" and badges[6] == "PÅ VEJ"
    assert badges[2] in ("KAN ØNSKES", "KAN IKKE SKAFFES LIGE NU", "KLAR")
    # kunden har slået "skjul det sete" fra
    d = post(client, "hylder", {"hide": False}).json()
    assert 3 in [x["id"] for x in next(x for x in d["shelves"] if x["shelf"] == sid)["items"]]


def test_kun_plex_og_datoer(client, monkeypatch):
    monkeypatch.setattr(hylder, "_status", _fake_status)
    r = client.post("/api/hylder", json={"name": "Håndplukket", "source": "manuel", "param": "film:1\nfilm:2\nfilm:4", "show": "plex"}).json()
    d = post(client, "hylder", {}).json()
    sh = next(x for x in d["shelves"] if x["shelf"] == r["id"])
    assert [x["id"] for x in sh["items"]] == [1]
    i = datetime.date.today()
    client.post("/api/hylder", json={"id": r["id"], "name": "Håndplukket", "source": "manuel", "param": "film:1\nfilm:2\nfilm:4",
                                     "date_from": (i + datetime.timedelta(days=3)).isoformat()})
    assert not any(x["shelf"] == r["id"] for x in post(client, "hylder", {}).json()["shelves"])


def test_automatiske_hylder(client):
    for i, (row, seed) in enumerate([("plex", "Havnen"), ("plex", "Havnen"), ("plex", "Øen"), ("plex", "Øen"), ("seed", "Havnen")]):
        kunder.run("INSERT INTO f_sugg (uid, row, kind, tmdb, title, year, poster, genres, seed, score, sub) VALUES (?,?,?,?,?,?,?,?,?,?,'')",
                   (PID, row, "movie", 100 + i, f"T{i}", "2020", "", "[]", seed, 10 - i))
    kunder.run("INSERT OR REPLACE INTO f_sugg_run (uid, at, seeds) VALUES (?,?,?)", (PID, "2026-12-02T08:00:00", json.dumps(["Øen", "Havnen"])))
    client.post("/api/hylder", json={"name": "Fordi du så {titel}", "source": "forslag_plex", "show": "plex"})
    d = post(client, "hylder", {}).json()
    titles = [x["title"] for x in d["shelves"]]
    assert titles[:2] == ["Fordi du så Øen", "Fordi du så Havnen"]
    assert all(it["badge"] == "SE NU" for it in d["shelves"][0]["items"])
    # "kan ønskes"-forslag uden Prowlarr-fund vises ikke
    client.post("/api/hylder", json={"name": "Kan ønskes", "source": "forslag", "show": "wish"})
    assert "Kan ønskes" not in [x["title"] for x in post(client, "hylder", {}).json()["shelves"]]


def test_raekkefoelge_ikon_og_slet(client, monkeypatch):
    monkeypatch.setattr(hylder, "_status", _fake_status)
    a = client.post("/api/hylder", json={"name": "A", "source": "manuel", "param": "film:1"}).json()["id"]
    b = client.post("/api/hylder", json={"name": "B", "source": "manuel", "param": "film:3"}).json()["id"]
    client.post("/api/hylder/order", json={"ids": [b, a]})
    assert [x["name"] for x in client.get("/api/hylder").json()["shelves"]] == ["B", "A"]
    png = "data:image/png;base64," + __import__("base64").b64encode(b"\x89PNG\r\n" + b"0" * 50).decode()
    assert client.post(f"/api/hylder/{a}/icon", json={"data": png}).json()["ok"]
    assert client.post(f"/api/hylder/{a}/icon", json={"data": "data:image/png;base64,QUJD"}).status_code == 400
    client.post("/api/hylder", json={"id": a, "name": "A", "source": "manuel", "param": "film:1", "head": "icon", "icon": "upload"})
    sh = next(x for x in post(client, "hylder", {"hide": False}).json()["shelves"] if x["shelf"] == a)
    # 3.40.0: ikonet er en adresse, guiden henter for sig – ikke selve billedet i svaret
    import re
    from test_28 import H as HEAD
    assert sh["head"] == "icon" and re.fullmatch(r"/api/ikon/%d\?v=[0-9a-f]{10}" % a, sh["icon_img"])
    assert len(json.dumps(sh)) < 3000
    r = client.get(f"/api/konto/find/ikon/{a}", headers=HEAD)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content.startswith(b"\x89PNG")
    assert client.get(f"/api/konto/find/ikon/{a}").status_code == 404 and client.get(f"/api/konto/find/ikon/{b}", headers=HEAD).status_code == 404      # uden nøgle · uden ikon
    v1 = sh["icon_img"]
    png2 = "data:image/png;base64," + __import__("base64").b64encode(b"\x89PNG\r\n" + b"1" * 60).decode()
    assert client.post(f"/api/hylder/{a}/icon", json={"data": png2}).json()["ok"]
    assert next(x for x in post(client, "hylder", {"hide": False}).json()["shelves"] if x["shelf"] == a)["icon_img"] != v1        # nyt billede: ny adresse
    client.delete(f"/api/hylder/{b}")
    assert [x["name"] for x in client.get("/api/hylder").json()["shelves"]] == ["A"]


def test_standardhylder():
    kunder.run("DELETE FROM g_shelf")
    hylder.D["kv_set"]("hylder_seeded", False)
    hylder.init()
    names = [x["name"] for x in hylder.shelves()]
    assert names[0] == "Fordi du så {titel}" and "Nyt på Stream365" in names
    hylder.init()                                     # oprettes kun én gang
    assert len(hylder.shelves()) == len(names)


def test_forslag_plex_raekke(monkeypatch):
    """forslag.build gemmer titler, der ligger på Stream365, i rækken "plex" (uden Prowlarr)."""
    monkeypatch.setattr(forslag, "seen", lambda uid: ([("movie", 10, "Havnen")], {("movie", 10)}))
    res = {"results": [{"id": 20, "mediaType": "movie", "title": "I Plex", "voteCount": 9, "voteAverage": 5, "mediaInfo": {"status": 5}},
                       {"id": 10, "mediaType": "movie", "title": "Set", "mediaInfo": {"status": 5}}]}
    monkeypatch.setattr(forslag.find, "_sx", lambda path, **kw: res if path.endswith(("recommendations", "similar")) else {})
    forslag.build(PID)
    rows = kunder.rows("SELECT row, tmdb, seed FROM f_sugg WHERE uid=?", (PID,))
    assert [(r["row"], r["tmdb"], r["seed"]) for r in rows] == [("plex", 20, "Havnen")]


def test_flere_mdblister_efter_dato(client, monkeypatch):
    """3.8.0: to lister (film + serier) flettes efter added_at, nyeste først; samme titel kun én gang; dårlige adresser afvises."""
    monkeypatch.setenv("MDBLIST_APIKEY", "x")
    F = {"movies": [{"ids": {"tmdb": 11}, "title": "F1", "release_year": 2001, "added_at": "2026-11-05T08:20:08"},
                    {"ids": {"tmdb": 12}, "title": "F2", "release_year": 2002, "added_at": "2026-11-05T08:20:08"},
                    {"ids": {"tmdb": 13}, "title": "F3", "release_year": 2003, "added_at": "2026-10-01T10:00:00"}], "shows": []}
    S = {"movies": [], "shows": [{"ids": {"tmdb": 21}, "title": "S1", "release_year": 2020, "added_at": "2026-11-20T09:00:00"},
                                 {"ids": {"tmdb": 22}, "title": "S2", "release_year": 2021, "added_at": "2026-11-05T08:20:08"}]}
    calls = []

    class R:
        def __init__(self, d):
            self.d, self.status_code = d, 200

        def json(self):
            return self.d

        def raise_for_status(self):
            pass

    def get(url, params=None, timeout=None):
        calls.append((url, dict(params)))
        return R(S if "serier" in url else F)
    monkeypatch.setattr(hylder.httpx, "get", get)
    out = hylder.mdblist_items("https://mdblist.com/lists/u/film\nhttps://mdblist.com/lists/u/serier\nhttps://mdblist.com/lists/u/film")
    assert [(k, t) for k, t, *_ in out] == [("tv", 21), ("movie", 11), ("movie", 12), ("tv", 22), ("movie", 13)]
    assert len(calls) == 2      # samme adresse to gange hentes kun én gang
    assert all(p.get("sort") == "added" and p.get("order") == "desc" for _, p in calls)
    r = client.post("/api/hylder", json={"name": "Nyt", "source": "mdblist", "param": "https://mdblist.com/lists/u/film\nhttps://example.com/x"})
    assert r.status_code == 400 and "example.com" in r.json()["detail"]


def test_plex_forrest_kan_slaas_fra():
    """3.9.0: pr. hylde – titler i Plex forrest (standard) eller kildens rækkefølge uanset Plex."""
    items = lambda: [{"id": 1, "_plex": False, "_year": "2026"}, {"id": 2, "_plex": True, "_year": "2025"}, {"id": 3, "_plex": False, "_year": "2024"}]
    assert [x["id"] for x in hylder._order(items(), {"id": 1, "sort": "list", "plex_first": 1})] == [2, 1, 3]
    assert [x["id"] for x in hylder._order(items(), {"id": 1, "sort": "list", "plex_first": 0})] == [1, 2, 3]
    assert hylder._clean({"name": "x", "source": "manuel", "param": "film:1", "plex_first": False})["plex_first"] == 0
    assert hylder._clean({"name": "x", "source": "manuel", "param": "film:1"})["plex_first"] == 1


def test_nyeste_foerst_efter_udgivelsesdato(client, monkeypatch):
    """3.11.2 (Jesper 3. dec.): "Nyeste først" sorterer efter hele udgivelsesdatoen, så film og serier fra to lister blandes –
    også når alle serier er lagt senere på MDBList-listen end filmene."""
    start = {1: "2026-11-02", 2: "2026-11-20", 3: "2026-10-15", 11: "2026-11-25", 12: "2026-11-10", 13: ""}
    monkeypatch.setattr(hylder, "_status", lambda kind, tmdb, s, today: ("kan", start[int(tmdb)], f"T{tmdb}", "2026", ""))
    monkeypatch.setattr(hylder, "_seen_set", lambda uid: set())
    # kildens rækkefølge: alle serier (11–13) før alle film (1–3), som når serielisten er nyest på MDBList
    monkeypatch.setattr(hylder, "_fetch", lambda sh: [("tv", 11, "", ""), ("tv", 12, "", ""), ("tv", 13, "", ""),
                                                      ("movie", 1, "", ""), ("movie", 2, "", ""), ("movie", 3, "", "")])
    sid = client.post("/api/hylder", json={"name": "Nyt", "source": "manuel", "param": "film:1", "sort": "new", "plex_first": False}).json()["id"]
    hylder.refresh(sid)
    sh = next(x for x in post(client, "hylder", {}).json()["shelves"] if x["shelf"] == sid)
    # nyeste dato først; titlen uden dato (kun år) sidst blandt årets titler
    assert [(x["type"], x["id"]) for x in sh["items"]] == [("tv", 11), ("movie", 2), ("tv", 12), ("movie", 1), ("movie", 3), ("tv", 13)]


def test_plex_hylder_hentes_ofte_og_venter_ikke_paa_seerr(client, monkeypatch):
    """3.40.2: "Nyt på Stream365" hentes hvert 10. minut, og en titel fra Plex vises, selv om Seerr ikke har opdaget den endnu."""
    kald = []
    monkeypatch.setattr(hylder, "_status", lambda kind, tmdb, s, today: kald.append(int(tmdb)) or _fake_status(kind, tmdb, s, today))
    nye = [("movie", 1, "Titel 1", "2020")]
    monkeypatch.setattr(hylder, "plex_new", lambda dage, libs=None, size=80: list(nye))
    monkeypatch.setattr(hylder.time, "sleep", lambda s: None)
    a = client.post("/api/hylder", json={"name": "Nyt", "source": "plex_nyt", "param": "7", "show": "plex"}).json()["id"]
    m = client.post("/api/hylder", json={"name": "Håndplukket", "source": "manuel", "param": "film:1"}).json()["id"]
    assert hylder.refresh_plex() == 1 and (hylder.PLEX_MINUTTER, hylder.PLEX_KILDER) == (10, ("plex_nyt", "plex_samling"))      # kun hylderne fra Plex
    kald.clear()
    nye.insert(0, ("movie", 2, "Titel 2", "2021"))                      # Seerr siger "kan ønskes" om nr. 2 – men den ligger i Plex
    nye.append(("tv", 6, "Titel 6", "2022"))                            # … og "på vej" om nr. 6
    hylder.refresh_plex()
    assert sorted(kald) == [2, 6]                                       # kun de nye slås op – de gamle beholder deres status
    st = {r["tmdb"]: r["st"] for r in kunder.rows("SELECT tmdb, st FROM g_shelf_item WHERE shelf_id=?", (a,))}
    assert st == {1: "plex", 2: "plex", 6: "plex"}
    sh = next(x for x in post(client, "hylder", {"hide": False}).json()["shelves"] if x["shelf"] == a)
    assert sorted(x["id"] for x in sh["items"]) == [1, 2, 6] and all(x["badge"] == "SE NU" for x in sh["items"])
    assert not kunder.rows("SELECT 1 FROM f_sugg WHERE seed=?", (f"hylde:{a}",))      # intet sendes til Prowlarr-køen
    nye.pop(0)
    hylder.refresh_plex()
    assert sorted(r["tmdb"] for r in kunder.rows("SELECT tmdb FROM g_shelf_item WHERE shelf_id=?", (a,))) == [1, 6]      # det, der er faldet ud af Plex' liste, forsvinder
    assert kunder.rows("SELECT 1 FROM g_shelf_item WHERE shelf_id=?", (m,))
