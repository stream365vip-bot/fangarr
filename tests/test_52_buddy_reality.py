"""3.30.0: reality-serierne sorteres i undertyper af AI'en, så fravalget kun rammer dating, fest og kendisdrama. Alle titler er opdigtede."""
import json
import re

import pytest
from fastapi.testclient import TestClient

from app import buddy, main
from app.buddy import ai, motor, reality, selvset

NOEGLE = "sk-test-maa-aldrig-vises"
AI = {"mode": "ok", "kald": 0, "payloads": []}
FACIT = {"Paradishotellet": "D", "Eks på stranden": "D", "Familien Kardan": "K", "Bilgalskab": "A", "Mesterkokken": "M", "Forrædderne": "V"}


def _post(payload, key):
    AI["kald"] += 1
    AI["payloads"].append(payload)
    if AI["mode"] == "vroevl":
        return 200, {"content": [{"type": "text", "text": "Det kan jeg ikke."}], "usage": {"input_tokens": 500, "output_tokens": 5}, "stop_reason": "end_turn"}
    linjer = re.findall(r"^(\d+)\. (.+?) \(", payload["messages"][0]["content"], re.M)
    d = {n: FACIT.get(t, "X") for n, t in linjer}
    return 200, {"content": [{"type": "text", "text": json.dumps(d)}], "usage": {"input_tokens": 1500, "output_tokens": 60}, "stop_reason": "end_turn"}


@pytest.fixture()
def c(monkeypatch):
    with TestClient(main.app) as cl:
        for t in ("b_title", "b_reality", "b_ai_log", "b_job_run"):
            main.kunder.run(f"DELETE FROM {t}")
        main.kv_set("buddy_guide", "{}")
        AI.update(mode="ok", kald=0, payloads=[])
        monkeypatch.setenv("ANTHROPIC_API_KEY", NOEGLE)
        monkeypatch.setitem(ai.D, "ai_post", _post)
        model = next(iter(ai.MODELLER))
        buddy.gem_indst({"model": model, "ai": True}) if hasattr(buddy, "gem_indst") else None
        motor._C["stempel"] = None
        yield cl


def _serie(tmdb, titel, reality_genre=True, ord=(), i_plex=1, kind="tv"):
    f = {"titel": titel, "original": titel, "genrer": [10764] if reality_genre else [18], "noegleord": list(ord), "lande": ["DK"], "stemmer": 1000 - tmdb, "sprog": "da"}
    main.kunder.run("INSERT INTO b_title (kind, tmdb, title, year, i_plex, facts, tmdb_marks, ai_marks, kendskab, marked_at, status, created) VALUES (?,?,?,?,?,?,?,?,?,?,'fakta','x')",
                    (kind, tmdb, titel, 2020, i_plex, json.dumps(f), "{}", "{}", 0.9, "2026-12-05T00:00:00"))


def _alle():
    for i, t in enumerate(FACIT, 1):
        _serie(i, t, ord=["cars", "racing"] if t == "Bilgalskab" else ())
    _serie(20, "Ukendt program"), _serie(21, "Et drama", reality_genre=False), _serie(22, "Ikke i Plex", i_plex=0)
    motor._C["stempel"] = None


def test_kun_reality_serier_i_plex_sendes_og_kun_offentlige_oplysninger(c):
    _alle()
    assert [x["title"] for x in reality.serier()] == list(FACIT) + ["Ukendt program"]              # dramaet og serien uden for Plex er ikke med
    model = next(iter(ai.MODELLER))
    res = reality.sorter(model, nu=lambda: "2026-12-05T19:00:00")
    assert res["sorteret"] == 7 and res["tilbage"] == 0 and res["kr"] > 0 and AI["kald"] == 1
    tekst = AI["payloads"][0]["messages"][0]["content"]
    assert "4. Bilgalskab (2020) – DK · cars, racing" in tekst and "Et drama" not in tekst
    assert NOEGLE not in json.dumps(AI["payloads"]) and "9001" not in tekst                        # ingen nøgle og intet om kunder i det, der sendes
    assert reality.ramte() == {("tv", 1), ("tv", 2), ("tv", 3)}                                    # dating, fest og kendisdrama – ikke biler, mad og konkurrencer
    assert {r["type"] for r in reality.typer().values()} == {"dating", "kendis", "arbejde", "mad", "konkurrence", "andet"}
    assert reality.sorter(model)["sorteret"] == 0 and AI["kald"] == 1                              # intet sorteres to gange


def test_fravalget_rammer_kun_dating_og_kendis_og_usorterede_rammes_ikke(c):
    _alle()
    assert selvset.fravalg_kort() == {}                                                            # før sorteringen rammer fravalget intet
    reality.sorter(next(iter(ai.MODELLER)))
    motor._C["stempel"] = None
    assert {k for k, v in selvset.fravalg_kort().items() if "reality" in v} == {("tv", 1), ("tv", 2), ("tv", 3)}


def test_jesper_kan_rette_og_ai_overskriver_ikke(c):
    _alle()
    model = next(iter(ai.MODELLER))
    reality.sorter(model)
    r = c.post("/api/buddy/reality/ret", json={"kind": "tv", "tmdb": 3, "type": "livsstil"}).json()
    assert [x for x in r["serier"] if x["tmdb"] == 3][0] == {"kind": "tv", "tmdb": 3, "title": "Familien Kardan", "year": 2020, "type": "livsstil", "rettet": True}
    assert reality.ramte() == {("tv", 1), ("tv", 2)}
    reality.gem({("tv", 3): "kendis"}, "ai", model)
    assert reality.typer()[("tv", 3)]["type"] == "livsstil"                                        # AI'en overskriver aldrig Jespers valg
    for b in ({"kind": "tv", "tmdb": 21, "type": "dating"}, {"kind": "tv", "tmdb": 3, "type": "sjov"}, {"kind": "tv", "tmdb": "x", "type": "dating"}):
        assert c.post("/api/buddy/reality/ret", json=b).status_code == 400                         # kun reality-serier og kun kendte typer


def test_oversigten_i_fangarr_og_et_ubrugeligt_svar(c):
    _alle()
    g = c.get("/api/buddy/reality").json()
    assert g["i_alt"] == 7 and g["mangler"] == 7 and [t["key"] for t in g["typer"] if t["fravalg"]] == ["dating", "kendis"]
    AI["mode"] = "vroevl"
    res = reality.sorter(next(iter(ai.MODELLER)))
    assert res["sorteret"] == 0 and res["afvist"] == 7 and reality.typer() == {}
    AI["mode"] = "ok"
    reality.sorter(next(iter(ai.MODELLER)))
    g = c.get("/api/buddy/guide").json()["reality"]
    assert g["mangler"] == 0 and {t["key"]: t["antal"] for t in g["typer"]}["dating"] == 2
    js = open("app/static/js/buddy.js", encoding="utf-8").read()
    assert "buRealitySorter" in js and "Kun titel, år, land og nøgleord sendes" in js and "Se og ret serierne" in js
