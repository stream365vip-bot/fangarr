"""3.24.0, trin B1b: "Mere som denne" og "Fortsæt filmserien" på titelkortet i guiden. Alle titler og konti er opdigtede."""
import json
import pathlib
import sys

import pytest
from fastapi.testclient import TestClient

from app import kob, main
from app.buddy import guide, katalog, mere, motor

TOKEN = "t" * 40
H = {"X-Nyt-Token": TOKEN}
JESPER, KUNDE = 9001, 9002


@pytest.fixture()
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture()
def m(client, monkeypatch):
    for t in ("b_title", "b_ord", "b_liste", "b_haendelse", "b_fulgt", "b_plakat"):
        main.kunder.run(f"DELETE FROM {t}")
    for k in ("buddy_motor", "buddy_guide", "buddy_mere"):
        main.kv_set(k, "{}")
    motor._C["stempel"] = None
    mere._C.update(stempel=None, svar={})
    guide._rate.clear()
    monkeypatch.setattr(kob, "TOKEN", TOKEN)
    monkeypatch.setitem(mere.D, "tmdb", lambda path, **p: {"posterPath": "/p%s.jpg" % path.rsplit("/", 1)[1]})
    monkeypatch.setitem(mere.D, "set_af", lambda uid: set())
    guide.gem({"konti": {str(JESPER): {"on": True, "test": False, "navn": "Jesper"}}})
    n = {"i": 0}

    def mk(tmdb, title, kind="movie", stemmer=1000, bed=7.0, samling=0, dato="2020-01-01", titel_da="", kendskab=0.9, sprog="en", **v):
        aik = set(katalog.ai_keys(kind))
        tm = {p["key"]: 0 for p in katalog.PUNKTER if p["key"] not in aik}
        am = {k: 0 for k in aik}
        for k, x in v.items():
            assert k in am or k in tm, f"ukendt punkt: {k}"
            (am if k in aik else tm)[k] = x
        n["i"] += 1
        f = {"titel": titel_da or title, "original": title, "spilletid": 110, "noegleord": [], "stemmer": stemmer, "bedoemmelse": bed, "sprog": sprog, "dato": dato}
        if kind == "movie":
            f["samling"] = {"id": samling, "navn": "Opdigtet-samlingen"} if samling else None
        main.kunder.run("INSERT INTO b_title (kind, tmdb, title, year, i_plex, facts, tmdb_marks, ai_marks, kendskab, marked_at, status, created) VALUES (?,?,?,?,1,?,?,?,?,?,'fakta','x')",
                        (kind, tmdb, title, int(dato[:4]), json.dumps(f), json.dumps(tm), json.dumps(am), kendskab, f"2026-12-05T00:{n['i'] // 60:02d}:{n['i'] % 60:02d}"))
    return mk


def _b(c, tmdb, kind="movie", uid=JESPER):
    return c.post("/api/konto/find/buddy", json={"uid": uid, "type": kind, "id": tmdb}, headers=H).json()


F = dict(moerk=1, alvorlig=1, krimi=1, nordisk=1, langsom=1)


def test_ordene_er_almindeligt_dansk_uden_tal():
    for g in mere.ORD:
        assert g in {p["key"] for p in katalog.PUNKTER}, g
    for tekst in mere.ORD.values():
        assert not any(ch.isdigit() for ch in tekst) and "/" not in tekst
    assert "familie" not in mere.ORD                                             # et skøn, ikke en aldersgrænse – nævnes ikke før trin C
    assert mere.samlingsnavn("Harry Potter (Samling)") == "Harry Potter" and mere.samlingsnavn("The Matrix Collection") == "The Matrix"
    assert mere.samlingsnavn("Opdigtet-samlingen") == "Opdigtet" and mere.samlingsnavn(None) == "" and mere.samlingsnavn("Samling") == "Samling"


def test_det_faelles_staar_over_raekken_og_kortet_siger_det_saerlige(m):
    for i in range(30, 60):
        m(i, f"Drama {i}", drama=1, nutid=1)
    m(1, "Kilde", fantasy=1, drama=1, britisk=1, moerk=0.8)
    m(2, "A", fantasy=1, drama=1, britisk=1, komedie=1, romantisk=0.9)
    m(3, "B", fantasy=1, drama=1, britisk=1, visuel=1)
    m(4, "C", fantasy=1, drama=1, britisk=1, moerk=1, familie=1)
    m(5, "D", fantasy=1, drama=1, britisk=0.3)
    T = motor.titler()
    faelles, linjer = mere.tekster(T[("movie", 1)], [T[("movie", i)] for i in (2, 3, 4, 5)])
    assert faelles == "fantasy, drama, britisk miljø"                              # den sjældneste genre først; mørk stemning har kun én af fire
    assert linjer == ["Med humor og romantisk tone.", "Med store billeder.", "Med mørk stemning.", ""]      # familie nævnes ikke; D har intet særligt
    assert not any(o in " ".join(linjer).lower() for o in ("mere ", "mindre ", "mørkere", "roligere"))      # aldrig en sammenligning


def test_samme_linje_staar_hoejst_to_gange_i_en_raekke(m):
    m(1, "Kilde", krimi=1, nordisk=1)
    for i in range(2, 6):
        m(i, f"Varm {i}", krimi=1, nordisk=1, feelgood=1)
    for i in range(6, 12):
        m(i, f"Krimi {i}", krimi=1, nordisk=1)
    T = motor.titler()
    faelles, linjer = mere.tekster(T[("movie", 1)], [T[("movie", i)] for i in range(2, 12)])
    assert faelles == "krimi, nordisk miljø" and linjer.count("Med varm stemning.") == 2 and linjer.count("") == 8
    assert mere.tekster(T[("movie", 1)], []) == ("", [])


def test_miljoe_naevnes_kun_naar_sproget_passer_og_humor_kun_en_gang(m, client):
    m(1, "Kilde", komedie=1, satire=1, drama=1)
    m(2, "Argentinsk", komedie=1, satire=1, drama=1, britisk=1, thriller=1, sprog="es")        # AI'en tog fejl: britisk miljø på en spansksproget film
    m(3, "Engelsk", komedie=1, satire=1, drama=1, britisk=1)
    m(4, "Dansk", komedie=1, satire=1, drama=1, nordisk=1, sprog="da")
    m(5, "Koreansk", komedie=1, satire=1, drama=1, nordisk=1, sprog="ko")
    m(6, "Ukendt sprog", komedie=1, satire=1, drama=1, britisk=1, visuel=1, sprog="")
    T = motor.titler()
    faelles, linjer = mere.tekster(T[("movie", 1)], [T[("movie", i)] for i in (2, 3, 4, 5, 6)])
    assert faelles == "drama, tør humor"                                            # ikke "humor, drama, tør humor"
    assert linjer == ["Med thriller.", "Med britisk miljø.", "Med nordisk miljø.", "", "Med store billeder og britisk miljø."]
    assert {"ga", "cy", "gd"} <= mere.MILJOE_SPROG["britisk"] and {"se", "fo", "kl"} <= mere.MILJOE_SPROG["nordisk"]      # irsk og samisk er rigtige mærker
    u = mere.miljoe_uden_sprog()
    assert (u["antal"], u["af"]) == (2, 5) and [(t["title"], t["maerke"], t["sprog"]) for t in u["titler"]] == [("Argentinsk", "britisk miljø", "es"), ("Koreansk", "nordisk miljø", "ko")]
    g = client.get("/api/buddy/guide").json()["mere"]["miljoe"]
    assert g["antal"] == 2 and "g.mere.miljoe.antal" in open("app/static/js/buddy.js", encoding="utf-8").read()


def test_laeselig_titel():
    assert mere.laeselig("Jagten", {}) == "Jagten" and mere.laeselig("올드보이", {"titel": "Oldboy", "original": "올드보이"}) == "Oldboy"
    assert mere.laeselig("기생충", {"titel": "기생충", "original": "Parasite"}) == "Parasite" and mere.laeselig("葉問3", {"titel": "", "original": "葉問3"}) is None
    assert mere.laeselig("Ærø", {}) == "Ærø" and mere.laeselig("", {}) is None


def test_en_konto_uden_buddy_faar_intet_og_intet_regnes(m, monkeypatch):
    m(1, "Kilde", **F)
    for i in range(2, 8):
        m(i, f"Krimi {i}", **F)
    kald = []
    monkeypatch.setattr(mere, "beregn", lambda k, t: kald.append(1))
    with TestClient(main.app) as c:
        assert _b(c, 1, uid=KUNDE) == {"on": False} and kald == [] and main.kunder.rows("SELECT COUNT(*) n FROM b_liste")[0]["n"] == 0
        assert c.post("/api/konto/find/buddy", json={"uid": JESPER, "type": "movie", "id": 1}).status_code == 404        # uden guidens nøgle
        guide.gem({"slukket": True})
        assert _b(c, 1) == {"on": False} and kald == []


def test_mere_som_denne_med_grund_plakat_og_liste_til_maalingen(m, client):
    m(1, "Kilde", **F)
    for i in range(2, 9):
        m(i, f"Krimi {i}", **F)
    m(20, "Komedien", komedie=1, feelgood=1)
    d = _b(client, 1)
    assert d["on"] is True and d["test"] is False and "serie" not in d
    it = d["mere"]["items"]
    assert len(it) == 7 and {x["title"] for x in it} == {f"Krimi {i}" for i in range(2, 9)}                          # komedien ligner ikke nok
    x = it[0]
    assert set(x) == {"type", "id", "title", "year", "grund", "poster", "set"} and x["poster"] == "https://image.tmdb.org/t/p/w185/p%d.jpg" % x["id"]
    assert x["grund"] == "" and x["year"] == 2020 and x["set"] is False                                              # alle ligner hinanden: intet særligt at sige
    assert d["mere"]["faelles"] == "krimi, mørk stemning, alvor"
    L = main.kunder.rows("SELECT * FROM b_liste WHERE id=?", (d["mere"]["liste"],))[0]
    assert (L["uid"], L["sted"], L["anker_kind"], L["anker_tmdb"], L["motor"]) == (JESPER, "mere", "movie", 1, motor.MOTOR_VERSION) and L["synlig_at"] is None
    assert json.loads(L["titler"]) == [[x["type"], x["id"]] for x in it]
    for felt in ("score", "lighed", "hvorfor", "ord", "kendskab"):
        assert felt not in json.dumps(d)                                                                           # ingen tal eller mærker til en almindelig konto
    assert _b(client, 999) == {"on": True, "test": False} and _b(client, "x") == {"on": True} and _b(client, 1, kind="bog") == {"on": True}
    h = lambda hvad, **b: client.post("/api/konto/find/buddyh", json={"uid": JESPER, "liste": d["mere"]["liste"], "hvad": hvad, **b}, headers=H).json()["ok"]
    assert h("synlig") and h("aaben", type="movie", id=x["id"]) and h("liste", type="movie", id=x["id"]) and not h("aaben", type="movie", id=999)
    assert guide.oversigt()["steder"][0]["aabnet"] == 1 and guide.oversigt()["steder"][0]["liste"] == 1


def test_under_tre_gode_forslag_giver_ingen_raekke(m, client):
    m(1, "Kilde", **F)
    m(2, "Krimi A", **F)
    m(3, "Krimi B", **F)
    for i in range(10, 20):
        m(i, f"Komedie {i}", komedie=1, feelgood=1)
    assert "mere" not in _b(client, 1)
    m(4, "Krimi C", **F)
    motor._C["stempel"] = None
    assert len(_b(client, 1)["mere"]["items"]) == 3                                                                  # kataloget ændret: regnes om


def test_svage_film_faar_en_lille_straf_men_aldrig_titler_med_faa_stemmer(m, client):
    m(1, "Kilde", **F)
    m(2, "God krimi", **F, bed=7.4)
    m(3, "Svag krimi", **F, bed=4.8, stemmer=5000)
    m(4, "Dansk med få stemmer", **F, bed=4.8, stemmer=40)
    m(5, "Uden bedømmelse", **F, bed=None, stemmer=0)
    m(6, "Lige over", **F, bed=5.5)
    it = [x["title"] for x in _b(client, 1)["mere"]["items"]]
    assert it[-1] == "Svag krimi" and set(it[:4]) == {"God krimi", "Dansk med få stemmer", "Uden bedømmelse", "Lige over"}
    d = client.post("/api/buddy/guide", json={"mere": {"straf": False}}).json()
    assert {k: v for k, v in d["mere"].items() if k != "miljoe"} == {"straf": False, "min_lighed": 55, "min_antal": 3, "straf_point": 4, "straf_bed": 5.5, "straf_stemmer": 100}
    assert [x["title"] for x in _b(client, 1)["mere"]["items"]] == sorted(it)                                         # uden straf: alle står lige, alfabetisk


def test_fortsaet_filmserien_er_den_naeste_film_og_staar_ikke_i_mere_som_denne(m, client):
    m(1, "Sagaen", **F, samling=7, dato="2001-05-01")
    m(2, "Sagaen 2", **F, samling=7, dato="2003-05-01")
    m(3, "Sagaen 3", **F, samling=7, dato="2005-05-01")
    m(4, "Sagaen: Begyndelsen", **F, samling=7, dato="1999-05-01")
    for i in range(10, 15):
        m(i, f"Krimi {i}", **F)
    d = _b(client, 1)
    assert d["serie"]["title"] == "Sagaen 2" and d["serie"]["navn"] == "Opdigtet" and d["serie"]["poster"].endswith("/p2.jpg") and d["serie"]["liste"] > 0
    assert not any("Sagaen" in x["title"] for x in d["mere"]["items"]) and len(d["mere"]["items"]) == 5
    assert main.kunder.rows("SELECT sted, titler FROM b_liste WHERE id=?", (d["serie"]["liste"],))[0] == {"sted": "serie", "titler": "[[\"movie\", 2]]"}
    assert _b(client, 2)["serie"]["title"] == "Sagaen 3" and "serie" not in _b(client, 3)                              # den sidste film har ingen næste
    assert _b(client, 4)["serie"]["title"] == "Sagaen" and mere.naeste_film("tv", 1) is None
    main.kunder.run("UPDATE b_title SET i_plex=0 WHERE tmdb=2")
    motor._C["stempel"] = None
    main.kunder.run("UPDATE b_title SET marked_at='2026-12-06T00:00:00' WHERE tmdb=1")
    assert _b(client, 1)["serie"]["title"] == "Sagaen 3"                                                              # toeren er ikke i Plex: næste, der kan ses


def test_afviste_vises_ikke_igen_sete_staar_sidst_og_ulaeselige_udelades(m, client, monkeypatch):
    m(1, "Kilde", **F)
    for i in range(2, 8):
        m(i, f"Krimi {i}", **F)
    m(8, "올드보이", **F, titel_da="Oldboy")
    m(9, "葉問3", **F, titel_da="葉問3")
    d = _b(client, 1)
    titler = [x["title"] for x in d["mere"]["items"]]
    assert "Oldboy" in titler and not any("葉" in t for t in titler) and len(titler) == 7
    foerste = d["mere"]["items"][0]
    assert client.post("/api/konto/find/buddyh", json={"uid": JESPER, "liste": d["mere"]["liste"], "hvad": "afvis", "type": "movie", "id": foerste["id"]}, headers=H).json()["ok"]
    monkeypatch.setitem(mere.D, "set_af", lambda uid: {("movie", d["mere"]["items"][1]["id"])})
    d2 = _b(client, 1)["mere"]["items"]
    assert foerste["id"] not in [x["id"] for x in d2] and len(d2) == 6 and d2[-1]["id"] == d["mere"]["items"][1]["id"] and d2[-1]["set"] is True and not d2[0]["set"]
    monkeypatch.setitem(mere.D, "set_af", lambda uid: (_ for _ in ()).throw(RuntimeError("Tautulli nede")))
    assert len(_b(client, 1)["mere"]["items"]) == 6                                                                   # Tautulli nede: rækken vises stadig


def test_hvorfor_fik_jeg_den_kun_med_testvaerktoejer(m, client):
    m(1, "Kilde", **F)
    for i in range(2, 6):
        m(i, f"Krimi {i}", **F, bed=4.0 if i == 2 else 7.0)
    guide.gem({"konti": {str(JESPER): {"on": True, "test": True, "navn": "Jesper"}}})
    d = _b(client, 1)
    assert d["test"] is True
    t = {x["title"]: x["hvorfor"] for x in d["mere"]["items"]}
    assert "Lighed 100 · dækning" in t["Krimi 3"] and "Fælles: " in t["Krimi 3"] and "motor %d · lag BCDE · tillæg 5" % motor.MOTOR_VERSION in t["Krimi 3"]
    assert "Lighed 100 − 4 for lav bedømmelse = 96" in t["Krimi 2"] and "TMDB: 4.0 (1000 stemmer)" in t["Krimi 2"] and "Over rækken: krimi, mørk stemning, alvor · på kortet: (ingen linje)" in t["Krimi 2"]


def test_plakater_huskes_og_en_fejl_hos_tmdb_vaelter_ikke_raekken(m, client, monkeypatch):
    m(1, "Kilde", **F)
    for i in range(2, 6):
        m(i, f"Krimi {i}", **F)
    kald = []
    monkeypatch.setitem(mere.D, "tmdb", lambda path, **p: kald.append(path) or ((_ for _ in ()).throw(RuntimeError("nede")) if path.endswith("/3") else {"posterPath": "/x.jpg"}))
    it = {x["id"]: x["poster"] for x in _b(client, 1)["mere"]["items"]}
    assert len(kald) == 4 and it[3] == "" and it[2].endswith("/x.jpg")
    mere._C.update(stempel=None, svar={})
    kald.clear()
    _b(client, 1)
    assert kald == ["/movie/3"]                                                                                      # kun den, der fejlede, hentes igen
    kald.clear()
    _b(client, 1)
    assert kald == []                                                                                                # svaret er husket


def test_guiden_har_buddy_paa_titelkortet(tmp_path):
    import shutil
    import subprocess
    p = pathlib.Path(__file__).resolve().parent.parent / "nyt-login"
    if str(p) not in sys.path:
        sys.path.append(str(p))
    import find_js
    s = find_js.FIND_JS
    for x in ('api("buddy",{type:k,id:id,pid:bPid()})', "Fortsæt filmserien", "Mere som denne", "Hvorfor fik jeg den?", "Kopiér til Claude", 'bEv(l,"synlig")', 'buddyFra("plex")', 'buddyFra("liste")',
              "IntersectionObserver", 'if(d.state==="plex")api("buddy"'):
        assert x in s, x
    js = open("app/static/js/buddy.js", encoding="utf-8").read()
    assert 'id="buMereStraf"' in js and "buGuideGem({mere:{straf:this.checked}})" in js
    app = (p / "app.py").read_text(encoding="utf-8")
    assert '"buddy": 200, "buddyh": 300' in app and '"liste", "hvad", "pid", "navn", "svar", "fravalg", "form", "rolle", "sete", "ikke", "spring", "at", "tekst", "chat", "hele")' in app
    if shutil.which("node"):
        f = tmp_path / "f.js"
        f.write_text(s)
        assert subprocess.run(["node", "--check", str(f)]).returncode == 0
