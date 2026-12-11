"""3.45.0: Buddy som assistent, etape 1b – vejledninger og drift, fejlmelding, dansk tale, indhold på titelopslaget og blindtesten. Alt er opdigtet."""
import json
import pathlib
import sys

from app import main
from app.buddy import ai, chat, chat_test, motor
from test_53_buddy_smag import H, JESPER, _kat, c  # noqa: F401
from test_63_buddy_chat import _ai, _fakta, _model, k  # noqa: F401

ROD = pathlib.Path(__file__).resolve().parent.parent


def test_udtraekket_af_guiden_passer_til_guiden():
    sys.path.insert(0, str(ROD / "scripts"))
    import buddy_vejledninger
    nu = buddy_vejledninger.udtraek((ROD / "nyt-login" / "guide.html").read_text(encoding="utf-8"))
    assert nu == json.loads((ROD / "app" / "buddy" / "vejledninger.json").read_text(encoding="utf-8")), "kør: python3 scripts/buddy_vejledninger.py"
    assert len(nu) > 15 and not any("<" in x["tekst"] or "{" in x["tekst"] for x in nu)


def test_hjaelp_finder_afsnit_og_drift(k, monkeypatch):
    monkeypatch.setitem(chat.D, "drift", lambda: [{"name": "Plex", "state": "up"}, {"name": "IPTV", "state": "down"}])
    r = chat.hjaelp({"emne": "billedet hakker helt vildt på mit samsung tv"})
    assert r["afsnit"][0]["overskrift"].startswith("Billedet hakker") and r["drift"] == {"alt_ok": False, "nede": ["IPTV"]}
    assert "Plex på alle dine skærme" in [a["overskrift"] for a in chat.hjaelp({"emne": "plex på mit nye lg tv"})["afsnit"]]
    monkeypatch.setitem(chat.D, "drift", lambda: {"error": "x"})
    r = chat.hjaelp({"emne": "qwertyuiop"})
    assert r["afsnit"] == [] and r["note"] and r["drift"] == {"ukendt": True}
    assert chat.hjaelp(None)["afsnit"] == []


def test_fejl_udkast_kun_paa_titler_i_biblioteket(k):
    r = chat.fejl_udkast({"titel": "komedie 4", "problem": "tekster", "beskrivelse": "  bagud   på afsnit 4 "})
    assert r["udkast"] == {"id": "movie:104", "titel": "Komedie 4", "aar": "2015", "problem": "tekster", "problem_tekst": "Undertekster", "tekst": "bagud på afsnit 4"}
    assert chat.fejl_udkast({"titel": "komedie 4", "problem": "findes ikke"})["udkast"]["problem"] == "andet"
    assert "udkast" not in chat.fejl_udkast({"titel": "Findes slet ikke", "problem": "lyd"})


def test_dansk_tale_og_lydspor_fra_plex(k, monkeypatch):
    cl, pid = k
    for t in (104, 105, 106):                        # tre familiefilm; 103 er dansk i forvejen
        main.kunder.run("UPDATE b_title SET plex_key=?, tmdb_marks=json_set(tmdb_marks,'$.familie',1) WHERE kind='movie' AND tmdb=?", (str(t), t))
    main.kunder.run("UPDATE b_title SET plex_key='1' WHERE kind='movie' AND tmdb=1")        # en krimi: ikke familie, hentes ikke
    kald = []

    def plex(sti, **kw):
        kald.append(sti)
        if sti.endswith("/105"):
            raise RuntimeError("Plex svarer ikke")
        spor = {"104": [("da", ""), ("en", "")], "106": [("", "eng")]}[sti.rsplit("/", 1)[1]]
        return {"Metadata": [{"Media": [{"Part": [{"Stream": [{"streamType": 2, "languageTag": a, "languageCode": b} for a, b in spor] + [{"streamType": 3, "languageTag": "da"}]}]}]}]}
    monkeypatch.setitem(chat.D, "plex_get", plex)
    assert chat.lyd_status()["familietitler"] == 3 and chat.lyd_status()["kendt"] == 0
    assert chat.lyd_koer() == 2 and sorted(kald) == ["/library/metadata/104", "/library/metadata/105", "/library/metadata/106"]
    st = chat.lyd_status()
    assert st["kendt"] == 2 and st["dansk"] == 1 and st["fejl"] == 1 and not st["koerer"]
    assert chat.lyd_koer() == 0                                                # kun den, der fejlede, prøves igen – og fejler igen
    motor._C["stempel"] = None
    r = chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "dansk_tale": True, "antal": 6})
    assert {x["tmdb"] for x in r["titler"]} == {103, 104} and all(x["dansk_tale"] for x in r["titler"]) and r["krav"]["dansk_tale"] is True
    alle = {x["tmdb"]: x["dansk_tale"] for x in chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "boern": False, "antal": 6, "max_minutter": 200})["titler"]}
    assert alle.get(106, False) is False                                       # kendt lydspor uden dansk: nej – ukendt: None
    assert cl.get("/api/buddy/chat/lyd").json()["kendt"] == 2


def test_familiefilm_holdes_tilbage_og_korte_specials_er_ikke_film(k):
    cl, pid = k
    main.kunder.run("UPDATE b_title SET tmdb_marks=json_set(tmdb_marks,'$.familie',1) WHERE kind='movie' AND tmdb IN (101,102,103)")
    _fakta(105, spilletid=35)
    motor._C["stempel"] = None
    r = chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "max_minutter": 120, "antal": 2})
    assert r["titler"][0]["tmdb"] == 104 and len(r["titler"]) == 2 and r["fundet"] == 4            # 105 er en special på 35 min.; familiefilmene ligger sidst
    r = chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "max_minutter": 120, "antal": 1})
    assert [x["tmdb"] for x in r["titler"]] == [104]
    assert 105 in {x["tmdb"] for x in chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "max_minutter": 45, "antal": 6})["titler"]}
    # nævner kunden familie, holdes de ikke tilbage
    r = chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie", "familie"], "antal": 6})
    assert {x["tmdb"] for x in r["titler"]} == {101, 102, 103}


def test_indhold_paa_titelopslaget(k):
    _ai(104, vold=0.7, uhygge=0.4)
    main.kunder.run("UPDATE b_title SET advarsler=? WHERE kind='movie' AND tmdb=104", (json.dumps({"dyr": 0.8, "had": 0.1}),))
    motor._C["stempel"] = None
    x = chat.tjek_titel(JESPER, {"titel": "Komedie 4"})["titler"][0]
    assert x["indhold"] == {"vold": "tydeligt", "uhygge": "lidt", "tung": "nej", "sex": "nej", "sprog": "nej"} and x["advarsler"] == ["dyr"]
    assert chat.tjek_titel(JESPER, {"titel": "Komedie 2"})["titler"][0]["indhold"]["vold"] == "ukendt"
    assert "indhold" not in chat.soeg_bibliotek(JESPER, 0, {"genrer": ["komedie"]})["titler"][0]


def test_samtale_med_hjaelp_og_udkast(k, monkeypatch):
    cl, pid = k
    monkeypatch.setitem(chat.D, "drift", lambda: [{"name": "Plex", "state": "up"}])
    sendt = _model(monkeypatch, ("kald", "hjaelp", {"emne": "undertekster bagud"}), ("kald", "fejl_udkast", {"titel": "Komedie 4", "problem": "tekster", "beskrivelse": "afsnit 4"}),
                   "Jeg har lavet et udkast til en fejlmelding.")
    r = chat.svar(JESPER, pid, "underteksterne er bagud på komedie 4")
    assert r["udkast"]["titel"] == "Komedie 4" and [o["navn"] for o in r["opslag"]] == ["hjaelp", "fejl_udkast"] and r["kort"] == []
    assert '"alt_ok": true' in sendt[1]["messages"][-1]["content"][0]["content"]
    _model(monkeypatch, ("kald", "konto", {}), "Du har 5 point.")
    assert chat.svar(JESPER, pid, "point?")["opslag"][0]["fundet"] is None


def test_blindtesten(k, monkeypatch):
    cl, pid = k
    monkeypatch.setattr(chat_test, "SPOERGSMAAL", ["første spørgsmål", "andet spørgsmål"])
    monkeypatch.setitem(ai.D, "ai_post", lambda payload, key: (200, {"stop_reason": "end_turn", "usage": {"input_tokens": 1000, "output_tokens": 50},
                                                                      "content": [{"type": "text", "text": "Svar fra " + payload["model"]}]}))
    foer = chat.brugt_i_dag(JESPER)
    runde = chat_test.start(JESPER, pid, vent=True)
    assert runde and chat_test.JOB["naaet"] == 4 and not chat_test.JOB["koerer"] and chat.brugt_i_dag(JESPER) == foer          # tæller ikke i døgnloftet
    j = cl.get("/api/buddy/chat/test").json()
    assert j["runde"] == runde and len(j["par"]) == 2 and "facit" not in j
    assert not any("model" in p[b] or "kr" in p[b] for p in j["par"] for b in "AB")                    # blindt: intet modelnavn, ingen pris
    assert all({p["A"]["tekst"], p["B"]["tekst"]} == {"Svar fra claude-haiku-5-5", "Svar fra claude-sonnet-5-5"} for p in j["par"])
    a1 = j["par"][0]["A"]["tekst"].replace("Svar fra ", "")
    assert cl.post("/api/buddy/chat/test/dom", json={"runde": runde, "nr": 1, "dom": {"bedst": "A", "B": ["krav", "vrøvl"], "A": []}}).json() == {"ok": True}
    assert cl.post("/api/buddy/chat/test/dom", json={"runde": runde, "nr": 2, "dom": {"bedst": "lige"}}).status_code == 200
    assert cl.post("/api/buddy/chat/test/dom", json={"runde": runde, "nr": 9, "dom": {"bedst": "A"}}).status_code == 404
    f = cl.get("/api/buddy/chat/test?facit=1").json()
    assert f["doemt"] == 2 and f["facit"]["lige"] == 1 and f["par"][0]["dom"] == {"bedst": "A", "A": [], "B": ["krav"]} and f["par"][0]["A"]["model"] == a1
    tal = {m["model"]: m for m in f["facit"]["modeller"]}
    assert tal[a1]["bedst"] == 1 and tal[a1]["krav"] == 0 and sum(m["krav"] for m in tal.values()) == 1 and all(m["svar"] == 2 and m["kr_pr_svar"] > 0 for m in tal.values())
    assert cl.post("/api/buddy/chat/test", json={"pid": 987654}).status_code == 404


# ---------------------------------------------------------------- 3.46.0: rettelser efter blindtest 1

def _serie(tmdb, titel, afsnit, minutter, saesoner=1):
    _kat(tmdb, kind="tv", titel=titel, stemmer=2000, krimi=1)
    r = main.kunder.one("SELECT facts FROM b_title WHERE kind='tv' AND tmdb=?", (tmdb,))
    f = json.loads(r["facts"])
    f.update(afsnit=afsnit, saesoner=saesoner, spilletid=minutter)
    main.kunder.run("UPDATE b_title SET facts=? WHERE kind='tv' AND tmdb=?", (json.dumps(f), tmdb))


def test_serie_der_kan_naas_paa_en_weekend(k):
    cl, pid = k
    _serie(501, "Kort serie", 5, 50)                 # 4,2 timer
    _serie(502, "Lang serie", 62, 47, 5)             # 48,6 timer
    _serie(503, "Ukendt længde", 6, None)            # antal afsnit kendes, længden ikke
    motor._C["stempel"] = None
    chat._SER["at"] = 0
    r = chat.soeg_bibliotek(JESPER, pid, {"max_timer_i_alt": 5, "max_minutter": 30, "antal": 6})
    assert [x["tmdb"] for x in r["titler"]] == [501] and r["krav"] == {"type": "serie", "max_timer_i_alt": 5.0}
    assert r["titler"][0]["afsnit"] == 5 and r["titler"][0]["timer_i_alt"] == 4.2 and r["titler"][0]["saesoner"] == 1
    assert {x["tmdb"] for x in chat.soeg_bibliotek(JESPER, pid, {"max_afsnit": 6, "antal": 6})["titler"]} == {501, 503}
    x = chat.tjek_titel(JESPER, {"titel": "Ukendt længde"})["titler"][0]
    assert x["afsnit"] == 6 and "timer_i_alt" not in x
    st = cl.get("/api/buddy/chat/lyd").json()
    assert st["serier"] == 3 and st["serier_afsnit"] == 3 and st["serier_timer"] == 2
    assert chat.soeg_bibliotek(JESPER, pid, {"max_timer_i_alt": "mange"})["titler"]


def test_kort_siger_om_titlen_kan_oenskes(k):
    x = chat.tjek_titel(JESPER, {"titel": "Komedie 4"})["titler"][0]
    assert x["kan_oenskes"] is False and "Skal ikke ønskes" in x["tilstand_tekst"] and "pris_point" not in x
    y = chat.tjek_titel(JESPER, {"titel": "Ude i byen"})["titler"][0]
    assert y["kan_oenskes"] is True and y["pris_point"] == 12
    for ord in ("kan IKKE ønskes", "Slå op, før du spørger", "opslag, felt", "når tallet står i opslaget"):
        assert ord in chat.SYSTEM


def test_kontrolrunde_med_en_model(k, monkeypatch):
    cl, pid = k
    monkeypatch.setattr(chat_test, "SPOERGSMAAL", ["første", "andet"])
    monkeypatch.setitem(ai.D, "ai_post", lambda payload, key: (200, {"stop_reason": "end_turn", "usage": {"input_tokens": 1000, "output_tokens": 50},
                                                                      "content": [{"type": "text", "text": "Svar fra " + payload["model"]}]}))
    runde = chat_test.start(JESPER, pid, vent=True, model="claude-haiku-5-5")
    assert chat_test.JOB["i_alt"] == 2 and chat_test.JOB["naaet"] == 2
    j = cl.get("/api/buddy/chat/test").json()
    assert j["runde"] == runde and j["en_model"] and len(j["par"]) == 2 and all("B" not in p and p["A"]["model"] == "claude-haiku-5-5" for p in j["par"])
    cl.post("/api/buddy/chat/test/dom", json={"runde": runde, "nr": 1, "dom": {"bedst": "ok"}})
    cl.post("/api/buddy/chat/test/dom", json={"runde": runde, "nr": 2, "dom": {"bedst": "nej", "A": ["opdigtet"]}})
    f = cl.get("/api/buddy/chat/test").json()
    assert f["doemt"] == 2 and [(m["model"], m["bedst"], m["opdigtet"], m["svar"]) for m in f["facit"]["modeller"]] == [("claude-haiku-5-5", 1, 1, 2)]


# ---------------------------------------------------------------- 3.47.0: rettelser efter kontrolrunden

def test_hjaelpesvar_faar_link_til_guiden(k, monkeypatch):
    cl, pid = k
    monkeypatch.setitem(chat.D, "drift", lambda: [{"name": "Plex", "state": "up"}])
    r = chat.hjaelp({"emne": "billedet hakker"})
    assert r["afsnit"][0]["sted_i_guiden"] == "#hjaelp-1"
    _model(monkeypatch, ("kald", "hjaelp", {"emne": "plex på lg tv"}), "1. Åbn tv'ets app-butik.\n2. Søg efter Plex.\nGUIDE: #app, #findes-ikke")
    s = chat.svar(JESPER, pid, "hvordan får jeg plex på mit lg tv")
    assert s["tekst"] == "1. Åbn tv'ets app-butik.\n2. Søg efter Plex." and s["links"] == [{"overskrift": "Plex på alle dine skærme", "sted": "#app"}]
    _model(monkeypatch, ("kald", "hjaelp", {"emne": "billedet hakker"}), "Luk appen helt.")          # glemmer linjen: bedste afsnit linkes alligevel
    assert chat.svar(JESPER, pid, "det hakker")["links"] == [{"overskrift": "Billedet hakker eller står og tænker", "sted": "#hjaelp"}]
    _model(monkeypatch, "Hej.")
    assert "links" not in chat.svar(JESPER, pid, "hej")
    assert "nummereret liste" in chat.SYSTEM and "GUIDE:" in chat.SYSTEM


def test_kortet_kommer_med_naar_en_titel_er_slaaet_op(k, monkeypatch):
    cl, pid = k
    _model(monkeypatch, ("kald", "tjek_titel", {"titel": "Komedie 4"}), "Ja, den ligger klar.")
    assert [x["tmdb"] for x in chat.svar(JESPER, pid, "har i komedie 4")["kort"]] == [104]
    x = chat.tjek_titel(JESPER, {"titel": "Komedie 4"})["titler"][0]
    assert "blod" in x["indhold_note"]


def test_konto_uden_point_og_betaling_siger_det(k, monkeypatch):
    monkeypatch.setitem(chat.D, "konto", lambda uid: {"status": "kunde", "kind": "egen", "points": None, "payments": {"next": None}, "subscription": {}, "wishes": []})
    r = chat.konto(JESPER)
    assert "point" not in r and "bruger ikke point" in r["point_note"] and "uden betaling" in r["betaling_note"]
    monkeypatch.setitem(chat.D, "konto", lambda uid: {"status": "kunde", "kind": "kunde", "points": {"balance": 0}, "payments": {"next": None}, "subscription": {}, "wishes": []})
    r = chat.konto(JESPER)
    assert r["point"] == 0 and "ingen kommende betaling" in r["betaling_note"]


def test_dokumentarer_holdes_tilbage_og_laengden_tages_fra_plex(k):
    cl, pid = k
    main.kunder.run("UPDATE b_title SET tmdb_marks=json_set(tmdb_marks,'$.dokumentar',1) WHERE kind='movie' AND tmdb IN (1,2,3)")
    motor._C["stempel"] = None
    r = chat.soeg_bibliotek(JESPER, pid, {"genrer": ["krimi"], "antal": 3, "ogsaa_sete": True})
    assert not {1, 2, 3} & {x["tmdb"] for x in r["titler"]} and r["fundet"] >= 10
    assert {1, 2, 3} == {x["tmdb"] for x in chat.soeg_bibliotek(JESPER, pid, {"genrer": ["krimi", "dokumentar"], "antal": 3, "ogsaa_sete": True})["titler"]}
    # Plex' egne tal vinder over TMDB's
    _serie(601, "Serie i Plex", 40, None, 4)
    from app.buddy import titler
    main.buddy._gem_plex(1, {"title": "Serier"}, [{"kind": "tv", "tmdb": 601, "title": "Serie i Plex", "year": 2020, "plex_key": "9", "plex_afsnit": 6, "plex_saesoner": 1, "plex_min": 45}])
    motor._C["stempel"] = None
    chat._SER["at"] = 0
    x = chat.tjek_titel(JESPER, {"titel": "Serie i Plex"})["titler"][0]
    assert (x["afsnit"], x["saesoner"], x["timer_i_alt"]) == (6, 1, 4.5)
    assert titler is not None


# ---------------------------------------------------------------- 3.47.1

def test_det_sete_staar_i_opslaget_og_pointshoppen_faar_en_knap(k, monkeypatch):
    cl, pid = k
    from test_56_buddy_bud import _svar
    assert chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"]})["det_sete"]      # ordlyden afhænger af, om der er historik
    _svar(pid, m103="set")
    r = chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "antal": 6})
    assert "sorteret fra" in r["det_sete"] and r["sete_sprunget_over"] >= 1 and 103 not in {x["tmdb"] for x in r["titler"]}
    assert "bad om det" in chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "ogsaa_sete": True})["det_sete"]
    _model(monkeypatch, ("kald", "soeg_bibliotek", {"genrer": ["komedie"]}), "Her er noget, I ikke har set.")
    assert "sete sprunget over" in chat.svar(JESPER, pid, "en komedie")["opslag"][0]["note"]
    # kontoen: knap til pointshoppen og Min konto – men kun når kontoen bruger point
    _model(monkeypatch, ("kald", "konto", {}), "Du har 5 point.")
    assert chat.svar(JESPER, pid, "point?")["handlinger"] == [{"type": "pointshop", "tekst": "Køb point"}, {"type": "minkonto", "tekst": "Se Min konto"}]
    monkeypatch.setitem(chat.D, "konto", lambda uid: {"status": "kunde", "kind": "egen", "points": None, "payments": {"next": None}, "subscription": {}, "wishes": []})
    _model(monkeypatch, ("kald", "konto", {}), "Kontoen bruger ikke point.")
    assert chat.svar(JESPER, pid, "point?")["handlinger"] == [{"type": "minkonto", "tekst": "Se Min konto"}]
    # mangler kunden point til en titel, kommer knappen også (12 point, har 5)
    _model(monkeypatch, ("kald", "tjek_titel", {"titel": "Ude i byen"}), "Den kan ønskes for 12 point.\nKORT: movie:777")
    assert chat.svar(JESPER, pid, "ude i byen?")["handlinger"] == [{"type": "pointshop", "tekst": "Køb point"}]
    _model(monkeypatch, "Hej.")
    assert "handlinger" not in chat.svar(JESPER, pid, "hej")


# ---------------------------------------------------------------- 3.47.2

def test_korte_serier_er_ikke_dokumentarer_og_pointknappen_kun_ved_point(k, monkeypatch):
    cl, pid = k
    _serie(701, "Kort dokumentar", 3, 30)
    _serie(702, "Kort krimiserie", 4, 45)
    main.kunder.run("UPDATE b_title SET tmdb_marks=json_set(tmdb_marks,'$.dokumentar',1), facts=json_set(facts,'$.bedoemmelse',9.5,'$.stemmer',9000) WHERE kind='tv' AND tmdb=701")
    motor._C["stempel"] = None
    chat._SER["at"] = 0
    r = chat.soeg_bibliotek(JESPER, pid, {"type": "serie", "max_timer_i_alt": 5, "antal": 1, "ogsaa_sete": True})
    assert [x["tmdb"] for x in r["titler"]] == [702]                               # dokumentaren er bedre bedømt, men holdes tilbage
    r = chat.soeg_bibliotek(JESPER, pid, {"type": "serie", "max_timer_i_alt": 5, "genrer": ["dokumentar"], "antal": 1, "ogsaa_sete": True})
    assert [x["tmdb"] for x in r["titler"]] == [701]
    _model(monkeypatch, ("kald", "konto", {}), "Din film er klar.")
    assert chat.svar(JESPER, pid, "jeg ønskede en film i går, er den klar?")["handlinger"] == [{"type": "minkonto", "tekst": "Se Min konto"}]
    assert "kun kan se denne profils smag" in chat.SYSTEM


# ---------------------------------------------------------------- 3.47.3

def test_tv_programmer_kommer_sidst_og_tom_ai_konto_giver_besked(k, monkeypatch):
    cl, pid = k
    _serie(801, "Byg et sommerhus", 8, 29)           # TMDB kalder den reality; vores dokumentar-mærke rammer den ikke
    _serie(802, "Kort drama", 5, 55)
    main.kunder.run("UPDATE b_title SET facts=json_set(facts,'$.genrer',json('[10764]'),'$.bedoemmelse',9.8,'$.stemmer',9000) WHERE kind='tv' AND tmdb=801")
    motor._C["stempel"] = None
    chat._SER["at"] = chat._FAK["at"] = 0
    r = chat.soeg_bibliotek(JESPER, pid, {"type": "serie", "max_timer_i_alt": 5, "antal": 6, "ogsaa_sete": True})
    ids = [x["tmdb"] for x in r["titler"]]
    assert ids.index(802) < ids.index(801) and ids[-1] == 801              # med, men sidst
    r = chat.soeg_bibliotek(JESPER, pid, {"type": "serie", "max_timer_i_alt": 5, "antal": 1, "genrer": ["dokumentar"], "ogsaa_sete": True})
    assert r["titler"] == [] or r["titler"][0]["tmdb"] != 802              # beder kunden om dokumentar, holdes de ikke tilbage
    # tom konto hos Anthropic: én besked, og én når det virker igen
    sendt = []
    monkeypatch.setitem(chat.D, "telegram", sendt.append)
    _model(monkeypatch, (400, {"error": {"message": "Your credit balance is too low to access the Anthropic API."}}))
    assert "kan ikke svare" in chat.svar(JESPER, pid, "hej")["tekst"]
    _model(monkeypatch, (400, {"error": {"message": "Your credit balance is too low to access the Anthropic API."}}))
    chat.svar(JESPER, pid, "hej igen")
    assert len(sendt) == 1 and "løbet tør" in sendt[0]
    _model(monkeypatch, "Hej.")
    chat.svar(JESPER, pid, "hej")
    _model(monkeypatch, "Hej.")
    chat.svar(JESPER, pid, "hej")
    assert len(sendt) == 2 and "virker igen" in sendt[1]


# ---------------------------------------------------------------- 3.47.4

def test_julekalendere_vises_kun_naar_kunden_naevner_jul(k):
    cl, pid = k
    _serie(901, "Jul i kommunen", 24, 10)
    _serie(902, "Nissebanden", 24, 12)
    _serie(903, "Julie", 6, 40)                       # "Julie" er ikke jul
    _serie(904, "Vinterdrama", 6, 40)
    main.kunder.run("UPDATE b_title SET facts=json_set(facts,'$.noegleord',json(?)) WHERE kind='tv' AND tmdb=904", (json.dumps(["Advent Calendar"]),))
    motor._C["stempel"] = None
    chat._SER["at"] = chat._FAK["at"] = chat._JUL["at"] = 0
    fund = {x["tmdb"] for x in chat.soeg_bibliotek(JESPER, pid, {"type": "serie", "max_timer_i_alt": 6, "antal": 6, "ogsaa_sete": True})["titler"]}
    assert 903 in fund and not {901, 902, 904} & fund
    r = chat.soeg_bibliotek(JESPER, pid, {"type": "serie", "max_timer_i_alt": 6, "antal": 6, "jul": True, "ogsaa_sete": True})
    assert {901, 902, 904} <= {x["tmdb"] for x in r["titler"]} and 903 not in {x["tmdb"] for x in r["titler"]} and r["krav"]["jul"] is True    # 3.55.0: jul er et krav
    assert chat.tjek_titel(JESPER, {"titel": "Nissebanden"})["titler"][0]["tmdb"] == 902          # en bestemt titel kan altid slås op
