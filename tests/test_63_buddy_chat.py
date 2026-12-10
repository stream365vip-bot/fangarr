"""3.44.0: Buddy som assistent, etape 1a – motoren i Fangarr. AI'en er efterlignet; alle titler og konti er opdigtede."""
import datetime
import json

import pytest

from app import main
from app.buddy import ai, chat, motor
from test_53_buddy_smag import H, JESPER, c  # noqa: F401
from test_56_buddy_bud import _svar  # noqa: F401


def _fakta(tmdb, **f):
    r = main.kunder.one("SELECT facts FROM b_title WHERE kind='movie' AND tmdb=?", (tmdb,))
    d = json.loads(r["facts"])
    d.update(f)
    main.kunder.run("UPDATE b_title SET facts=? WHERE kind='movie' AND tmdb=?", (json.dumps(d), tmdb))


def _ai(tmdb, **m):
    r = main.kunder.one("SELECT ai_marks FROM b_title WHERE kind='movie' AND tmdb=?", (tmdb,))
    d = json.loads(r["ai_marks"])
    d.update(m)
    main.kunder.run("UPDATE b_title SET ai_marks=? WHERE kind='movie' AND tmdb=?", (json.dumps(d), tmdb))


@pytest.fixture()
def k(c, monkeypatch):  # noqa: F811
    for t in ("b_chat", "b_chat_msg"):
        main.kunder.run(f"DELETE FROM {t}")
    for i in range(1, 11):                               # komedier: 101-105 er korte, 106-110 lange; alle uden vold undtagen 101 (voldsom) og 102 (ukendt)
        _fakta(100 + i, spilletid=90 if i <= 5 else 140)
        _ai(100 + i, vold=0, uhygge=0, tung=0, sex=0, sprog=0)
    _ai(101, vold=0.8)
    main.kunder.run("UPDATE b_title SET ai_marks=? WHERE kind='movie' AND tmdb=102",
                    (json.dumps({a: b for a, b in json.loads(main.kunder.one("SELECT ai_marks FROM b_title WHERE tmdb=102")["ai_marks"]).items() if a != "vold"}),))
    _fakta(103, sprog="da")
    main.kunder.run("UPDATE b_title SET beskrivelse='En opdigtet komedie om en bager.' WHERE kind='movie' AND tmdb=104")
    motor._C["stempel"] = None
    from app.buddy import profil
    profil._rate.clear()
    pid = c.post("/api/konto/find/profil", json={"uid": JESPER, "hvad": "opret", "navn": "Jesper"}, headers=H).json()["id"]
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x" * 30)
    monkeypatch.setitem(chat.D, "find", {"search": lambda q: {"results": [{"type": "movie", "id": 777, "title": "Ude i byen", "year": "2024"},
                                                                         {"type": "movie", "id": 778, "title": "Ude i byen 2", "year": "2026"}]},
                                         "status": lambda uid, kind, tmdb: chat.kort_fra_find(
                                             {"type": kind, "id": tmdb, "title": "Ude i byen", "year": "2024", "runtime": 101, "state": "kan", "rating": 7.1},
                                             {"found": True}, {"points": {"film": 12, "balance": 5}, "eta": 240, "dansk": True})})
    monkeypatch.setitem(chat.D, "konto", lambda uid: {"status": "kunde", "first_name": "Hemmelig", "points": {"balance": 5},
                                                       "payments": {"next": {"text": "1. januar", "amount": 99}}, "subscription": {"status": "aktiv", "cycle": "hver måned"},
                                                       "wishes": [{"title": "Ønsket film", "year": "2025", "status": "paavej", "requester": "Hemmelig"}]})
    return c, pid


def _model(monkeypatch, *trin):
    """Efterlignet AI: hvert trin er enten ("kald", navn, input) eller en sluttekst. Det, AI'en fik sendt, gemmes i listen, der returneres."""
    sendt, kø = [], list(trin)

    def _post(payload, key):
        sendt.append(json.loads(json.dumps(payload)))
        t = kø.pop(0)
        if isinstance(t, tuple) and t[0] == "kald":
            return 200, {"stop_reason": "tool_use", "usage": {"input_tokens": 900, "output_tokens": 40},
                         "content": [{"type": "tool_use", "id": "tu%d" % len(sendt), "name": t[1], "input": t[2]}]}
        if isinstance(t, tuple):
            return t
        if callable(t):
            t = t(sendt[-1])
        return 200, {"stop_reason": "end_turn", "usage": {"input_tokens": 1200, "output_tokens": 60}, "content": [{"type": "text", "text": t}]}
    monkeypatch.setitem(ai.D, "ai_post", _post)
    return sendt


def test_krav_haandhaeves_af_koden(k):
    cl, pid = k
    r = chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "max_minutter": 120, "antal": 6})
    assert {x["tmdb"] for x in r["titler"]} == {101, 102, 103, 104, 105} and r["fundet"] == 5 and r["krav"]["type"] == "film"
    assert all(x["minutter"] == 90 and x["tilstand"] == "plex" and x["id"] == "movie:%d" % x["tmdb"] for x in r["titler"])
    assert next(x for x in r["titler"] if x["tmdb"] == 104)["linje"] == "En opdigtet komedie om en bager."
    # "ikke voldsomt": både den voldsomme og den, vi ikke ved noget om, falder fra
    r = chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "max_minutter": 120, "undgaa": ["vold"], "antal": 6})
    assert {x["tmdb"] for x in r["titler"]} == {103, 104, 105}
    assert [x["tmdb"] for x in chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "sprog": "dansk"})["titler"]] == [103]
    assert chat.soeg_bibliotek(JESPER, pid, {"genrer": ["western"]}) ["titler"] == []
    assert {x["tmdb"] for x in chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "min_minutter": 130, "antal": 6})["titler"]} == {106, 107, 108, 109, 110}
    # ukendte nøgler og skæve tal vælter ikke noget
    assert chat.soeg_bibliotek(JESPER, pid, {"genrer": ["findes_ikke"], "antal": "mange", "max_minutter": "x"})["titler"]
    assert chat.soeg_bibliotek(JESPER, pid, None)["titler"]


def test_det_sete_springes_over_og_ligner(k):
    cl, pid = k
    _svar(pid, m103="set", m104="elsker")
    r = chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "max_minutter": 120, "antal": 6})
    assert {x["tmdb"] for x in r["titler"]} == {101, 102, 105}
    assert {103, 104} <= {x["tmdb"] for x in chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "max_minutter": 120, "antal": 6, "ogsaa_sete": True})["titler"]}
    r = chat.soeg_bibliotek(JESPER, pid, {"ligner": "krimi 1", "antal": 4})
    assert r["titler"] and all(x["titel"].startswith("Krimi") and x["tmdb"] != 1 for x in r["titler"]) and r["krav"]["ligner"] == "Krimi 1"
    assert chat.soeg_bibliotek(JESPER, pid, {"ligner": "Findes slet ikke"})["titler"] == []


def test_tjek_titel_bibliotek_foerst_saa_find_og_oensk(k):
    cl, pid = k
    assert chat.tjek_titel(JESPER, {"titel": "komedie 4"})["titler"][0]["tmdb"] == 104
    assert chat.tjek_titel(JESPER, {"titel": "Krimikomedi"})["titler"][0]["titel"] == "Krimikomedie"          # stavefejl tåles
    r = chat.tjek_titel(JESPER, {"titel": "Ude i byen"})
    x = r["titler"][0]
    assert x["id"] == "movie:777" and x["tilstand"] == "kan" and x["pris_point"] == 12 and x["har_point"] == 5 and x["klar_om_min"] == 4 and x["danske_tekster"] is True
    assert r["andre_med_lignende_navn"] == [{"titel": "Ude i byen 2", "aar": "2026", "type": "movie"}]
    assert chat.tjek_titel(JESPER, {"titel": ""})["titler"] == []
    # kan den ikke skaffes, står der ingen pris
    y = chat.kort_fra_find({"type": "movie", "id": 5, "title": "X", "year": "2020", "state": "kan"}, {"found": False}, {"points": {"film": 9, "balance": 1}})
    assert y["tilstand"] == "ikke" and "pris_point" not in y
    z = chat.kort_fra_find({"type": "movie", "id": 6, "title": "Y", "year": "2027", "state": "ikke_udkommet", "dates": {"theatrical": "2027-03-01", "digital": None}}, {}, {})
    assert z["premiere_biograf"] == "2027-03-01" and "pris_point" not in z


def test_kontoen_uden_navn(k):
    r = chat.konto(JESPER)
    assert r["point"] == 5 and r["naeste_betaling"] == {"dato": "1. januar", "beloeb_kr": 99} and r["oensker"][0]["title"] == "Ønsket film"
    assert "Hemmelig" not in json.dumps(r)


def test_samtale_med_opslag_og_kort(k, monkeypatch):
    cl, pid = k
    sendt = _model(monkeypatch, ("kald", "soeg_bibliotek", {"genrer": ["komedie"], "max_minutter": 120, "undgaa": ["vold"]}),
                   "Her er tre rolige komedier.\nKORT: movie:104, movie:999, movie:103, movie:104")
    r = chat.svar(JESPER, pid, "  noget sjovt   på under to timer, ikke voldsomt ")
    assert r["tekst"] == "Her er tre rolige komedier." and [x["tmdb"] for x in r["kort"]] == [104, 103]          # opfundne og gentagne id'er falder fra
    assert r["opslag"][0]["navn"] == "soeg_bibliotek" and r["opslag"][0]["fundet"] == 3 and r["tokens"] == [2100, 100] and r["kr"] > 0
    # til AI'en: kundens tekst, opslagets svar – og intet om, hvem kunden er
    alt = json.dumps(sendt, ensure_ascii=False)
    assert sendt[0]["messages"] == [{"role": "user", "content": "noget sjovt på under to timer, ikke voldsomt"}] and len(sendt[0]["tools"]) == 6
    assert str(JESPER) not in alt and "Jesper" not in alt and sendt[1]["messages"][-1]["content"][0]["type"] == "tool_result"
    # næste spørgsmål i samme samtale får historikken med
    _model(monkeypatch, "Komedie 4 ligger klar.")
    sendt = _model(monkeypatch, "Komedie 4 ligger klar.")
    r2 = chat.svar(JESPER, pid, "og hvad med den første?", r["chat"])
    assert r2["chat"] == r["chat"] and r2["kort"] == [] and [m["role"] for m in sendt[0]["messages"]] == ["user", "assistant", "user"]
    log = chat.log()
    assert len(log) == 4 and log[0]["rolle"] == "buddy" and not any("uid" in x for x in log)
    assert main.kunder.one("SELECT COUNT(*) n FROM b_ai_log WHERE formaal='chat'")["n"] == 2
    # gennem Fangarr
    _model(monkeypatch, "Hej.")
    j = cl.post("/api/buddy/chat", json={"pid": pid, "tekst": "hej"}).json()
    assert j["tekst"] == "Hej." and j["brugt_i_dag"] == 3 and j["loft"] == 40
    assert cl.post("/api/buddy/chat", json={"pid": 987654, "tekst": "hej"}).status_code == 404
    assert len(cl.get("/api/buddy/chat/log").json()["beskeder"]) == 6


def test_fejl_loft_og_udloeb(k, monkeypatch):
    cl, pid = k
    from app.buddy import guide
    guide.gem({"konti": {str(JESPER): {"on": True, "test": False, "navn": "Jesper"}}})        # en almindelig konto: loftet er 40 (testkonti har 400)
    _model(monkeypatch, (529, {"error": {"message": "overloaded"}}))
    r = chat.svar(JESPER, pid, "hej")
    assert "kan ikke svare lige nu" in r["tekst"] and "AIFejl" in r["fejl"] and r["kort"] == []
    # modellen bliver ved med at slå op: stopper efter fem runder
    _model(monkeypatch, *[("kald", "konto", {})] * 5)
    assert "kunne ikke finde et godt svar" in chat.svar(JESPER, pid, "hej igen")["tekst"]
    assert chat.svar(JESPER, pid, "   ")["tekst"] == "Skriv, hvad du leder efter."
    assert chat.svar(JESPER, pid, "hej", grund="AI er slået fra")["slukket"] == "AI er slået fra"
    # for lang besked klippes til 500 tegn
    sendt = _model(monkeypatch, "Ok.")
    chat.svar(JESPER, pid, "a" * 900)
    assert len(sendt[0]["messages"][-1]["content"]) == 500
    # udløb: efter 45 min. begynder en ny samtale
    _model(monkeypatch, "Et.", "To.")
    a = chat.svar(JESPER, pid, "første")
    nu = datetime.datetime.now()
    monkeypatch.setitem(chat.D, "nu", lambda: nu + datetime.timedelta(minutes=50))
    assert chat.svar(JESPER, pid, "anden", a["chat"])["chat"] != a["chat"]
    # en anden kontos samtale kan ikke fortsættes
    _model(monkeypatch, "Tre.")
    assert chat.svar(JESPER + 1, 0, "hej", a["chat"])["chat"] != a["chat"]
    # døgnloftet: 40 beskeder – og så en rolig pause, uden kald til AI'en
    monkeypatch.setitem(chat.D, "nu", lambda: nu + datetime.timedelta(hours=30))
    for i in range(40):
        main.kunder.run("INSERT INTO b_chat_msg (chat, uid, rolle, tekst, at) VALUES (1,?,?,?,?)", (JESPER, "kunde", "x", (nu + datetime.timedelta(hours=29)).isoformat(timespec="seconds")))
    sendt = _model(monkeypatch, "Bør ikke ske.")
    r = chat.svar(JESPER, pid, "en til")
    assert r["pause"] and "pause" in r["tekst"] and sendt == []
    # 14 dage efter er alt væk
    monkeypatch.setitem(chat.D, "nu", lambda: nu + datetime.timedelta(days=16))
    assert chat.ryd() > 0 and chat.log() == [] and main.kunder.one("SELECT COUNT(*) n FROM b_chat")["n"] == 0
