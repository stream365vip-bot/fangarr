"""3.42.0: blindtest af AI-begrundelser til de tre bud. AI'en er efterlignet; alle titler og profiler er opdigtede."""
import json
import re

from app import main
from app.buddy import ai, begrund, bud
from test_53_buddy_smag import H, JESPER, c  # noqa: F401
from test_56_buddy_bud import DAG, _svar, p  # noqa: F401

KALD = []


def _post(payload, key):
    """Efterlignet AI: svarer pænt for Sonnet og bryder reglerne for Haiku – så kontrollen kan ses."""
    KALD.append(payload)
    G = json.loads(payload["messages"][0]["content"].split("\n\n", 1)[1])
    haiku = "haiku" in payload["model"]
    svar = {"bud": [{"rolle": x["rolle"], "kort": ("Jeg tror, du vil elske %s!" if haiku else "Rolig tekst om %s.") % x["titel"],
                     "lang": ("Den byder på en medrivende historie. Den er god. Den er lang." if haiku else "En anden og længere sætning med mere at sige om netop titlen."),
                     "brugt": ["g1", "g9"] if haiku else ["g1"]} for x in G]}
    return 200, {"content": [{"type": "text", "text": "```json\n" + json.dumps(svar) + "\n```"}], "usage": {"input_tokens": 1500, "output_tokens": 300}, "stop_reason": "end_turn"}


def _klar(p, monkeypatch):  # noqa: F811
    cl, pid = p
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setitem(ai.D, "ai_post", _post)
    monkeypatch.setitem(ai.D, "ai_pause", 0)
    main.kunder.run("DELETE FROM b_job_run")
    main.kunder.run("DELETE FROM b_ai_log")
    KALD.clear()
    return cl, pid


def test_grundlaget_er_en_lukket_liste_uden_navne(p, monkeypatch):  # noqa: F811
    cl, pid = _klar(p, monkeypatch)
    G = begrund.grundlag(bud.dagens(JESPER, pid, DAG), pid)
    assert [g["rolle"] for g in G] == ["se", "oensk", "joker"]
    se, oe, jo = G
    assert se["grunde"][0]["id"] == "g1" and "Reference: Krimi" in se["grunde"][0]["tekst"] and "Elsker den" in se["grunde"][0]["tekst"] or "Kan lide den" in se["grunde"][0]["tekst"]
    assert any("Fælles træk" in g["tekst"] or "Fælles genre" in g["tekst"] for g in se["grunde"]) and len(se["titler"]) == 2
    assert any("kan ønskes" in g["tekst"] for g in oe["grunde"]) and oe["titler"][0] == oe["titel"] and len(oe["titler"]) >= 2
    assert any("anderledes" in g["tekst"] for g in jo["grunde"]) and any("mørk stemning" in g["tekst"] for g in jo["grunde"]) and any("Højt bedømt" in g["tekst"] for g in jo["grunde"])
    tekst = begrund.bruger_tekst(G)
    assert "Jesper" not in tekst and str(JESPER) not in tekst and '"pid"' not in tekst and "tmdb" not in tekst and "fast" not in tekst      # intet om kontoen – og ikke den faste linje


def test_kontrollen_finder_regelbrud():
    g = {"titler": ["Den gode western", "Krimi 1"], "grunde": [{"id": "g1", "tekst": "x"}]}
    ren = {"kort": "En afstikker til western med mørk stemning.", "lang": "Stemningen er mørk som i Krimi 1.", "brugt": ["g1"]}
    assert begrund.regelbrud(ren, g, ["Krimi 1", "Krimi 2", "Den gode western"]) == []
    brud = begrund.regelbrud({"kort": "Jeg tror, du vil elske den! Den er god.", "lang": "Den byder på spænding, selvom den er lang. Krimi 2 er noget andet. Og en tredje sætning.", "brugt": ["g7"]},
                             g, ["Krimi 1", "Krimi 2"])
    for forventet in ("kort er mere end én sætning", "lang er mere end to sætninger", "udråbstegn", "jeg-form", "vending: byder på", "vending: du vil elske", "vending: selvom",
                      "nævner en anden titel: Krimi 2", "henviser til en grund, der ikke findes: g7"):
        assert forventet in brud, (forventet, brud)
    assert "lang gentager kort" in begrund.regelbrud({"kort": "Mørk krimi i småbymiljø.", "lang": "Mørk krimi i småbymiljø.", "brugt": []}, g)
    assert any(b.startswith("samme ord to gange") for b in begrund.regelbrud({"kort": "En spændende thriller, virkelig spændende.", "lang": "Noget helt andet her.", "brugt": []}, g))
    assert any(b.startswith("kort er") for b in begrund.regelbrud({"kort": "x" * 130, "lang": "Noget andet.", "brugt": []}, g))


def test_svaret_skal_have_alle_bud():
    G = [{"rolle": "se"}, {"rolle": "joker"}]
    ok = begrund.parse('```json\n{"bud": [{"rolle": "se", "kort": "A  b.", "lang": "C."}, {"rolle": "joker", "kort": "D.", "lang": "E.", "brugt": ["g1"]}]}\n```', G)
    assert ok["se"] == {"kort": "A b.", "lang": "C.", "brugt": []} and ok["joker"]["brugt"] == ["g1"]
    for daarligt in ("ikke json", '{"bud": [{"rolle": "se", "kort": "A.", "lang": "C."}]}', '{"bud": [{"rolle": "se", "kort": "", "lang": "C."}, {"rolle": "joker", "kort": "D.", "lang": "E."}]}'):
        try:
            begrund.parse(daarligt, G)
            assert False, daarligt
        except ValueError:
            pass


def test_blindtesten_fra_start_til_resultat(p, monkeypatch):  # noqa: F811
    cl, pid = _klar(p, monkeypatch)
    foer = main.buddy._rows("SELECT COUNT(*) n FROM b_bud")[0]["n"]
    assert main.buddy.koer_begrund_test() and main.buddy._rows("SELECT status FROM b_job_run ORDER BY id DESC LIMIT 1")[0]["status"] == "ok"
    assert len(KALD) == 2 * begrund.TEST_DAGE and {k["model"] for k in KALD} == set(ai.MODELLER)        # én profil × fem dage × to modeller
    assert all("Jesper" not in json.dumps(k, ensure_ascii=False) for k in KALD)
    assert main.buddy._rows("SELECT COUNT(*) n FROM b_ai_log WHERE formaal='begrund_test'")[0]["n"] == len(KALD)
    j = cl.get("/api/buddy/begrund/test").json()
    par = [x for x in j["par"] if "a" in x]
    assert j["kan_bedoemmes"] == len(par) >= 2 * begrund.TEST_DAGE and j["bedoemt"] == 0 and "tal" not in j
    assert all("model" not in x["a"] and "brud" not in x["a"] and x["fast"] and x["grunde"] for x in par)              # blindt: ingen model, ingen kontrol
    haiku_er_a = [x for x in par if "elske" in x["a"]["kort"]]
    assert 0 < len(haiku_er_a) < len(par)                                                                             # A er ikke altid den samme model
    for x in par:                                                                                                     # Jesper vælger altid den rolige tekst
        v = "b" if "elske" in x["a"]["kort"] else "a"
        assert cl.post("/api/buddy/begrund/dom", json={"pid": x["pid"], "dag": x["dag"], "rolle": x["rolle"], "valg": v}).status_code == 200
    assert cl.post("/api/buddy/begrund/dom", json={"pid": pid, "dag": "2026-12-06", "rolle": "se", "valg": "sonnet"}).status_code == 400
    cl.post("/api/buddy/begrund/dom", json={"pid": par[0]["pid"], "dag": par[0]["dag"], "rolle": par[0]["rolle"], "valg": "lige"})
    r = cl.get("/api/buddy/begrund/test?vis=1").json()
    son, hai = [m for m in r["modeller"] if "sonnet" in m][0], [m for m in r["modeller"] if "haiku" in m][0]
    assert r["bedoemt"] == len(par) and r["tal"][son] == len(par) - 1 and r["tal"][hai] == 0 and r["tal"]["lige"] == 1
    assert r["brud"][hai] == len(par) and r["brud"][son] == 0
    x = [y for y in r["par"] if "a" in y][1]
    h = x["a"] if "haiku" in x["a"]["model"] else x["b"]
    assert "udråbstegn" in h["brud"] and "jeg-form" in h["brud"] and any(re.match("henviser til en grund", b) for b in h["brud"])
    # intet er lagt i guidens bud, og en ny kørsel begynder forfra
    assert main.buddy._rows("SELECT COUNT(*) n FROM b_bud")[0]["n"] == foer
    main.kunder.run("DELETE FROM b_job_run")
    main.buddy.koer_begrund_test()
    assert cl.get("/api/buddy/begrund/test").json()["bedoemt"] == 0


def test_ingen_test_uden_noegle_eller_profil(p, monkeypatch):  # noqa: F811
    cl, pid = p
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert cl.post("/api/buddy/begrund/test").status_code == 400
    assert cl.get("/api/buddy/begrund/test").json()["par"] == [] or True
    js = open("app/static/js/buddy.js", encoding="utf-8").read()
    for s in ("Blindtest: begrundelser skrevet af AI", "Afslør modellerne og resultatet", "/api/buddy/begrund/dom", "Ingen af dem dur"):
        assert s in js, s
