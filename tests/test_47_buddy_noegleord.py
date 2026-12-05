"""3.21.0: nøgleordene sorteres i faste kategorier (AI, kun ordene sendes), lag D bruger kategorierne, og lag E giver højst én fra samme serie."""
import json
import re

import pytest
from fastapi.testclient import TestClient

from app import buddy, main
from app.buddy import ai, katalog, motor, ordsort, titler

NOEGLE = "sk-test-maa-aldrig-vises"
AI = {"mode": "ok", "kald": 0, "payloads": []}
FACIT = {"world war ii": "P", "1940s": "P", "d-day": "P", "prison": "M", "small town": "M", "courtroom": "M", "heist": "E", "zombie": "E", "organized crime": "E",
         "prison escape": "S", "road trip": "S", "hilarious": "T", "historical drama": "G", "based on novel or book": "X", "rape": "A", "waitress": "R",
         "pixar": "F", "new york city": "L", "love": "U"}
BCD = {"b": True, "c": True, "d": True, "e": False}
BC = {"b": True, "c": True, "d": False, "e": False}


def _post(payload, key):
    AI["kald"] += 1
    AI["payloads"].append(payload)
    ordene = re.findall(r"^(\d+)\. (.+)$", payload["messages"][0]["content"], re.M)
    if AI["mode"] == "nede":
        raise RuntimeError("nede")
    if AI["mode"] == "401":
        return 401, {"error": {"message": "invalid x-api-key"}}
    if AI["mode"] == "vroevl":
        return 200, {"content": [{"type": "text", "text": "Det kan jeg desværre ikke."}], "usage": {"input_tokens": 900, "output_tokens": 10}, "stop_reason": "end_turn"}
    d = {n: FACIT.get(o, "U") for n, o in ordene}
    if AI["mode"] == "halv":                                         # ét ord får en kode, der ikke findes, og ét mangler
        d[ordene[0][0]] = "Q"
        d.pop(ordene[1][0])
    return 200, {"content": [{"type": "text", "text": "```json\n" + json.dumps(d) + "\n```"}], "usage": {"input_tokens": 2000, "output_tokens": 500}, "stop_reason": "end_turn"}


@pytest.fixture()
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture()
def m(client, monkeypatch):
    for t in ("b_title", "b_ord", "b_ai_log", "b_job_run"):
        main.kunder.run(f"DELETE FROM {t}")
    main.kv_set("buddy_motor", "{}")
    main.kv_set("buddy", json.dumps({"model": "claude-haiku-5-5"}))
    motor._C["stempel"] = None
    monkeypatch.setenv("ANTHROPIC_API_KEY", NOEGLE)
    monkeypatch.setitem(ai.D, "ai_post", _post)
    monkeypatch.setitem(ai.D, "ai_pause", 0)
    AI.update(mode="ok", kald=0, payloads=[])
    n = {"i": 0}

    def mk(tmdb, title, kind="movie", ordene=(), stemmer=100, sprog="en", kendskab=0.9, samling=0, year=2020, **v):
        aik = set(katalog.ai_keys(kind))
        tm = {p["key"]: 0 for p in katalog.PUNKTER if p["key"] not in aik}
        am = {k: 0 for k in aik}
        for k, x in v.items():
            assert k in am or k in tm, f"ukendt punkt: {k}"
            (am if k in aik else tm)[k] = x
        n["i"] += 1
        f = {"titel": title, "spilletid": 110, "noegleord": list(ordene), "stemmer": stemmer, "sprog": sprog}
        if samling is not None and kind == "movie":
            f["samling"] = {"id": samling, "navn": "x"} if samling else None
        main.kunder.run("INSERT INTO b_title (kind, tmdb, title, year, i_plex, facts, tmdb_marks, ai_marks, kendskab, marked_at, status, created) VALUES (?,?,?,?,1,?,?,?,?,?,'fakta','x')",
                        (kind, tmdb, title, year, json.dumps(f), json.dumps(tm), json.dumps(am), kendskab, f"2026-12-05T00:{n['i'] // 60:02d}:{n['i'] % 60:02d}"))
    return mk


def _fyld(m, antal=60, start=1000):
    for i in range(antal):
        m(start + i, f"Fyld {i:02d}", drama=1, nutid=1, alvorlig=0.6, ordene=("almindeligt",), stemmer=1)


def _kat(**par):
    ordsort.gem({k.replace("_", " "): v for k, v in par.items()})


# ---------------------------------------------------------------- sorteringen

def test_kategorierne_fire_taeller_resten_goer_ikke():
    assert [k for k, _, _, p, _ in [(x[1], 0, 0, x[3], 0) for x in ordsort.KAT] if p] == ["periode", "aarti", "miljoe", "emne", "situation"]
    assert ordsort.POINT == {"periode": (2.5, 2.5), "aarti": (1.0, 1.0), "miljoe": (1.5, 3.0), "emne": (1.5, 3.0), "situation": (1.0, 2.0)}
    assert len({k for k, *_ in ordsort.KAT}) == len(ordsort.KAT) == 13 and ordsort.KODE["U"] == "ukendt" and "aarti" not in ordsort.KODE.values()   # AI'en kan ikke selv vælge årti-kategorien
    for ord_ in ("based on true story", "historical drama", "waitress", "world war ii", "prison"):      # eksemplerne fra den første testrapport står i instruksen
        assert ord_ in ordsort.SYSTEM


def test_valider_tager_kun_gyldige_koder_og_afviser_et_tyndt_svar():
    ordene = ["world war ii", "prison", "love", "hilarious"]
    assert ordsort.valider('Her: {"1":"P","2":"m","3":"U","4":"T"} tak', ordene) == {"world war ii": "periode", "prison": "miljoe", "love": "ukendt", "hilarious": "stemning"}
    assert ordsort.valider('{"1":"P","2":"M","3":"Q","9":"E"}', ordene) == {"world war ii": "periode", "prison": "miljoe"}      # ukendt kode og ukendt nummer droppes
    for skidt in ("ingen json", '{"1":"P"}', "[1,2]", '{"1": "Q", "2": "Q", "3": "Q", "4": "Q"}'):
        with pytest.raises(ValueError):
            ordsort.valider(skidt, ordene)


def test_sortering_sender_kun_ordene_og_gemmer_kategorierne(m, client):
    alle = ("world war ii", "prison", "love", "heist", "tuwaderalit")
    m(1, "Hemmelig Titel", ordene=alle + ("kun her",))
    m(2, "Anden Titel", ordene=("World War II",) + alle[1:])
    d = client.get("/api/buddy/ord").json()
    assert d["i_alt"] == d["mangler"] == 5 and d["enlige"] == 1 and d["skoen_kr"] is not None and 0 <= d["skoen_kr"] < 0.01                # ordet på én titel sorteres ikke
    assert ordsort.skoen_kr(7000, "claude-sonnet-5-5") < 10 and ordsort.skoen_kr(7000, "claude-haiku-5-5") < 1 and d["klar"] == "" and d["model_navn"] == "Claude Haiku 5.5"
    assert {"ord": "world war ii", "antal": 2, "kategori": "", "kilde": ""} in d["liste"]["ord"] and d["liste"]["antal"] == 6       # store og små bogstaver er samme ord
    r = buddy.koer_ord()
    assert r["sorteret"] == 5 and r["tilbage"] == 0 and r["afvist"] == 0 and AI["kald"] == 1
    p = AI["payloads"][0]
    tekst = json.dumps(p, ensure_ascii=False)
    assert "Hemmelig Titel" not in tekst and "Anden Titel" not in tekst and p["system"] == ordsort.SYSTEM and p["thinking"] == {"type": "disabled"}
    assert ordsort.kategorier() == {"world war ii": "periode", "prison": "miljoe", "love": "ukendt", "heist": "emne", "tuwaderalit": "ukendt"}
    log = main.kunder.rows("SELECT formaal, titler, pris_kr, fejl FROM b_ai_log")
    assert len(log) == 1 and log[0]["formaal"] == "noegleord" and log[0]["titler"] == 5 and log[0]["pris_kr"] > 0 and not log[0]["fejl"]
    job = main.kunder.rows("SELECT type, status, fejl FROM b_job_run ORDER BY id DESC LIMIT 1")[0]
    assert job["type"] == "ord" and job["status"] == "ok" and "5 nøgleord sorteret" in job["fejl"]
    d = client.get("/api/buddy/ord?kat=periode").json()
    assert d["mangler"] == 0 and [x["ord"] for x in d["liste"]["ord"]] == ["world war ii"]
    K = {k["key"]: k for k in d["kategorier"]}
    assert K["periode"]["ord"] == 1 and K["periode"]["brug"] == 2 and K["periode"]["taeller"] is True and K["ukendt"]["ord"] == 2 and "kun her" not in ordsort.kategorier() and K["ukendt"]["taeller"] is False
    assert buddy.koer_ord()["sorteret"] == 0 and AI["kald"] == 1                                           # intet mangler: intet kald


def test_sortering_i_bidder_og_fejl_koster_ikke_resten(m, client, monkeypatch):
    monkeypatch.setattr(ordsort, "BATCH", 4)
    alle = ("world war ii", "prison", "love", "heist", "zombie", "road trip", "pixar", "waitress")
    m(1, "A", ordene=alle)
    m(2, "B", ordene=alle)
    AI["mode"] = "halv"
    r = buddy.koer_ord()                                             # to bidder; i hver mangler ét ord og ét får en ugyldig kode – resten gemmes
    assert AI["kald"] == 2 and r["sorteret"] == 4 and r["tilbage"] == 4 and len(ordsort.kategorier()) == 4
    AI.update(mode="ok")
    assert buddy.koer_ord()["tilbage"] == 0 and len(ordsort.kategorier()) == 8
    main.kunder.run("DELETE FROM b_ord")
    AI.update(mode="vroevl", kald=0)
    r = buddy.koer_ord()
    assert r["sorteret"] == 0 and r["afvist"] == 8 and AI["kald"] == 2 * ai.FORSOEG and ordsort.kategorier() == {}
    AI.update(mode="401", kald=0)
    assert buddy.koer_ord() is None and AI["kald"] == 1                                                   # forkert nøgle: ét kald, så stop
    assert main.kunder.rows("SELECT status FROM b_job_run ORDER BY id DESC LIMIT 1")[0]["status"] == "fejl"


def test_lofter_og_manglende_noegle_stopper_sorteringen(m, client, monkeypatch):
    m(1, "A", ordene=("world war ii", "prison"))
    m(2, "B", ordene=("world war ii", "prison"))
    main.kv_set("buddy", json.dumps({"model": "claude-haiku-5-5", "loft_dag": 0}))
    assert "Dagsloftet" in client.get("/api/buddy/ord").json()["klar"] and client.post("/api/buddy/ord/sorter").status_code == 400
    assert buddy.koer_ord() is None and AI["kald"] == 0
    main.kv_set("buddy", json.dumps({}))
    assert client.get("/api/buddy/ord").json()["klar"] == "Vælg en model under AI først" and client.post("/api/buddy/ord/sorter").status_code == 400
    main.kv_set("buddy", json.dumps({"model": "claude-haiku-5-5"}))
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert "ANTHROPIC_API_KEY" in client.get("/api/buddy/ord").json()["klar"] and AI["kald"] == 0
    assert NOEGLE not in client.get("/api/buddy/ord").text


def test_jesper_kan_rette_og_ai_overskriver_det_ikke(m, client):
    m(1, "A", ordene=("waitress", "prison"))
    m(2, "B", ordene=("waitress", "prison"))
    buddy.koer_ord()
    assert ordsort.kategorier()["waitress"] == "rolle"
    assert client.post("/api/buddy/ord/ret", json={"ord": "Waitress", "kategori": "emne"}).json() == {"ok": True}
    assert client.post("/api/buddy/ord/ret", json={"ord": "waitress", "kategori": "findes ikke"}).status_code == 400
    ordsort.gem({"waitress": "rolle", "prison": "ukendt"}, "ai", "claude-haiku-5-5", "nu")                 # en ny AI-kørsel
    assert ordsort.kategorier() == {"waitress": "emne", "prison": "ukendt"}
    d = client.get("/api/buddy/ord?q=wait").json()
    assert d["liste"]["ord"] == [{"ord": "waitress", "antal": 2, "kategori": "emne", "kilde": "jesper"}]
    assert {k["key"]: k["rettet"] for k in d["kategorier"]}["emne"] == 1
    assert client.get("/api/buddy/ord?mindst=3").json()["liste"]["antal"] == 0 and client.get("/api/buddy/ord?kat=mangler").json()["liste"]["antal"] == 0


def test_natjobbet_sorterer_nye_ord_men_starter_ikke_selv(m, client, monkeypatch):
    monkeypatch.setattr(titler, "plex_libraries", lambda: [{"key": "1", "title": "Film", "type": "movie"}])
    monkeypatch.setattr(titler, "plex_titles", lambda lib, puls=None: ([], 0))
    monkeypatch.setattr(buddy, "maerk", lambda rid=None: {"maerket": 0, "afvist": 0, "kr": 0.0, "stop": ""})
    m(1, "A", ordene=("world war ii", "prison"))
    m(2, "B", ordene=("world war ii", "prison"))
    main.kunder.run("UPDATE b_title SET set_run=999999")
    monkeypatch.setattr(buddy, "_run", lambda sql, args=(): None if sql.startswith("UPDATE b_title SET i_plex=0") else main.kunder.run(sql, args))
    buddy.koer()
    assert AI["kald"] == 0 and ordsort.kategorier() == {}                                                 # første sortering sætter Jesper selv i gang
    _kat(prison="miljoe")
    buddy.koer()
    assert AI["kald"] == 1 and ordsort.kategorier() == {"prison": "miljoe", "world war ii": "periode"}


# ---------------------------------------------------------------- lag D med kategorier

def test_d_giver_nul_til_ordene_er_sorteret_og_kun_de_fire_kategorier_taeller(m):
    _fyld(m)
    f = dict(alvorlig=1, krig=1, drama=1)
    alle = ("world war ii", "hilarious", "historical drama", "based on novel or book", "waitress", "love", "new york city", "rape", "pixar", "almindeligt")
    m(1, "Landgangen", **f, ordene=alle)
    m(2, "Fronten", **f, ordene=alle)
    T = motor.titler()
    assert motor.ord_tillaeg(T[("movie", 1)], T[("movie", 2)], 5) == (0.0, []) and motor.ligner("movie", 1, lag=BCD)["ord_sorteret"] is False
    buddy.koer_ord()
    T = motor.titler()                                               # hukommelsen læses ind igen, når ordene er sorteret
    till, ordene = motor.ord_tillaeg(T[("movie", 1)], T[("movie", 2)], 5)
    assert ordene == [{"ord": "world war ii", "kategori": "periode", "navn": "Periode og begivenhed", "point": 2.5}] and till == pytest.approx(0.025)
    _kat(almindeligt="emne")
    assert "almindeligt" not in motor.titler() and "almindeligt" not in motor._C["ordk"]                  # på over 5 % af titlerne: tæller stadig ikke
    r = motor.ligner("movie", 1, lag=BCD)
    assert r["ord_sorteret"] is True and r["kilde"]["ord_taeller"] == 1 and r["titler"][0]["tillaeg"] == 2.5


def test_d_faste_point_loft_pr_kategori_og_samlet_loft(m):
    _fyld(m)
    f = dict(alvorlig=1, krig=1, drama=1)
    krig = ("world war ii", "1940s", "d-day")
    m(1, "Kilde", **f, ordene=krig + ("prison", "small town", "courtroom", "heist", "zombie", "prison escape", "road trip", "waitress"))
    m(2, "Samme krig", **f, ordene=krig)
    m(3, "Samme sted", **f, ordene=("prison", "small town", "courtroom"))
    m(4, "Et ord", **f, ordene=("prison escape", "waitress"))
    m(5, "Alt", **f, ordene=krig + ("prison", "small town", "heist", "zombie", "prison escape", "road trip"))
    m(6, "Waitress", **f, ordene=("waitress",))
    buddy.koer_ord()
    T = motor.titler()
    k = T[("movie", 1)]
    t, o = motor.ord_tillaeg(k, T[("movie", 2)], 5)
    assert t == pytest.approx(0.035) and sorted(x["point"] for x in o) == [0, 1.0, 2.5] and {x["ord"] for x in o} == set(krig)   # to begivenheder tæller som én; årtiet giver 1 oveni
    t, o = motor.ord_tillaeg(k, T[("movie", 3)], 5)
    assert t == pytest.approx(0.03) and sorted(x["point"] for x in o) == [0, 1.5, 1.5]                                       # miljø: højst 3 point
    assert motor.ord_tillaeg(k, T[("movie", 4)], 5)[0] == pytest.approx(0.01)                                                # situation 1 point; "waitress" tæller ikke
    assert motor.ord_tillaeg(k, T[("movie", 6)], 5) == (0.0, [])
    t, o = motor.ord_tillaeg(k, T[("movie", 5)], 5)
    assert t == pytest.approx(0.05) and sum(x["point"] for x in o) == pytest.approx(5.0) and o[0]["kategori"] == "periode"   # 2,5 + 1 + 3 + 3 + 2 ville være 11,5: loftet er 5
    assert motor.ord_tillaeg(k, T[("movie", 5)], 20)[0] == pytest.approx(0.115)
    r = motor.ligner("movie", 1, lag={**BCD, "tillaeg": 5})
    M = {x["title"]: x for x in r["titler"]}
    assert M["Alt"]["tillaeg"] == 5 and M["Samme krig"]["tillaeg"] == 3.5 and M["Waitress"]["tillaeg"] == 0 and M["Waitress"]["ord"] == []
    assert [o["ord"] for o in M["Samme krig"]["ord"] if o["point"]] and M["Samme krig"]["ord"][0]["navn"] == "Periode og begivenhed"


def test_d_sorterer_kun_om_haever_kun_og_henter_ingen_nye_ind(m, monkeypatch):
    _fyld(m, 30)
    monkeypatch.setattr(motor, "ORD_MAX_ANDEL", 1.0)
    f = dict(alvorlig=1, krig=1, drama=1, historisk_tid=1)
    krig = ("world war ii", "d-day", "1940s")
    m(1, "Landgangen", **f, ordene=krig)
    m(2, "Fronten", **f, natur=0.3, ordene=krig)                                     # lidt længere væk, men samme krig
    m(3, "Tvillingen", **f)                                                          # helt ens, men uden nøgleord
    m(4, "Borgerkrigen", **f, natur=0.3, ordene=("civil war", "1860s"))
    m(5, "Langt fra", feelgood=1, komedie=1, ordene=krig)
    m(6, "Også langt fra", feelgood=1, komedie=1, ordene=krig)
    _kat(world_war_ii="periode", **{"d-day": "periode", "1940s": "periode"})
    uden = {t["title"]: t for t in motor.ligner("movie", 1, lag=BC)["titler"]}
    M = {t["title"]: t for t in motor.ligner("movie", 1, lag=BCD)["titler"]}
    assert uden["Tvillingen"]["score"] == M["Tvillingen"]["score"] == 100 and M["Tvillingen"]["tillaeg"] == 0 and M["Tvillingen"]["har_ord"] is False
    assert all(M[n]["score"] >= uden[n]["score"] for n in uden)
    assert uden["Fronten"]["score"] == uden["Borgerkrigen"]["score"] and M["Fronten"]["score"] > M["Borgerkrigen"]["score"] and M["Borgerkrigen"]["tillaeg"] == 0
    nul = motor.ligner("movie", 1, lag={**BCD, "tillaeg": 0})
    assert [t["score"] for t in nul["titler"]] == [t["score"] for t in motor.ligner("movie", 1, lag=BC)["titler"]]
    monkeypatch.setattr(motor, "KAND", 1)
    r = motor.ligner("movie", 1, lag={**BCD, "tillaeg": 20}, n=50)
    assert {t["title"]: t["tillaeg"] for t in r["titler"]}["Langt fra"] == 0 and r["titler"][-1]["title"] in ("Langt fra", "Også langt fra")


def test_vikings_eksemplet_brede_ord_loefter_ikke_laengere(m):
    """Første testrapport: Vikings fik Peaky Blinders øverst via "historical", "historical drama" og "violence"."""
    _fyld(m)
    f = dict(moerk=1, alvorlig=1, drama=1, historisk_tid=1)
    m(1, "Vikingerne", "tv", **f, ordene=("viking", "historical drama", "violence", "9th century"))
    m(2, "Gadebanden", "tv", **f, ordene=("historical drama", "violence", "gangster", "1920s"))
    m(3, "Sidste kongerige", "tv", **f, ordene=("viking", "9th century"))             # ligner præcis lige så meget på punkterne
    ordsort.gem({"viking": "emne", "9th century": "periode", "1920s": "periode", "gangster": "emne", "historical drama": "genre", "violence": "ukendt"})
    r = motor.ligner("tv", 1, lag=BCD)["titler"]
    assert [t["title"] for t in r[:2]] == ["Sidste kongerige", "Gadebanden"] and r[0]["tillaeg"] == 2.5 and r[1]["tillaeg"] == 0 and r[1]["ord"] == []
    uden = motor.ligner("tv", 1, lag=BC)["titler"]
    assert uden[0]["title"] == "Gadebanden" and uden[0]["score"] == uden[1]["score"]              # uden nøgleord står de lige (alfabetisk)


# ---------------------------------------------------------------- lag E: højst én fra samme serie

def test_samme_serie_titelreglen_er_forsigtig(m):
    def t(titel, samling=None):
        return {"nt": motor._norm(titel), "samling": samling, "title": titel}
    ja = [("Toy Story", "Toy Story 2"), ("Rocky", "Rocky IV"), ("Dune", "Dune: Part Two"), ("Dune", "Dune Part 2"), ("Alien", "Alien: Romulus"), ("Kill Bill: Vol. 1", "Kill Bill: Vol. 2"),
          ("The Walking Dead: Dead City", "The Walking Dead: The Ones Who Live"), ("Avatar: Fire and Ash", "Avatar: The Way of Water"),
          ("Dexter", "Dexter: New Blood"), ("The Walking Dead", "Fear the Walking Dead"), ("The Office", "The Office"), ("Mission: Impossible", "Mission: Impossible - Fallout"),
          ("Olsen-banden", "Olsen-banden – i Jylland")]
    for a, b in ja:
        assert motor.samme_serie(t(a), t(b)) and motor.samme_serie(t(b), t(a)), (a, b)
    nej = [("House", "House of the Dragon"), ("House", "Full House"), ("Dune", "Dunkirk"), ("Alien", "Aliens"), ("Heat", "Dead Heat"), ("Her", "Her Majesty"),
           ("Taken", "Taken Away"), ("", "Hvad som helst"), ("The Crown", "The Crown Jewels"), ("Up", "Up in the Air"),
           ("Harry Potter and the Chamber of Secrets", "Harry Potter and the Goblet of Fire"), ("Up: A", "Upside: A"), ("X: Y", "X: Z")]   # Harry Potter klarer TMDB's samling – ikke titelreglen
    for a, b in nej:
        assert not motor.samme_serie(t(a), t(b)), (a, b)
    assert motor.samme_serie(t("Skyfall", 645), t("Dr. No", 645)) and not motor.samme_serie(t("Skyfall", 645), t("Heat", 9)) and not motor.samme_serie(t("A"), t("B"))


def test_e_hoejst_en_fra_samme_serie_og_kan_slaas_fra(m, client):
    _fyld(m, 12)
    f = dict(feelgood=1, eventyr=1, familie=1)
    m(1, "Legetøjet", **f, samling=10)
    m(2, "Legetøjet 2", **f, samling=10)
    m(3, "Bilerne", **f, moerk=0.3, samling=20)
    m(4, "Bilerne på tur", **f, moerk=0.3, samling=20)                    # samme samling, selv om titlerne ikke ligner
    m(5, "Bilerne vender hjem", **f, moerk=0.3, samling=20)
    m(6, "Fiskene", **f, moerk=0.6, samling=0)
    m(7, "Rumrejsen", **f, moerk=0.6, samling=None)                       # filmserien er ikke hentet endnu: titelreglen bruges
    m(8, "Rumrejsen 2", **f, moerk=0.6, samling=None)
    fra = [t["title"] for t in motor.ligner("movie", 1, lag={**BC, "e": False}, n=6)["titler"]]
    assert fra == ["Legetøjet 2", "Bilerne", "Bilerne på tur", "Bilerne vender hjem", "Fiskene", "Rumrejsen"]
    r = motor.ligner("movie", 1, lag={**BC, "e": True}, n=6)
    til = {t["title"]: t for t in r["titler"]}
    assert list(til)[:4] == ["Legetøjet 2", "Bilerne", "Fiskene", "Rumrejsen"] and len(til) == 6 and r["sprunget"] == 3      # pladserne fyldes op nedefra
    assert til["Bilerne"]["samme_serie"] == ["Bilerne på tur", "Bilerne vender hjem"] and til["Rumrejsen"]["samme_serie"] == ["Rumrejsen 2"] and til["Fiskene"]["samme_serie"] == []
    assert client.post("/api/buddy/ligner/movie/1", json={"lag": {"e": False}}).json()["lag"]["e"] is False
    s = client.post("/api/buddy/sammenlign/movie/1", json={}).json()
    U = {u["key"]: [t["title"] for t in u["titler"]] for u in s["udgaver"]}
    assert "Bilerne på tur" in U["BCD"] and "Bilerne på tur" not in U["BCDE"] and "Bilerne" in U["BCDE"]


def test_filmserien_gemmes_i_fakta_og_hentes_for_gamle_film_uden_at_roere_maerkerne(m, client, monkeypatch):
    d = {"title": "Legetøjet", "releaseDate": "1995-01-01", "genres": [], "collection": {"id": 10194, "name": "Legetøjet-samlingen"}}
    assert titler.facts_from("movie", d)["samling"] == {"id": 10194, "navn": "Legetøjet-samlingen"}
    assert titler.facts_from("movie", {"title": "Alene", "genres": []})["samling"] is None and "samling" not in titler.facts_from("tv", {"name": "Serie", "genres": []})
    m(1, "Gammel film", samling=None, feelgood=1)
    m(2, "Ny film", samling=0, feelgood=1)
    m(3, "Serie", "tv", feelgood=1)
    hentet = []
    monkeypatch.setattr(titler, "plex_libraries", lambda: [{"key": "1", "title": "Film", "type": "movie"}])
    monkeypatch.setattr(titler, "plex_titles", lambda lib, puls=None: ([], 0))
    monkeypatch.setattr(buddy, "_run", lambda sql, args=(): None if sql.startswith("UPDATE b_title SET i_plex=0") else main.kunder.run(sql, args))
    monkeypatch.setattr(titler, "hent_fakta", lambda kind, tmdb: hentet.append((kind, tmdb)) or {"titel": "Gammel film", "genrer": [], "noegleord": [], "samling": {"id": 7, "navn": "S"}})
    monkeypatch.setitem(buddy.D, "pause", 0)
    main.kv_set("buddy", json.dumps({"ai": False}))
    foer = main.kunder.rows("SELECT ai_marks, marked_at FROM b_title WHERE tmdb=1")[0]
    res = buddy.koer()
    assert hentet == [("movie", 1)] and res["samling"] == 1                                                # kun filmen uden oplysningen – ikke serien og ikke den nye film
    r = main.kunder.rows("SELECT facts, ai_marks, marked_at, om FROM b_title WHERE tmdb=1")[0]
    assert json.loads(r["facts"])["samling"]["id"] == 7 and r["ai_marks"] == foer["ai_marks"] and r["marked_at"] == foer["marked_at"] and not r["om"]
    hentet.clear()
    assert buddy.koer()["samling"] == 0 and hentet == []


# ---------------------------------------------------------------- testsæt, rapport og brugerflade

def test_testsaettet_har_flere_serier_og_rapporten_viser_d_og_e(m, client):
    _fyld(m)
    genrer = ["krimi", "komedie", "dokumentar", "familie", "scifi", "western", "mysterie", "fantasy", "action"]
    nr = 1
    for g in genrer:
        for i in range(4):
            m(nr, f"Serie {g} {chr(65 + i)}", "tv", **{g: 1}, stemmer=9000 - nr, ordene=("prison",) if nr == 1 else ())
            nr += 1
    for i in range(3):
        m(nr, f"Dansk serie {chr(65 + i)}", "tv", krimi=1, nordisk=1, sprog="da", stemmer=50 - i)
        nr += 1
    m(900, "Filmen", krig=1, stemmer=5000, ordene=("prison",), samling=3)
    m(901, "Filmen 2", krig=1, stemmer=4000, ordene=("prison",), samling=3)
    m(902, "Krigen", krig=1, moerk=0.3, stemmer=3000, samling=0)
    _kat(prison="miljoe")
    S = motor.testsaet()
    serier = [(t["title"], h) for t, h in S if t["kind"] == "tv"]
    assert 25 <= len(serier) <= 34 and sum(1 for _, h in serier if h == "serie · Krimi") == 3                # tre pr. genre, 25 i alt – plus komedie, dokumentar, børn og nordisk
    for g in ("Komedie", "Dokumentar", "Familie"):
        assert sum(1 for _, h in serier if h == "serie · " + g) >= 2, g
    assert sum(1 for _, h in serier if h.startswith("nordisk")) == 3 and len({n for n, _ in serier}) == len(serier)
    t = client.post("/api/buddy/motor/rapport", json={"ekstra": "Krigen"}).json()["tekst"]
    assert "motorversion 3" in t and "nøgleord, der kan give tillæg: 1" in t and "Film, hvor filmserien (TMDB's samling) er hentet: 63 af 63" in t
    assert "Periode og begivenhed 2.5 (loft 2.5) · Årti eller århundrede 1 (loft 1) · Miljø og sted i fortællingen 1.5 (loft 3)" in t and "OBS: Nøgleordene er ikke sorteret" not in t
    L = t.split("\n")
    i = [n for n, x in enumerate(L) if x.startswith("== ") and "Krigen (2020)" in x][0]
    blok = "\n".join(L[i:i + 9])
    assert "   B+C+D  : Filmen (2020)" in blok and "Filmen 2 (2020)" in [x for x in L[i:i + 9] if x.startswith("   B+C+D  :")][0]
    assert "Filmen 2 (2020)" not in [x for x in L[i:i + 9] if x.startswith("   B+C+D+E:")][0] and "B+C+D 2/0/0/1 · B+C+D+E 1/0/0/0" in blok
    i = [n for n, x in enumerate(L) if x.startswith("== ") and "Filmen (2020)" in x][0]
    assert any("tillæg: Filmen 2: prison [M] +1.5" in x for x in L[i:i + 9])
    assert "gengangere fra samme serie" in L[-2]
    main.kunder.run("DELETE FROM b_ord")
    assert "OBS: Nøgleordene er ikke sorteret endnu" in client.post("/api/buddy/motor/rapport", json={}).json()["tekst"]


def test_brugerfladen_har_noegleord_og_lag_e():
    js = open("app/static/js/buddy.js", encoding="utf-8").read()
    for s in ('["ord", "Nøgleord"]', 'id="buLagE"', "function buOrd(", "function buOrdSorter(", "function buOrdRet(", "function buOrdLinje(", "/api/buddy/ord/sorter", "/api/buddy/ord/ret",
              "Motorversion 3", "Højst én fra samme serie", "kun selve ordene", "Samme serie, ikke vist", "Kunderne ser aldrig nøgleordene"):
        assert s in js, s
    assert "confirm(" in js[js.index("async function buOrdSorter"):js.index("async function buOrdRet")]      # prisen vises, før noget koster


# ---------------------------------------------------------------- 3.21.1: årtier, 100 kandidater, kilden tæller med i lag E, faste par

def test_aarti_er_sin_egen_kategori_og_taeller_kun_sammen_med_et_andet_ord(m, monkeypatch):
    monkeypatch.setattr(motor, "ORD_MAX_ANDEL", 1.0)
    for o in ("1940s", "1980s", "2060s", "19th century", "1st century", "22nd century", "3rd century bc"):
        assert ordsort.er_aarti(o), o
    for o in ("world war ii", "1917", "1984", "middle ages (476-1453)", "distant future", "century city", "20s"):
        assert not ordsort.er_aarti(o), o
    main.kunder.run("INSERT INTO b_ord (ord, kategori, kilde) VALUES ('1950s','periode','ai'), ('vietnam war','periode','ai'), ('1960s','periode','jesper')")
    ordsort.init()                                                    # opdateringen flytter de årtier, AI'en allerede har sorteret – ikke Jespers egne valg
    assert ordsort.kategorier() == {"1950s": "aarti", "vietnam war": "periode", "1960s": "periode"}
    ordsort.gem({"1940s": "periode", "world war ii": "periode", "prison": "miljoe"}, "ai")
    assert ordsort.kategorier()["1940s"] == "aarti" and ordsort.kategorier()["world war ii"] == "periode"
    ordsort.gem({"1970s": "emne"}, "jesper")                          # Jesper må lægge et årti, hvor han vil
    assert ordsort.kategorier()["1970s"] == "emne"
    _fyld(m)
    f = dict(alvorlig=1, drama=1)
    m(1, "Fængslet", **f, ordene=("1940s", "prison"))
    m(2, "Gudfaren", **f, ordene=("1940s",))                          # kun årtiet til fælles: 0 point (The Godfather til Shawshank)
    m(3, "Cellen", **f, ordene=("1940s", "prison"))                   # årti + fængsel: 1,5 + 1
    m(4, "Krigen", **f, ordene=("1940s", "world war ii"))
    T = motor.titler()
    t, o = motor.ord_tillaeg(T[("movie", 1)], T[("movie", 2)], 5)
    assert t == 0 and o == [{"ord": "1940s", "kategori": "aarti", "navn": "Årti eller århundrede", "point": 0.0}]
    t, o = motor.ord_tillaeg(T[("movie", 1)], T[("movie", 3)], 5)
    assert t == pytest.approx(0.025) and {x["ord"]: x["point"] for x in o} == {"prison": 1.5, "1940s": 1.0}
    assert motor.ord_tillaeg(T[("movie", 2)], T[("movie", 4)], 5)[0] == 0 and motor.KAND == 100
    r = {x["title"]: x for x in motor.ligner("movie", 1, lag=BCD)["titler"]}
    assert r["Cellen"]["tillaeg"] == 2.5 and r["Gudfaren"]["tillaeg"] == 0 and r["Cellen"]["score"] >= r["Gudfaren"]["score"]
    K = {k["key"]: k for k in ordsort.oversigt()["kategorier"]}
    assert K["aarti"]["kraever_andet"] is True and K["aarti"]["taeller"] is True and K["periode"]["kraever_andet"] is False


def test_e_kilden_taeller_med_saa_aflaeggerne_ikke_fylder_listen(m):
    _fyld(m, 12)
    f = dict(moerk=1, gys=1)
    m(1, "De døde går", "tv", **f)
    m(2, "Frygt De døde går", "tv", **f)
    m(3, "De døde går: Byen", "tv", **f, alvorlig=0.3)
    m(4, "De døde går: De levende", "tv", **f, alvorlig=0.3)
    m(5, "Tågen", "tv", **f, alvorlig=0.6)
    m(6, "Svampen", "tv", **f, alvorlig=0.6)
    fra = [t["title"] for t in motor.ligner("tv", 1, lag={**BC, "e": False}, n=5)["titler"]]
    assert fra[:3] == ["Frygt De døde går", "De døde går: Byen", "De døde går: De levende"]
    r = motor.ligner("tv", 1, lag={**BC, "e": True}, n=5)
    til = [t["title"] for t in r["titler"]]
    assert til[:3] == ["Frygt De døde går", "Svampen", "Tågen"] and r["sprunget"] == 2 and r["titler"][0]["samme_serie"] == ["De døde går: Byen", "De døde går: De levende"]
    r = motor.ligner("tv", 6, lag={**BC, "e": True}, n=5)             # set fra en anden serie: stadig kun én af de fire
    assert sum(1 for t in r["titler"] if "døde" in t["title"]) == 1 and r["sprunget"] == 3


def test_faste_par_viser_hvor_langt_nede_en_titel_ligger(m, client, monkeypatch):
    _fyld(m, 130)
    m(1, "Vikings", "tv", moerk=1, alvorlig=1, drama=1, historisk_tid=1, stemmer=9000, ordene=("vikings (norsemen)",))
    m(2, "The Northman", moerk=0.3, action=1, fantasy=1, historisk_tid=0.3, stemmer=8000, ordene=("vikings (norsemen)",))
    m(3, "Den Anden", moerk=1, alvorlig=1, drama=1, historisk_tid=1, stemmer=10, ordene=("vikings (norsemen)",))
    monkeypatch.setattr(motor, "ORD_MAX_ANDEL", 1.0)
    _kat(**{"vikings (norsemen)": "emne"})
    p = motor.plads(("tv", 1), ("movie", 2))
    assert p["bc"][0] > motor.KAND and p["bcd"][0] == p["bc"][0] and p["mulig"] == 1.5 and p["ud_af"] == 132       # uden for de 100: nøgleordet når den ikke
    assert motor.plads(("tv", 1), ("movie", 3))["bcd"][0] == 1 and motor.plads(("tv", 1), ("movie", 999)) is None
    t = client.post("/api/buddy/motor/rapport", json={}).json()["tekst"]
    linje = [x for x in t.split("\n") if x.startswith("   Vikings → The Northman:")]
    assert "FASTE PAR" in t and len(linje) == 1 and "nøgleord ville give +1.5 – men ligger uden for de 100" in linje[0] and "The Northman → Vikings" in t
    assert "Prison Break" not in t                                    # par, hvor en af titlerne ikke findes, springes over
