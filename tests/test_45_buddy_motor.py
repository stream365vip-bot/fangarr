"""3.19.0: Buddys motor (trin A) – lighed mellem titler med fire regnemetoder, krav, forklaring og "Ligner" i Fangarr. Ingen AI."""
import json

import pytest
from fastapi.testclient import TestClient

from app import main
from app.buddy import katalog, motor


@pytest.fixture()
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture()
def m(client):
    main.kunder.run("DELETE FROM b_title")
    main.kv_set("buddy_motor", "{}")
    motor._C["stempel"] = None
    n = {"i": 0}

    def mk(tmdb, title, kind="movie", kendskab=0.9, maerket=True, spilletid=110, status="", **v):
        """Læg en titel i kataloget. v = værdier på punkter; alt andet er 0. Punkter, AI'en mærker, lægges i ai_marks."""
        ai = set(katalog.ai_keys(kind))
        tm = {p["key"]: 0 for p in katalog.PUNKTER if p["key"] not in ai}
        am = {k: 0 for k in ai}
        for k, x in v.items():
            assert k in am or k in tm, f"ukendt punkt: {k}"
            (am if k in ai else tm)[k] = x
        n["i"] += 1
        f = {"titel": title, "spilletid": spilletid, "serie_status": status}
        main.kunder.run("INSERT INTO b_title (kind, tmdb, title, year, i_plex, facts, tmdb_marks, ai_marks, kendskab, marked_at, status, created) VALUES (?,?,?,?,1,?,?,?,?,?,'fakta','x')",
                        (kind, tmdb, title, 2020, json.dumps(f), json.dumps(tm), json.dumps(am) if maerket else None, kendskab if maerket else None, f"2026-12-05T00:00:{n['i']:02d}" if maerket else None))
    return mk


def _w():
    return motor._vaegt_pr_punkt(motor.STD["vaegte"])


def _v(**v):
    keys = [k for k, _, _ in motor._punkter()]
    assert set(v) <= set(keys), set(v) - set(keys)
    return [v.get(k, 0) for k in keys]


def test_vaegten_deles_ligeligt_i_hver_gruppe_og_graenser_er_ikke_med():
    P, w = motor._punkter(), _w()
    keys = [k for k, _, _ in P]
    assert not {"vold", "uhygge", "tung", "sex", "sprog", "film", "serie"} & set(keys) and "familievenlig" in keys and len(keys) == 53
    sum_g = {}
    for (_, _, g), x in zip(P, w):
        sum_g[g] = sum_g.get(g, 0) + x
    assert {g: round(x, 6) for g, x in sum_g.items()} == {"stemning": 30, "tempo": 30, "genrer": 20, "miljo": 15, "form": 5}
    assert dict(zip(keys, [g for _, _, g in P]))["familievenlig"] == "stemning"
    assert w[keys.index("moerk")] > w[keys.index("komedie")]                # 30/9 pr. stemningspunkt mod 20/18 pr. genre


def test_de_fire_metoder_opfoerer_sig_forskelligt():
    w = _w()
    a, b = _v(moerk=1), _v(feelgood=1)                                       # intet til fælles ud over en masse nuller
    assert motor.lighed(a, b, w, "afstand")[0] > 0.9                         # fælles nuller giver kunstigt høj lighed
    for metode in ("afstand_uden_nul", "overlap", "faelles"):
        assert motor.lighed(a, b, w, metode)[0] == 0
    for metode in ("afstand", "afstand_uden_nul", "overlap", "faelles"):
        assert motor.lighed(a, a, w, metode) == (pytest.approx(1), 1)
    svag = _v(moerk=0.3)                                                     # samme træk, men meget svagere
    assert motor.lighed(a, svag, w, "overlap")[0] == pytest.approx(0.3) and motor.lighed(a, svag, w, "afstand_uden_nul")[0] == pytest.approx(0.3)
    assert motor.lighed(a, svag, w, "faelles")[0] == pytest.approx(1)        # cosinus ser ikke forskel på styrken


def test_ved_ikke_springes_over_og_giver_lavere_daekning():
    w = _w()
    a = _v(moerk=1, langsom=1)
    b = _v(moerk=1, langsom=1)
    keys = [k for k, _, _ in motor._punkter()]
    for k in keys:
        if motor._punkter()[keys.index(k)][2] == "tempo":
            b[keys.index(k)] = None                                          # hele gruppen Tempo er "ved ikke" hos b
    sim, daek = motor.lighed(a, b, w, "overlap")
    assert sim == pytest.approx(1) and daek == pytest.approx(0.7)            # ligner på det, der kan sammenlignes – men kun 70 % af vægten
    assert motor.lighed(a, [None] * len(a), w, "overlap") == (0.0, 0.0)


def test_ligner_rangerer_og_forklarer(m, client):
    m(1, "Kold havn", moerk=1, langsom=1, nordisk=1, krimi=1, karakter=0.6)
    m(2, "Vinterfjord", moerk=1, langsom=1, nordisk=1, krimi=1, karakter=0.3)
    m(3, "Sort sommer", moerk=1, nordisk=1, komedie=1, satire=0.6)
    m(4, "Sol og is", feelgood=1, let=1, familie=1, familievenlig=1)
    r = motor.ligner("movie", 1)
    assert [t["title"] for t in r["titler"]] == ["Vinterfjord", "Sort sommer", "Sol og is"] and r["sammenlignet"] == 3
    v = r["titler"][0]
    assert v["score"] > 80 and v["daekning"] == 100 and [x["navn"] for x in v["faelles"]] == ["Mørk/dyster", "Langsomt/fordybende", "Nordisk"]
    assert v["faelles"][0] == {"navn": "Mørk/dyster", "a": 1, "b": 1} and v["forskel"] == []
    sidste = r["titler"][-1]
    assert sidste["score"] == 0 and sidste["faelles"] == [] and sidste["forskel"][0]["navn"]
    d = client.post("/api/buddy/ligner/movie/1", json={"metode": "afstand", "lag": {"b": False}}).json()
    assert d["metode"] == "afstand" and d["titler"][-1]["score"] > 50          # referencemetoden lader fælles nuller tælle
    assert client.post("/api/buddy/ligner/movie/999", json={}).status_code == 404


def test_graenser_taeller_ikke_i_ligheden(m):
    m(1, "A", moerk=1, vold=1, sex=1)
    m(2, "B", moerk=1, vold=0)
    assert motor.ligner("movie", 1)["titler"][0]["score"] == 100


def test_krav_film_serie_lavt_kendskab_og_umaerkede(m):
    m(1, "Kilden", moerk=1)
    m(2, "Serien", kind="tv", moerk=1)
    m(3, "Ukendt", kendskab=0.2, moerk=1)
    m(4, "Ikke mærket", maerket=False)
    t = lambda **k: [x["title"] for x in motor.ligner("movie", 1, **k)["titler"]]
    assert t() == []                                                         # serien er en anden type, og de to andre er udelukket
    assert t(begge=True) == ["Serien"] and t(lavt=True) == ["Ukendt"]
    r = motor.ligner("movie", 4)                                             # en umærket titel sammenlignes på det, TMDB ved
    assert r["kilde"]["maerket"] is False and {x["title"] for x in r["titler"]} == {"Kilden"}


def test_krav_ok_til_de_kommende_indgange(m):
    m(1, "Kort film", spilletid=85, vold=0.6)
    m(2, "Afsluttet", kind="tv", spilletid=45, status="Ended")
    m(3, "Kører", kind="tv", spilletid=45, status="Returning Series")
    T = motor.titler()
    f, a, k = T[("movie", 1)], T[("tv", 2)], T[("tv", 3)]
    assert motor.krav_ok(f, {"kind": "movie", "max_min": 105}) and not motor.krav_ok(f, {"kind": "tv"}) and not motor.krav_ok(f, {"max_min": 60})
    assert not motor.krav_ok(f, {"spaer": ["vold"]}) and motor.krav_ok(f, {"spaer": ["sex"]}) and not motor.krav_ok(f, {"udeluk": {("movie", 1)}})
    assert motor.krav_ok(a, {"afsluttet": True}) and not motor.krav_ok(k, {"afsluttet": True}) and motor.krav_ok(f, {"afsluttet": True})
    assert motor.krav_ok(f, None)


def test_standard_gemmes_og_nye_maerker_laeses_ind(m, client):
    d = client.get("/api/buddy/motor").json()
    assert [x["key"] for x in d["metoder"]] == ["overlap", "afstand_uden_nul", "faelles", "afstand"] and d["standard"]["valgt"] is False
    assert d["standard"]["vaegte"] == {"stemning": 30, "tempo": 30, "genrer": 20, "miljo": 15, "form": 5} and d["punkter"] == 53
    assert client.post("/api/buddy/motor", json={"metode": "gæt"}).status_code == 400
    s = client.post("/api/buddy/motor", json={"metode": "faelles", "vaegte": {"genrer": "40", "form": 0, "ukendt": 9}}).json()
    assert s["metode"] == "faelles" and s["valgt"] is True and s["vaegte"]["genrer"] == 40 and s["vaegte"]["form"] == 0 and s["vaegte"]["stemning"] == 30
    m(1, "A", moerk=1)
    m(2, "B", feelgood=1)
    assert motor.ligner("movie", 1)["metode"] == "faelles" and motor.ligner("movie", 1)["titler"][0]["score"] == 0
    am = {k: 0 for k in katalog.ai_keys("movie")}
    am["moerk"] = 1
    main.kunder.run("UPDATE b_title SET ai_marks=?, marked_at='2026-12-06T00:00:00' WHERE tmdb=2", (json.dumps(am),))
    assert motor.ligner("movie", 1)["titler"][0]["score"] == 100             # mærket om: motoren læser titlerne ind igen
