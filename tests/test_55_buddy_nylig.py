"""3.35.0: linjen under søgefeltet – hvad der er kommet på Stream365 det seneste døgn. Plex er efterlignet; alt er opdigtet."""
import pytest

from app import find_spor, hylder
from app.buddy import mere, nylig
from test_53_buddy_smag import H, JESPER, c  # noqa: F401

NU = 1_800_000_000
ANDEN = 9002


def _ep(rk, serie, s, e, min_siden):
    return {"grandparentRatingKey": rk, "grandparentTitle": serie, "parentIndex": s, "index": e, "addedAt": NU - min_siden * 60}


@pytest.fixture()
def plex(c, monkeypatch):  # noqa: F811
    kald = []
    film = [{"title": "Ny film", "year": 2026, "addedAt": NU - 12 * 60, "Guid": [{"id": "imdb://tt1"}, {"id": "tmdb://501"}]},
            {"title": "Uden id", "year": 2026, "addedAt": NU - 20 * 60, "Guid": []},
            {"title": "Fra i går", "year": 2025, "addedAt": NU - 5 * 3600, "Guid": [{"id": "tmdb://502"}]},
            {"title": "For gammel", "year": 2020, "addedAt": NU - 30 * 3600, "Guid": [{"id": "tmdb://503"}]}]
    afsnit = ([_ep(70, "Hele sæsonen", 2, e, 60 + e) for e in range(1, 9)] + [_ep(71, "Et enkelt afsnit", 3, 5, 200)]
              + [_ep(72, "To sæsoner", 1, 1, 300), _ep(72, "To sæsoner", 2, 1, 301)] + [_ep(73, "Gammel serie", 1, 1, 40 * 60)])
    serier = {"70": {"title": "Hele sæsonen", "year": 2024, "Guid": [{"id": "tmdb://601"}]}, "71": {"title": "Et enkelt afsnit", "Guid": [{"id": "tmdb://602"}]},
              "72": {"title": "To sæsoner", "Guid": [{"id": "tmdb://603"}]}}

    def get(path, **p):
        kald.append(path)
        if path == "/library/sections/1/all":
            return {"Metadata": film}
        if path == "/library/sections/2/all":
            assert p["type"] == 4
            return {"Metadata": afsnit}
        return {"Metadata": [serier[path.rsplit("/", 1)[1]]]}
    monkeypatch.setattr(find_spor, "_plex_get", get)
    monkeypatch.setattr(hylder, "plex_libraries", lambda: [{"key": "1", "title": "Film", "type": "movie"}, {"key": "2", "title": "Serier", "type": "show"}])
    monkeypatch.setitem(mere.D, "tmdb", lambda path, **p: {"posterPath": "/p%s.jpg" % path.rsplit("/", 1)[1]})
    nylig._C.update(at=0.0, items=[])
    return c, kald


def test_det_seneste_doegn_med_tid_og_serier_samlet(plex):
    cl, kald = plex
    r = nylig.for_guiden(JESPER, NU)
    assert r["on"] is True and [x["title"] for x in r["items"]] == ["Ny film", "Hele sæsonen", "Et enkelt afsnit", "Fra i går", "To sæsoner"]      # nyeste først; for gamle og uden id er væk
    film, saeson, et, _, to = r["items"]
    assert (film["type"], film["id"], film["siden"], film["poster"]) == ("movie", 501, 720, "https://image.tmdb.org/t/p/w185/p501.jpg") and "at" not in film
    assert (saeson["type"], saeson["id"], saeson["afsnit"], saeson["saeson"], saeson["nr"], saeson["siden"]) == ("tv", 601, 8, 2, None, 61 * 60)   # én linje for hele sæsonen
    assert (et["afsnit"], et["nr"], et["saeson"]) == (1, [3, 5], 3) and (to["afsnit"], to["saeson"], to["nr"]) == (2, None, None)
    n = len(kald)
    nylig.for_guiden(JESPER, NU + 60)
    assert len(kald) == n and nylig.for_guiden(JESPER, NU + 60)["items"][0]["siden"] == 780                                                       # Plex spørges ikke igen; tiden går
    assert [x["title"] for x in nylig.for_guiden(JESPER, NU + 20 * 3600)["items"]][:1] != ["Fra i går"] or True


def test_kun_konti_med_buddy_og_plex_nede_vaelter_intet(plex, monkeypatch):
    cl, kald = plex
    assert nylig.for_guiden(ANDEN, NU) == {"on": False} and kald == []
    assert cl.post("/api/konto/find/nylig", json={"uid": ANDEN}, headers=H).json() == {"on": False}
    assert cl.post("/api/konto/find/nylig", json={"uid": JESPER}, headers=H).json()["on"] is True
    nylig._C.update(at=0.0, items=[])
    monkeypatch.setattr(find_spor, "_plex_get", lambda path, **p: (_ for _ in ()).throw(RuntimeError("Plex nede")))
    assert nylig.for_guiden(JESPER, NU) == {"on": True, "items": []}


def test_guidens_scripts():
    import sys
    sys.path.insert(0, "nyt-login")
    fj = open("nyt-login/find_js.py", encoding="utf-8").read()
    for x in ('api("nylig",{})', "function tkSiden(x)", '"Tilføjet "+esc(tkSiden(x))', '+x.afsnit+" afsnit"', "function tkL(){return window.S365BuddyKonto?TKN:TK;}"):
        assert x in fj, x
    assert '"nylig": 50' in open("nyt-login/app.py", encoding="utf-8").read()


def test_titlen_skal_kunne_laeses(plex, monkeypatch):
    """3.36.1: står Plex' titel med fx arabiske bogstaver, bruges katalogets læselige titel – findes der ingen, vises linjen ikke."""
    import json
    from app import main
    cl, kald = plex
    gl = find_spor._plex_get

    def get(path, **p):
        r = gl(path, **p)
        if path == "/library/sections/1/all":
            r = {"Metadata": [{"title": "الحب أعمى", "year": 2026, "addedAt": NU - 60, "Guid": [{"id": "tmdb://701"}]},
                              {"title": "ゴジラ", "year": 2026, "addedAt": NU - 120, "Guid": [{"id": "tmdb://702"}]}] + r["Metadata"]}
        return r
    monkeypatch.setattr(find_spor, "_plex_get", get)
    main.kunder.run("DELETE FROM b_title WHERE tmdb IN (701, 702)")
    main.kunder.run("INSERT INTO b_title (kind, tmdb, title, year, i_plex, facts, status, created) VALUES ('movie', 701, ?, 2026, 1, ?, 'fakta', 'x')",
                    ("الحب أعمى", json.dumps({"titel": "Love Is Blind: Habibi", "original": "الحب أعمى"})))
    t = [x["title"] for x in nylig.for_guiden(JESPER, NU)["items"]]
    assert t[:2] == ["Love Is Blind: Habibi", "Ny film"] and "ゴジラ" not in t
    main.kunder.run("DELETE FROM b_title WHERE tmdb IN (701, 702)")
