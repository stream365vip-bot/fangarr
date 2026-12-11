"""3.55.0: rettelser efter Geminis 100-spørgsmåls indholdstest."""
import json

from app.buddy import chat, motor
from test_53_buddy_smag import JESPER, c  # noqa: F401
from test_63_buddy_chat import _ai, _fakta as _f63, k  # noqa: F401
from test_64_buddy_chat_1b import _serie


def _fakta(kind, tmdb, **f):
    _f63(tmdb, **f)
    motor._C["stempel"] = None
    chat._FAK["at"] = chat._SER["at"] = chat._JUL["at"] = 0


def test_dansk_titel_finder_filmen(k):
    _fakta("movie", 104, titel="Ringenes Herre: Eventyret om ringen")
    assert chat.tjek_titel(JESPER, {"titel": "Ringenes Herre: Eventyret om ringen"})["titler"][0]["tmdb"] == 104


def test_filmserie_under_dansk_navn_giver_flere_kort(k):
    _fakta("movie", 104, titel="Ringenes Herre: Eventyret om ringen")
    _fakta("movie", 103, titel="Ringenes Herre: De to tårne")
    r = chat.tjek_titel(JESPER, {"titel": "Ringenes Herre"})
    assert {x["tmdb"] for x in r["titler"]} >= {103, 104}


def test_boern_udelukker_voksne_aldersmaerker(k):
    cl, pid = k
    for t in (101, 102, 103, 104):
        _ai(t, familievenlig=0.9)
    _fakta("movie", 102, alder={"US": "R"})
    fund = {x["tmdb"] for x in chat.soeg_bibliotek(JESPER, pid, {"boern": True, "antal": 6, "ogsaa_sete": True})["titler"]}
    assert 102 not in fund and fund


def test_uden_vold_udelukker_R(k):
    cl, pid = k
    for t in (101, 102, 103, 104):
        _ai(t, vold=0.0)
    _fakta("movie", 103, alder={"US": "R"})
    fund = {x["tmdb"] for x in chat.soeg_bibliotek(JESPER, pid, {"undgaa": ["vold"], "antal": 6, "ogsaa_sete": True})["titler"]}
    assert 103 not in fund


def test_korte_afsnit(k):
    cl, pid = k
    _serie(951, "Kort serie", 10, 24)                 # 24 min pr. afsnit
    _serie(952, "Lang serie", 10, 60)                 # 60 min pr. afsnit
    motor._C["stempel"] = None
    chat._SER["at"] = chat._FAK["at"] = 0
    fund = {x["tmdb"] for x in chat.soeg_bibliotek(JESPER, pid, {"type": "serie", "max_afsnit_minutter": 30, "antal": 6, "ogsaa_sete": True})["titler"]}
    assert 951 in fund and 952 not in fund


def test_ligner_uden_titel_beder_om_ny_soegning(k):
    cl, pid = k
    r = chat.soeg_bibliotek(JESPER, pid, {"ligner": "Findes ikke 12345"})
    assert r["fundet"] == 0 and "Søg igen NU" in r["note"]


def test_nye_parametre_og_regler():
    assert "animation" in chat.UNDGAA and "Teenagere" in chat.SYSTEM and "Date night" in chat.SYSTEM
    s = json.dumps(chat.VAERKTOEJER, ensure_ascii=False)
    assert "max_afsnit_minutter" in s and '"person"' in s and chat.MAX_KORT_NAVN == 12


def test_anfoerselstegn_i_type_fjernes():
    assert chat._ren_inp({"type": '"film"', "genrer": [' "komedie" '], "antal": 3}) == {"type": "film", "genrer": ["komedie"], "antal": 3}


def test_afsnitslaengde_rammer_ikke_film(k):
    cl, pid = k
    r = chat.soeg_bibliotek(JESPER, pid, {"max_minutter": 120, "max_afsnit_minutter": 30, "antal": 6, "ogsaa_sete": True})
    assert any(x["type"] == "movie" for x in r["titler"])
    r = chat.soeg_bibliotek(JESPER, pid, {"max_afsnit_minutter": 30, "antal": 6, "ogsaa_sete": True})
    assert all(x["type"] == "tv" for x in r["titler"]) and r["krav"].get("type") == "serie"


def test_mindst_antal_afsnit(k):
    cl, pid = k
    _serie(961, "Lang lang serie", 120, 40)
    _serie(962, "Mini", 5, 50)
    motor._C["stempel"] = None
    chat._SER["at"] = chat._FAK["at"] = 0
    fund = {x["tmdb"] for x in chat.soeg_bibliotek(JESPER, pid, {"min_afsnit": 40, "antal": 6, "ogsaa_sete": True})["titler"]}
    assert 961 in fund and 962 not in fund


def test_tvungen_soegning_naar_buddy_paastaar_at_have_soegt(k, monkeypatch):
    cl, pid = k
    kald = []

    def post(payload, key):
        kald.append(payload)
        if len(kald) == 1:
            return 200, {"stop_reason": "tool_use", "usage": {}, "content": [{"type": "tool_use", "id": "a", "name": "soeg_bibliotek", "input": {"genrer": ["komedie"]}}]}
        if len(kald) == 2:
            return 200, {"stop_reason": "end_turn", "usage": {}, "content": [{"type": "text", "text": "Her er komedier."}]}
        if len(kald) == 3:
            return 200, {"stop_reason": "end_turn", "usage": {}, "content": [{"type": "text", "text": "Jeg har søgt igen. Her er de nye forslag."}]}
        if len(kald) == 4:
            assert payload.get("tool_choice") == {"type": "tool", "name": "soeg_bibliotek"}
            return 200, {"stop_reason": "tool_use", "usage": {}, "content": [{"type": "tool_use", "id": "b", "name": "soeg_bibliotek", "input": {"genrer": ["komedie"], "type": "film"}}]}
        assert "tool_choice" not in payload
        return 200, {"stop_reason": "end_turn", "usage": {}, "content": [{"type": "text", "text": "Her er film."}]}
    from app.buddy import ai
    monkeypatch.setitem(ai.D, "ai_post", post)
    r1 = chat.svar(JESPER, pid, "en komedie")
    r2 = chat.svar(JESPER, pid, "ikke tegnefilm", chat_id=r1["chat"])
    assert len(kald) == 5 and [o["navn"] for o in r2["opslag"]] == ["soeg_bibliotek"]


def test_forslag_i_buddy_kommer_fra_en_pulje():
    import sys
    sys.path.insert(0, "nyt-login")
    import buddy_kan
    l = buddy_kan.til_guiden_js()
    assert all(k["eksempel"] in k["eksempler"] and len(k["eksempler"]) >= 3 for k in l) and [k["titel"] for k in l if k["forrest"]] == ["Find noget at se"]
