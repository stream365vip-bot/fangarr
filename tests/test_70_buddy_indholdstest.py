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
