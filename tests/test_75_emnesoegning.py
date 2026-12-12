"""3.62.0: Buddy søger på det, en titel handler om (TMDB's nøgleord og omtalen). Alle titler er opdigtede."""
import pathlib

from app.buddy import chat, motor
from test_53_buddy_smag import JESPER, c  # noqa: F401
from test_63_buddy_chat import _fakta, k  # noqa: F401

ROD = pathlib.Path(__file__).resolve().parent.parent
SKAT = {"handler_om": ["treasure hunt", "treasure", "skattejagt"], "handler_om_navn": "skattejagt", "antal": 6}


def _skattejagt():
    _fakta(104, noegleord=["treasure hunt", "pirate", "island"])                     # 90 min., nøgleordet passer præcist
    _fakta(106, tekst_en="A boy finds an old map that leads to a hidden treasure.")   # 140 min., kun omtalen nævner det
    _fakta(107, noegleord=["bakery"], tekst_en="A baker opens a shop.")
    motor._C["stempel"] = None


def test_emne_finder_noegleord_og_omtale(k):
    cl, pid = k
    _skattejagt()
    r = chat.soeg_bibliotek(JESPER, pid, dict(SKAT))
    ids = [x["tmdb"] for x in r["titler"]]
    assert ids == [104, 106]                                     # nøgleordet vejer mere end omtalen
    fordi = {x["tmdb"]: x["fordi"] for x in r["titler"]}
    assert fordi == {104: "Handler om skattejagt", 106: "Omtalen nævner skattejagt"}
    assert r["krav"]["handler_om_navn"] == "skattejagt" and "treasure" in r["krav"]["handler_om"]
    assert "Kun 2 titler" in r["note"]


def test_emne_sammen_med_andre_krav(k):
    cl, pid = k
    _skattejagt()
    r = chat.soeg_bibliotek(JESPER, pid, dict(SKAT, max_minutter=100))
    assert [x["tmdb"] for x in r["titler"]] == [104]


def test_intet_om_emnet_siges_ligeud(k):
    cl, pid = k
    _skattejagt()
    r = chat.soeg_bibliotek(JESPER, pid, {"handler_om": ["time travel", "tidsrejser"], "handler_om_navn": "tidsrejser"})
    assert r["titler"] == [] and r["fundet"] == 0
    assert "Intet på Stream365 handler om tidsrejser" in r["note"] and "Gæt ikke" in r["note"]


def test_emne_findes_men_ikke_med_de_andre_krav(k):
    cl, pid = k
    _skattejagt()
    r = chat.soeg_bibliotek(JESPER, pid, dict(SKAT, sprog="dansk"))
    assert r["titler"] == [] and "Uden de andre krav er der 2" in r["note"]


def test_almindelige_ord_alene_er_ikke_et_traef(k):
    cl, pid = k
    for i in range(101, 111):
        _fakta(i, noegleord=["friendship"])                       # står på alle titler
    _fakta(108, noegleord=["friendship", "submarine"])
    motor._C["stempel"] = None
    r = chat.soeg_bibliotek(JESPER, pid, {"handler_om": ["friendship"], "handler_om_navn": "venskab"})
    assert r["titler"] == []
    r = chat.soeg_bibliotek(JESPER, pid, {"handler_om": ["friendship", "submarine"], "handler_om_navn": "ubåde"})
    assert [x["tmdb"] for x in r["titler"]] == [108]


def test_ordene_renses():
    assert chat._emne_ord(["  Treasure Hunt!! ", "treasure hunt", "ab", "skattejagt"]) == ["treasure hunt", "skattejagt"]
    assert chat._emne_ord("pirat") == ["pirat"] and chat._emne_ord(None) == []
    assert len(chat._emne_ord(["ord%d" % i for i in range(10)])) == 6


def test_vaerktoej_regler_og_kort():
    felter = next(t for t in chat.VAERKTOEJER if t["name"] == "soeg_bibliotek")["input_schema"]["properties"]
    assert "handler_om" in felter and "handler_om_navn" in felter
    assert "handler_om" in chat.SYSTEM and "aldrig titel eller ligner" in chat.SYSTEM
    ud = chat.til_guiden({"tekst": "x", "kort": [{"type": "movie", "tmdb": 1, "titel": "A", "tilstand": "kan", "fordi": "Handler om skattejagt"}]})
    assert ud["kort"][0]["fordi"] == "Handler om skattejagt"
    js = (ROD / "nyt-login" / "find_js.py").read_text(encoding="utf-8")
    assert "<span class='f'>\"+esc(k.fordi)" in js


def test_stream_point_i_sidemenuen_har_samme_udseende():
    g = (ROD / "nyt-login" / "guide.html").read_text(encoding="utf-8")
    assert ".gnav a[data-nav], .gnav a[data-nav-point] {" in g


# 3.62.1: "film om hunde og katte" gav 580 titler – "dog" er også et dansk ord, og "cat" ramte "catch"
def test_engelske_ord_kun_i_engelsk_tekst_og_kun_boejninger(k):
    cl, pid = k
    _fakta(104, tekst_en="A lazy cat must get used to a new dog in the house.")
    _fakta(105, tekst_da="En mand, der dog aldrig giver op.")                      # "dog" = alligevel
    _fakta(106, tekst_en="A thief tries to catch a train.")                        # "catch" er ikke "cat"
    _fakta(107, tekst_da="To hunde finder vej hjem.")                              # kun dansk omtale – findes via kundens danske ord
    motor._C["stempel"] = None
    r = chat.soeg_bibliotek(JESPER, pid, {"handler_om": ["dog", "cat"], "handler_om_navn": "hunde og katte", "antal": 6})
    assert sorted(x["tmdb"] for x in r["titler"]) == [104, 107]
    assert chat._emne_dansk("hunde og katte") == ["hunde", "katte"]
