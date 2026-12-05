"""3.23.0, trin B1a: Buddy i guiden – tænd/sluk pr. konto, nødbremse og måling. Alle konti og titler er opdigtede."""
import datetime
import json

import pytest
from fastapi.testclient import TestClient

from app import kob, main
from app.buddy import guide

TOKEN = "t" * 40
H = {"X-Nyt-Token": TOKEN}
JESPER, KUNDE = 9001, 9002
NU = {"t": datetime.datetime(2026, 12, 5, 12, 0, 0)}


@pytest.fixture()
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture()
def g(client, monkeypatch):
    for t in ("b_liste", "b_haendelse", "b_fulgt", "b_maal_sum"):
        main.kunder.run(f"DELETE FROM {t}")
    main.kv_set("buddy_guide", "{}")
    monkeypatch.setattr(kob, "TOKEN", TOKEN)
    NU["t"] = datetime.datetime(2026, 12, 5, 12, 0, 0)
    monkeypatch.setitem(guide.D, "nu", lambda: NU["t"])
    guide._rate.clear()
    return client


def _til(test=False):
    guide.gem({"konti": {str(JESPER): {"on": True, "test": test, "navn": "Jesper"}}})


def _post(c, typ, liste, kind=None, tmdb=None, uid=JESPER):
    return c.post("/api/buddy/g/haendelse", json={"uid": uid, "liste": liste, "type": typ, "kind": kind, "tmdb": tmdb}, headers=H).json()["ok"]


def test_standard_er_slukket_og_noedbremsen_gaar_forud(g):
    assert guide.indst() == {"slukket": False, "konti": {}} and not guide.er_til(JESPER) and not guide.er_test(JESPER)
    assert g.post("/api/buddy/g/status", json={"uid": JESPER}, headers=H).json() == {"on": False, "test": False}
    _til(test=True)
    assert g.post("/api/buddy/g/status", json={"uid": JESPER}, headers=H).json() == {"on": True, "test": True}
    assert g.post("/api/buddy/g/status", json={"uid": KUNDE}, headers=H).json() == {"on": False, "test": False}
    for skidt in (None, "", "abc", {"x": 1}):
        assert g.post("/api/buddy/g/status", json={"uid": skidt}, headers=H).json() == {"on": False, "test": False}
    d = g.post("/api/buddy/guide", json={"slukket": True}).json()
    assert d["slukket"] is True and d["konti"][str(JESPER)]["on"] is True                  # listen huskes, men gælder ikke
    assert g.post("/api/buddy/g/status", json={"uid": JESPER}, headers=H).json() == {"on": False, "test": False}
    assert guide.ny_liste(JESPER, "mere", [("movie", 1)]) == 0
    g.post("/api/buddy/guide", json={"slukket": False})
    assert guide.er_til(JESPER) and guide.er_test(JESPER)


def test_kun_guiden_maa_spoerge(g):
    _til()
    for path in ("/api/buddy/g/status", "/api/buddy/g/haendelse"):
        assert g.post(path, json={"uid": JESPER}).status_code == 404
        assert g.post(path, json={"uid": JESPER}, headers={"X-Nyt-Token": "forkert" * 8}).status_code == 404


def test_fangarr_gemmer_konti_og_rydder_dem_der_er_slaaet_helt_fra(g):
    main.kunder.run("INSERT OR REPLACE INTO k_plex (user_id, username, friendly_name) VALUES (?,?,?)", (JESPER, "jesper_opdigtet", "Jesper Opdigtet"))
    d = g.get("/api/buddy/guide").json()
    assert {"uid": JESPER, "navn": "Jesper Opdigtet"} in d["plex_konti"] and d["konti"] == {} and d["slukket"] is False and "mere" in d["steder"]
    d = g.post("/api/buddy/guide", json={"konti": {str(JESPER): {"on": True, "test": True, "navn": "Jesper Opdigtet"}, "777": {"on": True}, "abc": {"on": True}}}).json()
    assert set(d["konti"]) == {str(JESPER), "777"} and d["ukendte"] == [777]
    d = g.post("/api/buddy/guide", json={"konti": {str(JESPER): {"on": False, "test": False}}}).json()
    assert d["konti"] == {}                                                                 # hverken til eller test: kontoen står ikke på listen
    main.kunder.run("DELETE FROM k_plex WHERE user_id=?", (JESPER,))


def test_intet_gemmes_for_en_konto_uden_buddy(g):
    assert guide.ny_liste(KUNDE, "mere", [("movie", 1), ("movie", 2)]) == 0
    _til()
    L = guide.ny_liste(JESPER, "mere", [("movie", 1), ("movie", 2)], anker=("movie", 99), motor=3)
    assert L > 0 and guide.ny_liste(JESPER, "findes-ikke", [("movie", 1)]) == 0 and guide.ny_liste(JESPER, "mere", []) == 0
    assert not _post(g, "aaben", L, "movie", 1, uid=KUNDE)                                 # en anden konto kan ikke skrive på Jespers liste
    guide.gem({"konti": {}})
    assert not _post(g, "synlig", L) and main.kunder.rows("SELECT COUNT(*) n FROM b_haendelse")[0]["n"] == 0


def test_haendelser_taeller_en_gang_og_kun_titler_fra_listen(g):
    _til()
    L = guide.ny_liste(JESPER, "mere", [("movie", 1), ("movie", 2), ("tv", 3), ("movie", 4)], anker=("movie", 99), motor=3)
    assert guide.oversigt()["steder"] == []                                                # ikke på skærmen endnu: tæller ikke som vist
    assert _post(g, "synlig", L) and not _post(g, "synlig", L)
    assert _post(g, "aaben", L, "movie", 1) and not _post(g, "aaben", L, "movie", 1)       # samme tryk tæller én gang
    assert _post(g, "liste", L, "movie", 1) and _post(g, "plex", L, "tv", 3) and _post(g, "afvis", L, "movie", 4) and _post(g, "aaben", L, "movie", 4)
    assert not _post(g, "aaben", L, "movie", 555) and not _post(g, "aaben", L, "tv", 1) and not _post(g, "hack", L, "movie", 1) and not _post(g, "aaben", 99999, "movie", 1)
    assert not _post(g, "aaben", L, "movie", "x") and not _post(g, "aaben", "x", "movie", 1)
    s = guide.oversigt()["steder"]
    assert len(s) == 1 and s[0]["sted"] == "mere" and s[0]["navn"] == "Mere som denne"
    assert (s[0]["lister"], s[0]["vist"], s[0]["aabnet"], s[0]["plex"], s[0]["liste"], s[0]["afvist"]) == (1, 4, 2, 1, 1, 1)
    assert s[0]["top3"] == {"vist": 3, "aabnet": 1} and s[0]["resten"] == {"vist": 1, "aabnet": 1}
    assert guide.afviste(JESPER) == {("movie", 4)} and guide.afviste(KUNDE) == set()
    L2 = guide.ny_liste(JESPER, "humoer", [("movie", 5)])
    assert _post(g, "aaben", L2, "movie", 5) and main.kunder.rows("SELECT synlig_at FROM b_liste WHERE id=?", (L2,))[0]["synlig_at"]      # et tryk beviser, at rækken var på skærmen
    L3 = guide.ny_liste(JESPER, "humoer", [("movie", 6)])
    assert _post(g, "synlig", L3) and _post(g, "forlad", L3) and not _post(g, "forlad", L3)
    h = {x["sted"]: x for x in guide.oversigt()["steder"]}["humoer"]
    assert h["lister"] == 2 and h["forladt"] == 1 and guide.oversigt()["konti"] == 1
    d = g.get("/api/buddy/maaling?dage=7").json()
    assert d["dage"] == 7 and [x["sted"] for x in d["steder"]] == ["mere", "humoer"] and d["regler"] == {"faerdig_pct": 85, "i_gang_afsnit": 2, "foelg_dage": 30, "raa_dage": 180}


def test_tautulli_opfoelgning_taeller_kun_det_der_er_set_efter_forslaget(g, monkeypatch):
    _til()
    L = guide.ny_liste(JESPER, "mere", [("movie", 1), ("movie", 2), ("tv", 3), ("tv", 4), ("movie", 5)])
    _post(g, "synlig", L)
    ts = lambda d, h=20: int(datetime.datetime(2026, 12, d, h).timestamp())
    hist = [{"media_type": "movie", "rating_key": "m1", "title": "Film 1", "date": ts(6), "percent_complete": 92},          # set færdig efter forslaget
            {"media_type": "movie", "rating_key": "m2", "title": "Film 2", "date": ts(6), "percent_complete": 30},          # kun startet
            {"media_type": "movie", "rating_key": "m5", "title": "Film 5", "date": ts(4), "percent_complete": 99},          # set FØR forslaget: tæller ikke
            {"media_type": "episode", "rating_key": "e1", "grandparent_rating_key": "s3", "grandparent_title": "Serie 3", "date": ts(6), "percent_complete": 95},
            {"media_type": "episode", "rating_key": "e2", "grandparent_rating_key": "s3", "grandparent_title": "Serie 3", "date": ts(7), "percent_complete": 90},
            {"media_type": "episode", "rating_key": "e1", "grandparent_rating_key": "s3", "grandparent_title": "Serie 3", "date": ts(8), "percent_complete": 100},   # samme afsnit igen
            {"media_type": "episode", "rating_key": "e9", "grandparent_rating_key": "s4", "grandparent_title": "Serie 4", "date": ts(6), "percent_complete": 88},
            {"media_type": "track", "rating_key": "x"}]
    kald = []
    monkeypatch.setitem(guide.D, "tautulli_enabled", lambda: True)
    monkeypatch.setitem(guide.D, "tautulli", lambda cmd, **p: kald.append((cmd, p["user_id"])) or {"data": hist})
    monkeypatch.setitem(guide.D, "rk_tmdb", lambda rk, kind, title: {"m1": 1, "m2": 2, "m5": 5, "s3": 3, "s4": 4}.get(str(rk)))
    NU["t"] = datetime.datetime(2026, 12, 9, 2, 0)
    assert guide.foelg_op() == 1 and kald == [("get_history", JESPER)]
    F = {(r["kind"], r["tmdb"]): r for r in main.kunder.rows("SELECT * FROM b_fulgt WHERE uid=?", (JESPER,))}
    assert F[("movie", 1)]["faerdig"] == 1 and F[("movie", 1)]["startet_at"].startswith("2026-12-06")
    assert F[("movie", 2)]["faerdig"] == 0 and F[("movie", 2)]["startet_at"] and F[("movie", 5)]["startet_at"] is None and F[("movie", 5)]["faerdig"] == 0
    assert F[("tv", 3)]["afsnit"] == 2 and F[("tv", 3)]["faerdig"] == 1 and F[("tv", 4)]["afsnit"] == 1 and F[("tv", 4)]["faerdig"] == 0
    s = guide.oversigt()["steder"][0]
    assert (s["vist"], s["startet"], s["faerdig"]) == (5, 4, 2)
    hist.clear()                                                                           # Tautulli glemmer: det, der er talt, bliver stående
    guide.foelg_op()
    assert guide.oversigt()["steder"][0]["faerdig"] == 2
    monkeypatch.setitem(guide.D, "tautulli", lambda cmd, **p: (_ for _ in ()).throw(RuntimeError("nede")))
    assert guide.foelg_op() == 0                                                           # Tautulli nede: ingen fejl, intet ændret
    monkeypatch.setitem(guide.D, "tautulli_enabled", lambda: False)
    assert guide.foelg_op() == 0
    guide.gem({"slukket": True})
    monkeypatch.setitem(guide.D, "tautulli_enabled", lambda: True)
    kald.clear()
    monkeypatch.setitem(guide.D, "tautulli", lambda cmd, **p: kald.append(1) or {"data": []})
    assert guide.foelg_op() == 0 and kald == []                                            # slukket: Tautulli spørges slet ikke


def test_gamle_linjer_laegges_sammen_og_slettes(g):
    _til()
    NU["t"] = datetime.datetime(2026, 3, 10, 12, 0)
    gl = guide.ny_liste(JESPER, "mere", [("movie", 1), ("movie", 2)])
    _post(g, "synlig", gl)
    _post(g, "aaben", gl, "movie", 1)
    main.kunder.run("INSERT INTO b_fulgt (uid, kind, tmdb, vist_at, startet_at, faerdig) VALUES (?,?,?,?,?,1)", (JESPER, "movie", 1, "2026-03-10T12:00:00", "2026-03-11T20:00:00"))
    NU["t"] = datetime.datetime(2026, 12, 5, 12, 0)
    ny = guide.ny_liste(JESPER, "mere", [("movie", 3)])
    _post(g, "synlig", ny)
    assert guide.ryd_op() == 1
    assert [r["id"] for r in main.kunder.rows("SELECT id FROM b_liste")] == [ny] and main.kunder.rows("SELECT COUNT(*) n FROM b_haendelse WHERE liste=?", (gl,))[0]["n"] == 0
    assert main.kunder.rows("SELECT COUNT(*) n FROM b_fulgt")[0]["n"] == 0
    s = main.kunder.rows("SELECT * FROM b_maal_sum")
    assert len(s) == 1 and (s[0]["maaned"], s[0]["sted"], s[0]["lister"], s[0]["vist"], s[0]["aabnet"], s[0]["startet"], s[0]["faerdig"]) == ("2026-03", "mere", 1, 2, 1, 1, 1)
    assert guide.ryd_op() == 0 and guide.oversigt()["gemt"][0]["maaned"] == "2026-03" and guide.oversigt()["steder"][0]["vist"] == 1


def test_for_mange_tryk_stoppes(g, monkeypatch):
    _til()
    L = guide.ny_liste(JESPER, "mere", [("movie", i) for i in range(1, 31)])
    monkeypatch.setattr(guide, "_rate_ok", lambda uid, n=3, secs=600, f=guide._rate_ok: f(uid, 3, secs))
    assert [_post(g, "aaben", L, "movie", i) for i in range(1, 6)] == [True, True, True, False, False]


def test_brugerfladen_har_guiden_og_maaling():
    js = open("app/static/js/buddy.js", encoding="utf-8").read()
    for s in ('["guiden", "I guiden"]', '["maaling", "Måling"]', "function buGuiden(", "function buMaaling(", "Sluk Buddy for alle", 'id="buBremse"', "/api/buddy/guide", "/api/buddy/maaling",
              "Buddy er slukket for alle konti, indtil du slår den til her", "ingen navne, og intet sendes til AI"):
        assert s in js, s
    assert "confirm(" in js[js.index("function buGuideBremse"):js.index("function buGuiden(")]
