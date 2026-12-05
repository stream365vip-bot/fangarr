"""3.20.0: motorversion 2 – lighed pr. gruppe (B), sjældne træk (C), nøgleordstillæg (D), Sammenlign og testrapporten. Ingen AI."""
import json

import pytest
from fastapi.testclient import TestClient

from app import main
from app.buddy import katalog, motor

A = {"b": False, "c": False, "d": False}
B = {"b": True, "c": False, "d": False}
BC = {"b": True, "c": True, "d": False}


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

    def mk(tmdb, title, kind="movie", ordene=(), stemmer=100, sprog="en", kendskab=0.9, ukendt=(), **v):
        ai = set(katalog.ai_keys(kind))
        tm = {p["key"]: 0 for p in katalog.PUNKTER if p["key"] not in ai}
        am = {k: 0 for k in ai}
        for k, x in v.items():
            assert k in am or k in tm, f"ukendt punkt: {k}"
            (am if k in ai else tm)[k] = x
        for k in ukendt:
            assert k in am, f"kun AI-punkter kan være ukendte: {k}"
            am[k] = None
        n["i"] += 1
        f = {"titel": title, "spilletid": 110, "noegleord": list(ordene), "stemmer": stemmer, "sprog": sprog}
        main.kunder.run("INSERT INTO b_title (kind, tmdb, title, year, i_plex, facts, tmdb_marks, ai_marks, kendskab, marked_at, status, created) VALUES (?,?,?,?,1,?,?,?,?,?,'fakta','x')",
                        (kind, tmdb, title, 2020, json.dumps(f), json.dumps(tm), json.dumps(am), kendskab, f"2026-12-05T00:{n['i'] // 60:02d}:{n['i'] % 60:02d}"))
    return mk


def _v(**v):
    keys = [k for k, _, _ in motor._punkter()]
    assert set(v) <= set(keys), set(v) - set(keys)
    return [v.get(k, 0) for k in keys]


def _fyld(m, antal=60, start=1000):
    """Almindelige titler, så sjældenhed giver mening: alle er dramaer i nutiden."""
    for i in range(antal):
        m(start + i, f"Fyld {i:02d}", drama=1, nutid=1, alvorlig=0.6, ordene=("almindeligt",), stemmer=1)


def test_lagene_c_og_d_kraever_b_og_tillaegget_holdes_i_ro(client):
    main.kv_set("buddy_motor", "{}")
    assert motor.MOTOR_VERSION == 2 and motor.indst()["lag"] == {"b": True, "c": True, "d": True, "tillaeg": 5.0}
    assert motor._lag({"b": False, "c": True, "d": True}) == {"b": False, "c": False, "d": False, "tillaeg": 5.0}
    assert motor._lag({"tillaeg": "7,5"})["tillaeg"] == 7.5 and motor._lag({"tillaeg": 999})["tillaeg"] == motor.TILLAEG_MAX and motor._lag({"tillaeg": "x"})["tillaeg"] == 5.0


def test_b_gruppevaegtene_er_faste_uanset_hvor_mange_punkter_der_er_i_spil():
    """Fejlen fra 3.19.0: i den samlede beregning kostede en manglende genre mindre, jo flere stemningspunkter titlerne delte."""
    W = motor.STD["vaegte"]
    w = motor._vaegt_pr_punkt(W)
    en, tre = dict(moerk=1), dict(moerk=1, alvorlig=1, roerende=1)
    tab_a, tab_b = [], []
    for stemning in (en, tre):
        kilde, uden_krig = _v(**stemning, krig=1, drama=1), _v(**stemning, drama=1)
        tab_a.append(1 - motor.lighed(kilde, uden_krig, w, "overlap")[0])
        tab_b.append(1 - motor.lighed_grupper(kilde, uden_krig, W)[0])
    assert tab_a[1] < tab_a[0] * 0.6                                          # A: tre fælles stemningspunkter overdøver den manglende genre
    assert tab_b[0] == pytest.approx(tab_b[1]) == pytest.approx(0.5 * 20 / 50)  # B: altid halvdelen af genrernes andel (stemning 30 + genrer 20)


def test_b_en_tom_gruppe_springes_over_og_ukendt_er_ikke_nul():
    W = motor.STD["vaegte"]
    a = _v(moerk=1, alvorlig=0.6)
    assert motor.lighed_grupper(a, a, W) == (pytest.approx(1), 1)             # kun stemning er i spil: hverken 0 % eller 100 % fra de tomme grupper
    assert motor.lighed_grupper(a, _v(feelgood=1), W)[0] == 0
    assert motor.lighed_grupper(_v(), _v(), W) == (0.0, 1)                    # intet at sammenligne på: ingen lighed, men fuld dækning
    keys = [k for k, _, _ in motor._punkter()]
    b = list(_v(moerk=1, alvorlig=0.6, krig=1))
    kilde = _v(moerk=1, alvorlig=0.6, krig=1)
    for i, (_, _, g) in enumerate(motor._punkter()):                         # hele genregruppen er ukendt hos b
        if g == "genrer":
            b[i] = None
    sim, daek = motor.lighed_grupper(kilde, b, W)
    assert sim == pytest.approx(1) and daek == pytest.approx(0.8)            # gruppen springes over (ikke 0), og dækningen falder med genrernes 20 af 100
    b2 = list(kilde)
    b2[keys.index("krig")] = None                                            # ét ukendt punkt tæller ikke som 0
    assert motor.lighed_grupper(kilde, b2, W)[0] == pytest.approx(1)


def test_b_og_c_krigsfilmen_slaar_det_historiske_drama(m):
    """Saving Private Ryan-fejlen i lille: samme stemning hos alle tre, men kun den ene er en krigsfilm."""
    _fyld(m)
    stem = dict(moerk=0.6, alvorlig=1, roerende=1)
    m(1, "Landgangen", **stem, krig=1, drama=1, historisk=1, historisk_tid=1)
    m(2, "Øen i Stillehavet", **{**stem, "roerende": 0.6}, krig=1, drama=1, historisk=1, historisk_tid=1)     # lidt mindre rørende, men en krigsfilm
    m(3, "Duellen", **stem, drama=1, historisk=1, historisk_tid=1)
    def gab(lag):
        r = {t["title"]: t["score"] for t in motor.ligner("movie", 1, "overlap", None, False, False, 10, lag)["titler"]}
        return r["Øen i Stillehavet"] - r["Duellen"]
    assert gab(A) < 0                                                         # 3.19.0: det historiske drama uden krig ligger øverst
    assert gab(B) > 0 and gab(BC) > gab(B)                                    # pr. gruppe vender det, og sjældenhed øger afstanden
    r = motor.ligner("movie", 1, "overlap", None, False, False, 10, BC)
    assert [t["title"] for t in r["titler"]][:2] == ["Øen i Stillehavet", "Duellen"] and r["lag"]["c"]


def test_c_kun_genrer_og_miljoe_og_inden_for_graenserne(m):
    _fyld(m)
    m(1, "Landgangen", krig=1, drama=1, historisk_tid=1)
    m(2, "Fronten", krig=1, drama=1, historisk_tid=1)
    motor.titler()
    P, sj, df = motor._punkter(), motor._C["sj"], motor._C["df"]
    keys = [k for k, _, _ in P]
    assert all(x == 1.0 for x, (_, _, g) in zip(sj, P) if g not in motor.SJ_GRUPPER)
    assert all(motor.SJ_MIN <= x <= motor.SJ_MAX for x in sj)
    assert sj[keys.index("krig")] > sj[keys.index("drama")] and sj[keys.index("historisk_tid")] > sj[keys.index("nutid")]
    assert df[keys.index("krig")] == 2 and df[keys.index("drama")] == 62
    a = motor.titler()[("movie", 1)]["v"]
    assert motor.lighed_grupper(a, a, motor.STD["vaegte"], sj)[0] == pytest.approx(1)   # gruppens vægt ændres ikke af sjældenheden


def test_d_noegleord_sjaeldne_taeller_almindelige_og_enlige_goer_ikke(m):
    _fyld(m)
    f = dict(alvorlig=1, krig=1, drama=1)
    m(1, "Landgangen", **f, ordene=("world war ii", "d-day", "1940s", "almindeligt", "kun her"))
    m(2, "Fronten", **f, ordene=("world war ii", "d-day", "1940s", "almindeligt"))
    m(3, "Ridderen", **f, ordene=("normandy", "almindeligt"))
    m(4, "Kysten", **f, ordene=("normandy",))
    m(5, "Uden ord", **f)
    T = motor.titler()
    V = motor._C["ordv"]
    assert "almindeligt" not in V and "kun her" not in V                     # på over 5 % af titlerne, eller kun på én
    assert set(V) == {"world war ii", "d-day", "1940s", "normandy"} and all(0 < x <= 1 for x in V.values())
    k = T[("movie", 1)]
    t3, o3 = motor.ord_tillaeg(k, T[("movie", 2)], 10)
    assert o3[:3] == sorted(o3[:3]) and set(o3) == {"world war ii", "d-day", "1940s"} and t3 == pytest.approx(0.10)   # tre fælles ord: fuldt tillæg
    assert motor.ord_tillaeg(k, T[("movie", 3)], 10) == (0, []) and motor.ord_tillaeg(k, T[("movie", 5)], 10) == (0, [])
    t1, o1 = motor.ord_tillaeg(T[("movie", 3)], T[("movie", 4)], 10)
    assert o1 == ["normandy"] and 0.02 <= t1 <= 0.04 + 1e-9                         # ét fælles ord giver højst 0,4 af tillægget


def test_d_sorterer_kun_om_haever_kun_og_straffer_ikke_titler_uden_ord(m):
    _fyld(m)
    f = dict(alvorlig=1, krig=1, drama=1, historisk_tid=1)
    m(1, "Landgangen", **f, ordene=("world war ii", "d-day", "1940s"))
    m(2, "Fronten", **f, natur=0.3, ordene=("world war ii", "d-day", "1940s"))      # lidt længere væk, men samme krig
    m(3, "Tvillingen", **f)                                                           # helt ens, men uden nøgleord
    m(4, "Borgerkrigen", **f, natur=0.3, ordene=("civil war", "1860s"))
    m(5, "Sydstaterne", **f, storby=0.6, ordene=("civil war", "1860s"))
    uden = {t["title"]: t for t in motor.ligner("movie", 1, lag=BC)["titler"]}
    med = motor.ligner("movie", 1, lag={"b": True, "c": True, "d": True, "tillaeg": 10})
    M = {t["title"]: t for t in med["titler"]}
    assert uden["Tvillingen"]["score"] == M["Tvillingen"]["score"] == 100 and M["Tvillingen"]["tillaeg"] == 0 and M["Tvillingen"]["har_ord"] is False
    assert M["Fronten"]["tillaeg"] == 10 and M["Fronten"]["ord"] == ["1940s", "d-day", "world war ii"] and M["Fronten"]["score"] > uden["Fronten"]["score"]
    assert all(M[n]["score"] >= uden[n]["score"] for n in uden)               # tillægget kan kun hæve
    assert uden["Fronten"]["score"] == uden["Borgerkrigen"]["score"] and M["Fronten"]["score"] > M["Borgerkrigen"]["score"]   # samme krig skiller de to
    assert M["Borgerkrigen"]["tillaeg"] == 0 and med["kilde"]["ord"] == 3
    nul = motor.ligner("movie", 1, lag={"b": True, "c": True, "d": True, "tillaeg": 0})
    assert [t["score"] for t in nul["titler"]] == [t["score"] for t in motor.ligner("movie", 1, lag=BC)["titler"]]


def test_d_henter_ingen_nye_kandidater_ind(m, monkeypatch):
    _fyld(m, 10)
    f = dict(alvorlig=1, krig=1, drama=1)
    m(1, "Landgangen", **f, ordene=("world war ii", "d-day", "1940s"))
    m(2, "Tæt på", **f)
    m(3, "Langt fra", feelgood=1, komedie=1, ordene=("world war ii", "d-day", "1940s"))
    m(4, "Også langt fra", feelgood=1, komedie=1, ordene=("world war ii", "d-day", "1940s"))
    monkeypatch.setattr(motor, "KAND", 1)                                     # kun den bedste kandidat må få tillæg
    r = motor.ligner("movie", 1, lag={"b": True, "c": True, "d": True, "tillaeg": 20})
    assert r["titler"][0]["title"] == "Tæt på" and all(t["tillaeg"] == 0 for t in r["titler"])


def test_sammenlign_viser_de_fire_udgaver_og_flytningerne(m, client):
    _fyld(m)
    stem = dict(moerk=0.6, alvorlig=1, roerende=1)
    m(1, "Landgangen", **stem, krig=1, drama=1, historisk=1, historisk_tid=1, ordene=("world war ii", "d-day"))
    m(2, "Øen i Stillehavet", **{**stem, "roerende": 0.6}, krig=1, drama=1, historisk=1, historisk_tid=1, ordene=("world war ii", "d-day"))
    m(3, "Duellen", **stem, drama=1, historisk=1, historisk_tid=1)
    r = client.post("/api/buddy/sammenlign/movie/1", json={"lag": {"tillaeg": 10}}).json()
    assert [u["key"] for u in r["udgaver"]] == ["A", "B", "BC", "BCD"] and r["tillaeg"] == 10 and r["kilde"]["sjaelden"]["navn"] == "Krig"
    top = {u["key"]: [t["title"] for t in u["titler"]][:2] for u in r["udgaver"]}
    assert top["A"] == ["Duellen", "Øen i Stillehavet"] and top["B"] == top["BCD"] == ["Øen i Stillehavet", "Duellen"]
    assert all(t["flyt"] is None for t in r["udgaver"][0]["titler"])
    b = {t["title"]: t["flyt"] for t in r["udgaver"][1]["titler"]}
    assert b["Øen i Stillehavet"] == 1 and b["Duellen"] == -1
    assert r["udgaver"][3]["titler"][0]["ord"] == ["d-day", "world war ii"] and r["udgaver"][2]["titler"][0]["ord"] == []
    assert client.post("/api/buddy/sammenlign/movie/999999", json={}).status_code == 404


def test_lagene_gemmes_som_standard_og_bruges_af_ligner(m, client):
    _fyld(m, 5)
    m(1, "Landgangen", alvorlig=1, krig=1)
    m(2, "Fronten", alvorlig=1, krig=1)
    d = client.get("/api/buddy/motor").json()
    assert d["version"] == 2 and d["standard"]["lag"]["b"] is True and d["start"]["lag"] == {"b": True, "c": True, "d": True, "tillaeg": 5.0} and d["tillaeg_max"] == 20
    s = client.post("/api/buddy/motor", json={"metode": "overlap", "vaegte": {"genrer": 40}, "lag": {"b": True, "c": False, "d": True, "tillaeg": 8}}).json()
    assert s["lag"] == {"b": True, "c": False, "d": True, "tillaeg": 8.0} and s["vaegte"]["genrer"] == 40 and s["valgt"] is True
    assert json.loads(main.kv_get("buddy_motor"))["version"] == 2
    r = client.post("/api/buddy/ligner/movie/1", json={}).json()
    assert r["lag"] == s["lag"] and client.post("/api/buddy/ligner/movie/1", json={"lag": {"b": False}}).json()["lag"]["d"] is False


def test_testsaettet_er_bredt_og_rapporten_kan_laeses_uden_fangarr(m, client):
    _fyld(m)
    m(1, "Landgangen", alvorlig=1, krig=1, drama=1, stemmer=9000, ordene=("world war ii", "d-day"))
    m(2, "Fronten", alvorlig=1, krig=1, drama=1, stemmer=8000, ordene=("world war ii", "d-day"))
    m(3, "Skyttegraven", alvorlig=1, krig=1, drama=1, stemmer=10, ordene=("world war ii",))
    m(4, "Grin igen", feelgood=1, komedie=1, stemmer=7000)
    m(5, "Byens vagt", "tv", spaending=1, krimi=1, stemmer=6000)
    m(6, "Havnen", moerk=1, krimi=1, nordisk=1, sprog="da", stemmer=500, ordene=("copenhagen", "d-day"))
    m(7, "Fjorden", moerk=1, krimi=1, nordisk=1, sprog="no", stemmer=400)
    m(8, "Ukendt film", alvorlig=1, krig=1, stemmer=99999, kendskab=0.1)
    m(9, "Ekstra film", feelgood=0.6, stemmer=1)
    m(10, "Storbymord", spaending=1, krimi=1, storby=1, stemmer=6500)
    S = motor.testsaet()
    navne = [(t["title"], h) for t, h in S]
    assert ("Landgangen", "Krig") in navne and ("Fronten", "Krig") in navne and ("Skyttegraven", "Krig") not in navne   # de to mest kendte pr. genre, sjældne genrer først
    assert ("Grin igen", "Komedie") in navne and ("Byens vagt", "serie · Krimi") in navne
    assert ("Havnen", "Krimi") in navne and ("Fjorden", "nordisk uden nøgleord") in navne and "Ukendt film" not in [n for n, _ in navne]
    assert len(navne) == len(set(n for n, _ in navne)) and navne == [(t["title"], h) for t, h in motor.testsaet()]              # ingen dubletter, samme rækkefølge
    d = client.post("/api/buddy/motor/rapport", json={"ekstra": "ekstra film\nFindes ikke"}).json()
    t = d["tekst"]
    assert d["ukendt"] == ["findes ikke"] and d["titler"] == len(navne) + 1 and "Ikke fundet i kataloget" in t and "findes ikke" in t
    assert t.startswith("BUDDY – TESTRAPPORT FOR MOTOREN") and "Fangarr " + main.VERSION + " · motorversion 2" in t and "== 1. Ekstra film (2020) · film · udvalgt som: valgt af Jesper" in t
    for navn in ("A      ", "B      ", "B+C    ", "B+C+D5 ", "B+C+D10"):
        assert f"   {navn}: " in t
    assert "sjældneste genre: Krig (4 titler) · nøgleord: d-day, world war ii" in t and "genre/ord/uden: A " in t and "SAMLET over %d titler" % d["titler"] in t
    L = t.split("\n")
    i = [n for n, x in enumerate(L) if x.startswith("== ") and "Fronten (2020)" in x][0]
    linje = [x for x in L[i:] if x.startswith("   B+C+D10: ")][0]
    assert linje.startswith("   B+C+D10: Landgangen (2020) 100")                    # samme krig og samme nøgleord først


def test_brugerfladen_har_lagene_sammenlign_og_rapporten():
    js = open("app/static/js/buddy.js", encoding="utf-8").read()
    for s in ('id="buLagB"', 'id="buLagC"', 'id="buLagD"', 'id="buLagTillaeg"', 'id="buRapEkstra"', "function buSammenlign(", "function buRapport(", "function buRapKopi(",
              "/api/buddy/sammenlign/", "/api/buddy/motor/rapport", "aldrig for kunderne", "Sammenlign de fire udgaver", "Lav testrapport"):
        assert s in js, s
