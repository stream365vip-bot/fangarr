"""3.0.0: Stream-point – priser, køb, ønsker med point/enkeltkøb, fortryd og skiftet fra pakker. Alt er opdigtet."""
import glob
import os

import pytest

import efterligning
from app import kunder, main, oensker, point
from test_28 import PID, post, setup  # noqa: F401  (fixturen bruges af alle test her)


@pytest.fixture(autouse=True)
def points(setup):  # noqa: F811
    kunder.run("DELETE FROM p_ledger")
    kunder.run("DELETE FROM k_adjust WHERE customer_id=?", (setup,))
    main.kv_set("point_settings", {})
    yield setup
    main.kv_set("point_settings", {})


def _on():
    main.kv_set("point_settings", {"on": True})


def test_priser():
    main.kv_set("point_settings", {"tv_ppm": 0.282})       # regnestykkerne herunder er med faktor 2 for serier
    assert point.film_points(112) == 64            # 112 × 0,565 = 63,3 → 64
    assert point.film_points(96) == 55
    assert point.single_kr(55) == 6.05             # 5,50 kr. + 10 %
    d = {"type": "tv", "ep_runtime": 44, "seasons": [{"n": n, "episodes": e, "inplex": 0, "state": "kan"} for n, e in
                                                     ((1, 13), (2, 24), (3, 24), (4, 18))]}
    assert point.season_points(d["seasons"][0], 44)[0] == 162       # 13 × 44 × 0,282 = 161,3
    assert point.season_points(d["seasons"][1], 44)[0] == 250       # loft
    assert point.price(d, [1])["disc"] == 0
    assert point.price(d, [1, 2])["disc"] == 5 and point.price(d, [1, 2])["points"] == 392     # (162+250) × 0,95 = 391,4
    assert point.price(d, [1, 2, 3])["disc"] == 8
    assert point.price(d, [1, 2, 3, 4])["disc"] == 12
    half = {"n": 1, "episodes": 10, "inplex": 5}
    assert point.season_points(half, 44)[2] == 5, "kun manglende afsnit tæller"


def test_slaaet_fra_som_foer(client):
    post(client, "check", {"type": "movie", "id": 701})
    c = post(client, "check", {"type": "movie", "id": 701}).json()
    assert "points" not in c["wish"] and c["wish"]["left"]["film"] == 3


def test_oenske_med_point(client, points):
    _on()
    post(client, "check", {"type": "movie", "id": 701})
    c = post(client, "check", {"type": "movie", "id": 701}).json()
    assert c["wish"]["points"]["film"] == 64 and c["wish"]["points"]["balance"] == 0
    r = post(client, "wish", {"type": "movie", "id": 701})
    assert r.status_code == 402 and r.json()["detail"]["need"] == 64 and r.json()["detail"]["single_kr"] == 7.04
    assert not efterligning.SEERR["posted"]
    point.give(points, PID, 100, "Test")
    w = post(client, "wish", {"type": "movie", "id": 701})
    assert w.status_code == 200, w.text
    assert w.json()["points"] == 64 and w.json()["left"]["points"] == 36
    assert point.balance(points) == 36
    rid = w.json()["request_id"]
    assert "64 point givet tilbage" in point.refund(rid, "Gamle Gård")
    assert point.balance(points) == 100
    assert point.refund(rid) == "", "kun én gang"


def test_enkeltkoeb(client, points):
    _on()
    post(client, "check", {"type": "movie", "id": 701})
    w = post(client, "wish", {"type": "movie", "id": 701, "pay": "single"})
    assert w.status_code == 200, w.text and w.json()["single"] is True
    a = kunder.one("SELECT * FROM k_adjust WHERE customer_id=?", (points,))
    assert a["amount"] == 7.04 and a["text"].startswith("Enkeltkøb: Gamle Gård (1998)")
    assert point.balance(points) == 0
    assert "fjernet fra næste betaling" in point.refund(w.json()["request_id"])
    assert not kunder.one("SELECT * FROM k_adjust WHERE customer_id=?", (points,))


def test_koeb_pakke_og_klokke(client, points):
    _on()
    r = post(client, "pointkoeb", {"n": 2})
    assert r.status_code == 200, r.text
    assert r.json()["balance"] == 1000 and r.json()["price"] == 85
    a = kunder.one("SELECT * FROM k_adjust WHERE customer_id=?", (points,))
    assert a["amount"] == 85 and a["text"] == "Stream-point 1.000 point"
    info = post(client, "point", {}).json()
    assert info["balance"] == 1000 and info["typical"]["film"] == 55 and info["history"][0]["kind"] == "koeb"
    point.give(points, PID, 50, "Undskyld ventetiden")
    bell = post(client, "klokke", {}).json()["items"]
    assert any(x["kind"] == "point" and "50 Stream-point" in x["title"] for x in bell)
    lid = kunder.one("SELECT id FROM p_ledger WHERE kind='koeb'")["id"]
    point.undo(lid)
    assert point.balance(points) == 50 and not kunder.one("SELECT * FROM k_adjust WHERE customer_id=?", (points,))


def test_familie_uden_point(client, points):
    _on()
    kunder.run("UPDATE k_customers SET kind='egen' WHERE id=?", (points,))
    post(client, "check", {"type": "movie", "id": 701})
    c = post(client, "check", {"type": "movie", "id": 701}).json()
    assert "points" not in c["wish"] and c["wish"]["left"]["family"] is True
    assert post(client, "wish", {"type": "movie", "id": 701}).status_code == 200
    assert point.balance(points) == 0


def test_skiftet(client, points):
    pv = client.get("/api/point/preview").json()
    me = next(r for r in pv["rows"] if r["customer_id"] == points)
    assert me["film"] == 3 and me["convert"] == 207 and me["welcome"] == 100      # 3 × 55 × 1,25 = 206,25 → 207
    assert me["stop"] and me["stop"][0]["package"] == "Lille"
    assert client.post("/api/point/switch", json={}).status_code == 400, "Seerr skal være lukket først"
    r = client.post("/api/point/switch", json={"seerr_closed": True}).json()
    assert r["ok"] and r["customers"] >= 1 and os.path.exists(r["backup"])
    assert point.on() and point.balance(points) == 307
    assert kunder.one("SELECT pending FROM s_pkg WHERE plex_user_id=?", (PID,))["pending"] == "", "pakken stoppes fra næste betaling"
    r2 = client.post("/api/point/switch", json={"seerr_closed": True}).json()
    assert point.balance(points) == 307 and r2["customers"] == 0, "kan køres igen uden dobbelt point"
    bell = post(client, "klokke", {}).json()["items"]
    assert any("lavet om til 207 Stream-point" in x["title"] for x in bell)
    assert any("100 velkomstpoint" in x["title"] for x in bell)
    for f in glob.glob(os.path.join(main.DATA_DIR, "backup", "foer-stream-point-*.db")):
        os.remove(f)


def test_seerr_ubegraenset_i_pointtilstand(points):
    _on()
    c = kunder.one("SELECT * FROM k_customers WHERE id=?", (points,))
    bits, m, t, why, _ = oensker._want(c, PID, {}, set(), 1, oensker.packages(), {})
    assert bits == oensker.REQ and m == oensker.UNLIMITED and t == oensker.UNLIMITED and "Stream-point" in why


def test_admin_giv_og_indstillinger(client, points):
    r = client.post("/api/point/give", json={"customer_id": points, "points": 25, "text": "Gave"})
    assert r.status_code == 200 and r.json()["balance"] == 25
    assert client.post("/api/point/give", json={"customer_id": points, "points": -50}).status_code == 400
    s = client.put("/api/point/settings", json={"film_ppm": "0,6", "packages": [{"points": 100, "price": 10}]}).json()
    assert s["settings"]["film_ppm"] == 0.6 and s["settings"]["packages"] == [{"points": 100, "price": 10.0}]
    assert client.get(f"/api/point/customer/{points}").json()["balance"] == 25


def test_serier_faktor_1_som_standard():
    assert point.season_points({"episodes": 16, "inplex": 0}, 44)[0] == 100     # 16 × 44 × 0,141 = 99,3


def test_koeb_og_oensk(client, points):
    _on()
    post(client, "check", {"type": "movie", "id": 701})
    r = post(client, "wish", {"type": "movie", "id": 701, "pk": [0]})       # 250 point (25 kr.) og ønsk filmen (64 point)
    assert r.status_code == 200, r.text
    assert point.balance(points) == 250 - 64
    a = kunder.one("SELECT * FROM k_adjust WHERE customer_id=?", (points,))
    assert a["amount"] == 25 and a["text"] == "Stream-point 250 point"
    kunder.run("DELETE FROM p_ledger"); kunder.run("DELETE FROM k_adjust WHERE customer_id=?", (points,))
    efterligning.SEERR["requests"] = []
    assert post(client, "wish", {"type": "movie", "id": 701, "pk": [9]}).status_code == 400


def test_traek_point_fra_alle(client, points):
    """3.3.0: træk et antal eller hele saldoen – aldrig under 0, kan fortrydes pr. kunde."""
    point.give(points, PID, 80, "Gave")
    L = client.get("/api/point/take_list").json()
    assert [x["balance"] for x in L if x["customer_id"] == points] == [80]
    r = client.post("/api/point/take_all", json={"customers": [points], "points": 100}).json()
    assert r["points"] == 80 and point.balance(points) == 0          # kun det, kunden havde
    assert client.post("/api/point/take_all", json={"customers": [points], "points": 10}).json()["customers"] == 0
    lid = [h for h in point.history(points, 10) if h["kind"] == "ret"][0]["id"]
    client.delete(f"/api/point/ledger/{lid}")
    assert point.balance(points) == 80                                  # fortrudt
    client.post("/api/point/take_all", json={"customers": [points], "all": True})
    assert point.balance(points) == 0
    assert client.post("/api/point/take_all", json={"customers": [], "points": 5}).status_code == 400
    assert client.post("/api/point/take_all", json={"customers": [points], "points": 0}).status_code == 400


def test_fjern_besked_fra_klokken(client, points):
    """3.3.1: beskeden om velkomstpoint kan fjernes fra guidens klokke for alle kunder."""
    import datetime
    _on()
    point.give(points, PID, 100, "Velkomst", kind="velkomst")
    cut = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=14)
    assert any("velkomstpoint" in x["title"] for x in point.bell(points, cut))
    client.put("/api/point/settings", json={"bell_hide": ["velkomst", "noget"]})
    assert point.settings()["bell_hide"] == ["velkomst"]
    assert not point.bell(points, cut)
    client.put("/api/point/settings", json={"bell_hide": []})
    assert point.bell(points, cut)


def test_kan_oenske_viser_point(client, points):
    """3.3.2: i pointtilstand viser tabellen "Kan ønske nu" saldo og brugte point."""
    _on()
    point.give(points, PID, 120, "Gave")
    main.kv_set("oensker_state", {"can": [{"seerr_id": 1, "name": "Test", "plex_user_id": PID, "customer_id": points,
                                           "basis": "Stream-point (ønsker via guiden)", "limits": "ubegrænset"}]})
    d = client.get("/api/oensker/state").json()
    assert d["points_on"] is True
    x = d["state"]["can"][0]
    assert x["points"] == 120 and x["pused"] == {"n": 0, "points": 0}


def test_nulstil_konto(client, points, capsys):
    """3.3.7: nulstil en testkonto – saldoen bliver stående som én linje "Startsaldo"."""
    from app import nulstil, kunder as K
    _on()
    point.give(points, PID, 300, "Gave")
    point.give(points, PID, -100, "Brugt", kind="ret")
    c = K.one("SELECT name FROM k_customers WHERE id=?", (points,))
    assert nulstil.cli([c["name"]]) == 0
    assert point.balance(points) == 200 and len(point.history(points, 50)) == 2     # kun vist
    assert nulstil.cli([c["name"], "--udfoer"]) == 0
    h = point.history(points, 50)
    assert point.balance(points) == 200 and len(h) == 1 and h[0]["text"] == "Startsaldo"
    assert "Kopi af databasen" in capsys.readouterr().out


def test_nulstil_beholder_forslag(client, points):
    """3.3.8: anbefalingerne bliver stående."""
    from app import nulstil, kunder as K
    K.run("CREATE TABLE IF NOT EXISTS f_sugg (uid INTEGER, row TEXT, kind TEXT, tmdb INTEGER, title TEXT, year TEXT, poster TEXT,"
          " genres TEXT, seed TEXT, score REAL, sub TEXT, PRIMARY KEY (uid, row, kind, tmdb))")
    K.run("INSERT INTO f_sugg (uid, row, kind, tmdb, title) VALUES (?, 'fordi', 'movie', 1, 'X')", (PID,))
    c = K.one("SELECT name FROM k_customers WHERE id=?", (points,))
    before = K.one("SELECT COUNT(*) n FROM f_sugg WHERE uid=?", (PID,))["n"]
    nulstil.cli([c["name"], "--udfoer"])
    assert before >= 1 and K.one("SELECT COUNT(*) n FROM f_sugg WHERE uid=?", (PID,))["n"] == before
