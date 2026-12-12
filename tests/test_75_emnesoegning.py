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


# 3.63.0 (C): titler om emnet, der kan ønskes, når biblioteket har for lidt
def _tmdb_emne(monkeypatch, liste):
    kald = []
    monkeypatch.setitem(chat.D["find"], "emne", lambda o, kind: kald.append((o, kind)) or liste)
    return kald


def test_kan_oenskes_efter_bibliotekets_titler(k, monkeypatch):
    cl, pid = k
    _skattejagt()
    kald = _tmdb_emne(monkeypatch, [{"type": "movie", "id": 104, "year": "2015", "label": "", "genres": []},       # ligger i biblioteket
                                    {"type": "movie", "id": 556, "year": "2004", "label": "På vej", "genres": []},  # er på vej
                                    {"type": "movie", "id": 555, "year": "2004", "label": "", "genres": [12]}])
    r = chat.soeg_bibliotek(JESPER, pid, dict(SKAT, antal=3))
    assert [x["tmdb"] for x in r["titler"]] == [104, 106, 555]
    assert r["titler"][-1]["tilstand"] == "kan" and r["titler"][-1]["fordi"] == "Handler om skattejagt · kan ønskes"
    assert r["kan_oenskes_om_emnet"] == 1 and "IKKE på Stream365" in r["note"] and "Kun 2 titler" in r["note"]
    assert kald and "treasure" in kald[0][0]


def test_intet_i_biblioteket_men_kan_oenskes(k, monkeypatch):
    cl, pid = k
    _skattejagt()
    _tmdb_emne(monkeypatch, [{"type": "movie", "id": 601, "year": "1985", "label": "", "genres": [878]},
                             {"type": "tv", "id": 602, "year": "2010", "label": "", "genres": [10765]}])
    r = chat.soeg_bibliotek(JESPER, pid, {"handler_om": ["time travel"], "handler_om_navn": "tidsrejser"})
    assert [x["tmdb"] for x in r["titler"]] == [601, 602] and "Intet på Stream365 handler om tidsrejser" in r["note"]
    r = chat.soeg_bibliotek(JESPER, pid, {"handler_om": ["time travel"], "handler_om_navn": "tidsrejser", "type": "serie"})
    assert [x["tmdb"] for x in r["titler"]] == [602]


def test_ingen_oenskes_naar_kravene_ikke_kan_tjekkes(k, monkeypatch):
    cl, pid = k
    _skattejagt()
    _tmdb_emne(monkeypatch, [{"type": "movie", "id": 601, "year": "1985", "label": "", "genres": [878]}])
    r = chat.soeg_bibliotek(JESPER, pid, {"handler_om": ["time travel"], "handler_om_navn": "tidsrejser", "undgaa": ["vold"]})
    assert r["titler"] == [] and "ikke kan tjekkes" in r["note"]


def test_boern_kun_familie_og_animation(k, monkeypatch):
    cl, pid = k
    _skattejagt()
    _tmdb_emne(monkeypatch, [{"type": "movie", "id": 601, "year": "1985", "label": "", "genres": [878]},
                             {"type": "movie", "id": 603, "year": "2001", "label": "", "genres": [16, 10751]}])
    r = chat.soeg_bibliotek(JESPER, pid, {"handler_om": ["time travel"], "handler_om_navn": "tidsrejser", "boern": True})
    assert [x["tmdb"] for x in r["titler"]] == [603]


def test_tmdb_emne_opslag(monkeypatch):
    from app import find
    find._EMNE_ORD.clear()
    find._EMNE_RES.clear()
    kald = []

    def sx(path, **p):
        kald.append((path, p))
        if path == "/search/keyword":
            return {"results": [{"id": 9, "name": "treasure hunt"}, {"id": 8, "name": "treasure hunting"}, {"id": 7, "name": "hunt"}]}
        return {"results": [{"id": 1, "title": "A", "releaseDate": "2001-01-01", "voteCount": 10, "genreIds": [12]},
                            {"id": 2, "title": "B", "releaseDate": "2002-01-01", "voteCount": 90, "mediaInfo": {"status": 5}}]}
    monkeypatch.setattr(find, "_sx", sx)
    ud = find.emne(["treasure hunt"], "movie")
    assert [x["id"] for x in ud] == [2, 1] and ud[0]["label"] == "På Plex" and ud[1]["genres"] == [12]
    disc = [p for path, p in kald if path == "/discover/movies"][0]
    assert disc["keywords"] == "9" and not [x for x in kald if x[0] == "/discover/tv"]
    find.emne(["treasure hunt"], "movie")                       # huskes
    assert len(kald) == 2
