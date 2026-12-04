"""3.18.0: Buddy etape 1c – AI-mærkning, AI-log, lofter, "Slå AI fra" og modeltest. AI'en er efterlignet: ingen rigtige kald, ingen udgift."""
import json
import re

import pytest

from app import buddy, main
from app.buddy import ai, katalog, titler
from test_43_buddy_1b import kat, film, serie  # noqa: F401

NOEGLE = "sk-test-maa-aldrig-vises"
AI = {"mode": "ok", "kald": []}


def _svar(payload, v=0.3, kendskab=0.9):
    kind = "movie" if "Du mærker film" in payload["system"] else "tv"
    ids = re.findall(r"^id: (\S+)$", payload["messages"][0]["content"], re.M)
    return {"titler": [{"id": i, "kendskab": kendskab, "beskrivelse": "En  kort beskrivelse.", "p": {k: v for k in katalog.ai_keys(kind)},
                        "x": {"kult": 0.6, "kendt_dk": 1}, "a": {a["key"]: 0 for a in katalog.ADVARSLER}} for i in ids]}


def _post(payload, key):
    AI["kald"].append((payload["model"], key))
    AI["payload"] = payload
    if AI["mode"] == "langt":
        return 200, {"content": [], "usage": {"input_tokens": 5000, "output_tokens": 16000}, "stop_reason": "max_tokens"}
    if AI["mode"] == "nede":
        raise RuntimeError("nede")
    if AI["mode"] == "401":
        return 401, {"error": {"message": "invalid x-api-key"}}
    d = _svar(payload, v=0.5 if AI["mode"] == "skaev" else (0.6 if "sonnet" in payload["model"] and AI["mode"] == "uenig" else 0.3))
    return 200, {"content": [{"type": "text", "text": "```json\n" + json.dumps(d) + "\n```"}], "usage": {"input_tokens": 4000, "output_tokens": 1000}, "stop_reason": "end_turn"}


@pytest.fixture()
def aiset(kat, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", NOEGLE)
    monkeypatch.setitem(ai.D, "ai_post", _post)
    monkeypatch.setitem(ai.D, "ai_pause", 0)
    con = main.db()
    with con:
        con.execute("DELETE FROM b_ai_log")
        con.execute("DELETE FROM b_ai_test")
    con.close()
    main.kv_set("buddy", "{}")
    AI.update(mode="ok", kald=[])
    buddy.koer()                                               # titler og fakta – ingen model valgt, så ingen AI
    assert AI["kald"] == []
    return AI


def _vaelg(client, **k):
    return client.post("/api/buddy/indstillinger", json={"model": "claude-haiku-5-5", **k}).json()


def _t(client, kind, tmdb):
    return client.get(f"/api/buddy/titel/{kind}/{tmdb}").json()


def test_prompten_indeholder_definitionerne_og_kun_titeldata():
    for kind in ("movie", "tv"):
        s = ai.system_tekst(kind)
        assert all(f"\n{k}: " in s for k in katalog.ai_keys(kind)) and "kult: " in s and "kendt_dk: " in s and "selvskade: " in s
        assert all(r in s for r in katalog.AI_REGLER)
    assert "\naction: " not in ai.system_tekst("movie") and "\naction: Action – Serien er en actionserie" in ai.system_tekst("tv")
    t = ai.titel_tekst({"kind": "movie", "tmdb": 7, "facts": film(keywords=[{"id": 1, "name": "heist"}])})
    assert t.splitlines()[0] == "id: movie:7" and "titel: Testfilmen" in t and "nøgleord: heist" in t and "spilletid: 110 min" in t


def test_valider_godkender_og_afviser():
    b = [{"kind": "movie", "tmdb": 1, "facts": film()}, {"kind": "movie", "tmdb": 2, "facts": film(originalLanguage="da")}]
    payload = {"system": ai.system_tekst("movie"), "messages": [{"content": ai.bruger_tekst(b)}]}
    ok = _svar(payload)
    r = ai.valider("Her er svaret: " + json.dumps(ok), b)
    assert r[("movie", 1)]["marks"]["moerk"] == 0.3 and len(r[("movie", 1)]["marks"]) == 31 and r[("movie", 1)]["beskrivelse"] == "En kort beskrivelse."
    assert r[("movie", 1)]["ekstra"] == {"kult": 0.6, "kendt_dk": None}            # ikke nordisk: Kendt i Danmark gælder ikke
    assert r[("movie", 2)]["ekstra"] == {"kult": 0.6, "kendt_dk": 1} and r[("movie", 2)]["advarsler"]["dyr"] == 0
    lav = ai.valider(json.dumps(_svar(payload, kendskab=0.2)), b)
    assert lav[("movie", 2)]["ekstra"] == {"kult": None, "kendt_dk": None}         # lavt kendskab: ry kan ikke læses af teksten
    nul = _svar(payload)
    nul["titler"][0]["p"]["moerk"] = None
    assert ai.valider(json.dumps(nul), b)[("movie", 1)]["marks"]["moerk"] is None   # "ved ikke" er gyldigt

    def afvist(aendr, tekst):
        d = _svar(payload)
        aendr(d)
        with pytest.raises(ValueError, match=tekst):
            ai.valider(json.dumps(d), b)
    afvist(lambda d: d["titler"].pop(), "mangler i svaret")
    afvist(lambda d: d["titler"][0]["p"].update(moerk=0.5), "ikke på skalaen")
    afvist(lambda d: d["titler"][0]["p"].update(moerk="høj"), "ikke et tal")
    afvist(lambda d: d["titler"][0]["p"].pop("moerk"), "punktet moerk mangler")
    afvist(lambda d: d["titler"][1].update(kendskab=2), "kendskab")
    afvist(lambda d: d["titler"][1].update(beskrivelse=" "), "beskrivelsen mangler")
    afvist(lambda d: d["titler"][0]["a"].pop("dyr"), "punktet dyr mangler")
    with pytest.raises(ValueError, match="ikke JSON"):
        ai.valider("Det kan jeg ikke svare på.", b)


def test_ingen_ai_foer_en_model_er_valgt(aiset, client):
    d = client.get("/api/buddy/ai").json()
    assert d["noegle"] is True and d["indst"]["model"] == "" and d["indst"]["ai"] is True
    assert (d["indst"]["loft_dag"], d["indst"]["loft_md"], d["indst"]["loft_nat"]) == (25, 150, 500)
    assert d["tal"]["maerket"] == 0 and d["tal"]["mangler"] == 2 and d["log"] == []
    assert client.post("/api/buddy/ai/maerk").status_code == 400
    assert NOEGLE not in client.get("/api/buddy/ai").text and NOEGLE not in client.get("/api/buddy").text


def test_natjobbet_maerker_med_den_valgte_model(aiset, client):
    assert _vaelg(client)["model"] == "claude-haiku-5-5"
    res = buddy.koer()
    assert res["ai"] == 2 and [m for m, _ in aiset["kald"]] == ["claude-haiku-5-5"] * 2      # ét kald for filmen, ét for serien
    k = client.get("/api/buddy").json()
    assert k["koersler"][0]["status"] == "ok" and "2 mærket af AI (0,01 kr.)" in k["koersler"][0]["fejl"] and k["status"]["maerket"] == 2
    t = _t(client, "movie", 101)
    v = {p["key"]: (p["v"], p["tilstand"]) for p in t["punkter"]}
    assert v["moerk"] == (0.3, "ai_sat") and v["komedie"] == (1, "tmdb") and v["sand_historie"] == (0.3, "ai_sat")
    assert t["ai"]["model"] == "claude-haiku-5-5" and t["ai"]["kendskab"] == 0.9 and t["ai"]["beskrivelse"] == "En kort beskrivelse."
    assert (t["ai"]["prompt_version"], t["ai"]["katalog_version"]) == (ai.PROMPT_VERSION, katalog.KATALOG_VERSION)
    assert {e["navn"]: e["v"] for e in t["ai"]["ekstra"]} == {"Kult": 0.6, "Kendt i Danmark": 1} and len(t["ai"]["advarsler"]) == 5
    s = {p["key"]: (p["v"], p["tilstand"]) for p in _t(client, "tv", 201)["punkter"]}
    assert s["gys"] == (0.3, "ai_sat") and s["action"] == (0, "tmdb")                         # serien har ikke den sammenlagte genre: TMDB's 0 står
    d = client.get("/api/buddy/ai").json()
    log = d["log"]
    assert len(log) == 2 and all(x["formaal"] == "maerkning" and x["udbyder"] == "anthropic" and x["fejl"] == "" and x["forsoeg"] == 1 for x in log)
    assert log[0]["tokens_ind"] == 4000 and abs(log[0]["pris_kr"] - (4000 * 0.10 + 1000 * 0.50) / 1e6 * 7) < 1e-9
    assert abs(d["forbrug"]["dag"] - 2 * log[0]["pris_kr"]) < 1e-9 and d["tal"]["maerket"] == 2 and d["tal"]["mangler"] == 0
    aiset["kald"].clear()
    buddy.koer()
    assert aiset["kald"] == []                                                               # mærkede titler mærkes ikke igen af sig selv


def test_afvist_svar_proeves_tre_gange_og_titlen_faar_skylden(aiset, client):
    _vaelg(client)
    aiset["mode"] = "skaev"
    a = buddy.koer_ai()
    assert a["maerket"] == 0 and a["afvist"] == 2 and len(aiset["kald"]) == 6
    d = client.get("/api/buddy/ai").json()
    assert len(d["log"]) == 6 and all("ikke på skalaen" in x["fejl"] for x in d["log"]) and sorted(x["forsoeg"] for x in d["log"]) == [1, 1, 2, 2, 3, 3]
    assert d["forbrug"]["dag"] > 0                                                           # afviste svar koster også
    assert client.get("/api/buddy").json()["koersler"][0]["status"] == "ok"
    buddy.koer_ai()
    buddy.koer_ai()
    aiset["kald"].clear()
    buddy.koer_ai()
    assert aiset["kald"] == [] and client.get("/api/buddy/ai").json()["tal"]["ai_fejl"] == 2  # sat til side efter tre kørsler


def test_ai_svarer_ikke_giver_fejlet_koersel(aiset, client):
    _vaelg(client)
    aiset["mode"] = "401"
    assert buddy.koer_ai() is None and len(aiset["kald"]) == 1                               # forkert nøgle: ingen grund til at prøve igen
    k = client.get("/api/buddy").json()["koersler"][0]
    assert k["status"] == "fejl" and "HTTP 401" in k["fejl"] and NOEGLE not in k["fejl"]
    aiset["mode"], aiset["kald"] = "nede", []
    assert buddy.koer_ai() is None and len(aiset["kald"]) == 6                               # tre forsøg pr. kald, begge kald
    assert client.get("/api/buddy/ai").json()["tal"]["maerket"] == 0


def test_lofter_stopper_maerkningen(aiset, client):
    _vaelg(client, loft_nat=1)
    a = buddy.koer_ai()
    assert a["maerket"] == 1 and len(aiset["kald"]) == 1
    assert buddy.koer_ai()["stop"] == "Loftet på 1 mærkninger pr. døgn er nået" and len(aiset["kald"]) == 1
    _vaelg(client, loft_nat=500, loft_dag=0.001)
    assert client.post("/api/buddy/ai/maerk").json()["detail"] == "Dagsloftet på 0.001 kr. er nået"
    _vaelg(client, loft_dag=25, loft_md=0.001)
    assert "Månedsloftet" in client.post("/api/buddy/ai/maerk").json()["detail"]
    assert buddy.koer()["plex"] == 3 and len(aiset["kald"]) == 1                              # natjobbet kører videre uden AI
    assert "Månedsloftet" in client.get("/api/buddy").json()["koersler"][0]["fejl"]
    assert client.post("/api/buddy/indstillinger", json={"loft_dag": "abc"}).status_code == 400
    assert client.post("/api/buddy/indstillinger", json={"model": "gpt-9"}).status_code == 400


def test_slaa_ai_fra(aiset, client):
    _vaelg(client, ai=False)
    assert client.post("/api/buddy/ai/maerk").json()["detail"] == "AI er slået fra"
    assert client.post("/api/buddy/ai/test").status_code == 400 and client.post("/api/buddy/titel/movie/101/maerk").status_code == 400
    buddy.koer()
    assert aiset["kald"] == [] and client.get("/api/buddy/ai").json()["klar"] == "AI er slået fra"


def test_uden_noegle_bruges_ai_ikke(aiset, client, monkeypatch):
    _vaelg(client)
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    d = client.get("/api/buddy/ai").json()
    assert d["noegle"] is False and "mangler i fangarr.env" in d["klar"]
    buddy.koer()
    assert aiset["kald"] == [] and client.post("/api/buddy/ai/maerk").status_code == 400


def test_maerk_om_kun_naar_der_trykkes(aiset, client, monkeypatch):
    _vaelg(client)
    buddy.koer_ai()
    monkeypatch.setattr(ai, "PROMPT_VERSION", ai.PROMPT_VERSION + 1)
    aiset["kald"].clear()
    buddy.koer_ai()
    assert aiset["kald"] == [] and client.get("/api/buddy/ai").json()["tal"]["foraeldet"] == 2   # forældede mærker bliver stående
    assert client.post("/api/buddy/ai/om").json() == {"antal": 2}
    assert client.get("/api/buddy/ai").json()["tal"]["om"] == 2
    assert buddy.koer_ai()["maerket"] == 2 and _t(client, "movie", 101)["ai"]["prompt_version"] == ai.PROMPT_VERSION
    assert client.get("/api/buddy/ai").json()["tal"]["foraeldet"] == 0


def test_maerk_en_titel_igen(aiset, client):
    assert client.post("/api/buddy/titel/movie/101/maerk").json()["detail"] == "Vælg en model under AI først"
    _vaelg(client)
    t = client.post("/api/buddy/titel/movie/101/maerk").json()
    assert t["ai"]["model"] == "claude-haiku-5-5" and len(aiset["kald"]) == 1
    assert client.post("/api/buddy/titel/movie/404/maerk").status_code == 404                # ingen fakta


def test_modeltest_side_om_side(aiset, client):
    aiset["mode"] = "uenig"
    assert buddy.koer_test() == 4                                                            # 2 titler gennem 2 modeller
    assert [m for m, _ in aiset["kald"]] == ["claude-haiku-5-5"] * 2 + ["claude-sonnet-5-5"] * 2
    r = client.get("/api/buddy/ai/test").json()
    h, s = r["modeller"]
    assert (h["id"], h["titler"], s["titler"]) == ("claude-haiku-5-5", 2, 2) and h["afviste"] == 0
    assert abs(h["pr_1000"] - (4000 * 0.10 + 1000 * 0.50) / 1e6 * 7 * 1000) < 1e-6 and s["pr_1000"] == pytest.approx(h["pr_1000"] * 20)
    assert h["kendskab"] == pytest.approx(0.9) and h["ved_ikke"] == 0
    assert r["enighed"]["ens"] == 0 and r["enighed"]["taet"] == 1                            # 0,3 mod 0,6: ét trin fra hinanden
    g = r["enighed"]                                                                        # 3.18.2: grænser og advarsler for sig
    assert g["graenser"] == {"ens": 0, "taet": 1, "punkter": 10} and g["spaerre"] == 10 and g["spaerre_titler"] == 2 and g["adv"] == 0
    assert sorted(r["titler"][0]["spaerre"]) == sorted(buddy.SPAER) and r["titler"][0]["adv"] == []
    assert len(r["titler"]) == 2 and r["titler"][0]["forskelle"] > 0 and set(r["titler"][0]["svar"]) == set(ai.MODELLER)
    d = client.get("/api/buddy/ai").json()
    assert d["tal"]["maerket"] == 0 and d["har_test"] is True and all(x["formaal"] == "modeltest" for x in d["log"])   # titlernes rigtige mærker er urørt
    assert d["modeller"][0]["pr_titel"] == pytest.approx(h["pr_1000"] / 1000)
    assert "Modeltest: 2 titler gennem 2 modeller" in client.get("/api/buddy").json()["koersler"][0]["fejl"]


def test_to_koersler_kan_ikke_koere_samtidig(aiset, client):
    _vaelg(client)
    rid = buddy._job_start("titler")
    assert buddy.koer_ai() is None and buddy.koer_test() is None and aiset["kald"] == []
    assert client.post("/api/buddy/ai/maerk").status_code == 409
    buddy._job_slut(rid, "afbrudt")


def test_taenkning_er_slaaet_fra_og_et_afbrudt_svar_proeves_ikke_igen(aiset, client):
    """3.18.1: modellerne tænker som standard, og det koster som svar. Haiku: slået fra. Sonnet: laveste trin. Et afbrudt svar prøves ikke igen."""
    _vaelg(client)
    buddy.koer_ai()
    assert aiset["payload"]["thinking"] == {"type": "disabled"} and aiset["payload"]["max_tokens"] == 16000
    assert ai.MODELLER["claude-sonnet-5-5"]["ekstra"] == {"thinking": {"type": "between_tools"}}
    client.post("/api/buddy/ai/om")
    main.kunder.run("UPDATE b_title SET ai_marks=NULL")
    aiset["mode"], aiset["kald"] = "langt", []
    a = buddy.koer_ai()
    assert len(aiset["kald"]) == 2 and a["afvist"] == 2                                      # ét forsøg pr. kald, ikke tre
    assert all("afbrudt" in x["fejl"] for x in client.get("/api/buddy/ai").json()["log"][:2])


def test_katalog_5_eksempler_i_definitionerne():
    """3.18.2: eksempler på Grafisk vold, Fremtid/rummet og Hæsblæsende og en regel om enkeltscener – og de står i prompten."""
    s = ai.system_tekst("movie")
    assert katalog.KATALOG_VERSION == 5
    for tekst in ("fx Inception, Jagten", "fx Gladiator", "fx Kill Bill, The Walking Dead", "er ikke fremtid", "Breaking Bad: højst 0,3", "Tænk på kendte enkeltscener"):
        assert tekst in s, tekst


def test_modeltestens_udvalg_og_pris_siden_seneste_test(aiset, client):
    con = main.db()
    with con:
        for i in range(80):
            f = film(title=f"Film {i}", voteCount=20000 - i, releases={"results": [{"iso_3166_1": "US", "release_dates": [{"certification": "R" if i >= 40 else "PG"}]}]})
            con.execute("INSERT INTO b_title (kind, tmdb, title, i_plex, facts, tmdb_marks, status, created) VALUES ('movie',?,?,1,?,'{}','fakta','x')", (5000 + i, f"Film {i}", titler.dumps(f)))
    con.close()
    T = buddy.test_titler()
    assert len(T) <= buddy.TEST_MAX and sum(t["haard"] for t in T) >= 20 and len({(t["kind"], t["tmdb"]) for t in T}) == len(T)
    main.kunder.run("INSERT INTO b_ai_log (ts, formaal, model, titler, pris_kr, fejl) VALUES ('2026-12-04 23:00:00','modeltest','claude-haiku-5-5',5,5.0,'')")
    main.kv_set("buddy_test_log", str(buddy._log_id()))
    assert client.get("/api/buddy/ai").json()["modeller"][0]["pr_titel"] is None            # det gamle, dyre kald tæller ikke med


def test_titler_kan_vises_efter_maerkning(aiset, client):
    """3.18.3: fanen Titler kan vise de mærkede (seneste først), dem med lavt kendskab, dem der mangler, og dem AI'en har afvist."""
    L = lambda vis: client.get(f"/api/buddy/titler?vis={vis}").json()
    assert L("maerket")["antal"] == 0 and L("ikke_maerket")["antal"] == 2
    _vaelg(client, loft_nat=1)
    buddy.koer_ai()
    m = L("maerket")
    assert m["antal"] == 1 and m["titler"][0]["maerket"] == 1 and m["titler"][0]["kendskab"] == 0.9 and m["titler"][0]["model"] == "claude-haiku-5-5"
    assert L("ikke_maerket")["antal"] == 1 and L("lavt")["antal"] == 0 and L("")["antal"] == 3
    main.kunder.run("UPDATE b_title SET kendskab=0.2 WHERE ai_marks IS NOT NULL")
    assert L("lavt")["antal"] == 1
    _vaelg(client, loft_nat=500)
    aiset["mode"] = "skaev"
    buddy.koer_ai()
    a = L("ai_fejl")
    assert a["antal"] == 1 and a["titler"][0]["ai_fejl"] == 1 and a["titler"][0]["maerket"] == 0
