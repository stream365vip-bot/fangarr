"""3.11.0: originalsprog på alle titelkort; dansk tale kun på familiefilm og animation (Jespers valg 1a/2c/3a, 3. dec.)."""
import pathlib
import sys

from app import find, find_spor


def test_sprog_regler():
    # ikke familie: kun originalsprog, intet om dansk tale
    assert find.sprog("en", False, plex=["en"]) == {"orig": "engelsk", "familie": False, "dansk": None, "kilde": "", "tale": []}
    # dansk original
    assert find.sprog("da", True)["dansk"] is True and find.sprog("da", True)["kilde"] == "original"
    # i Plex: lydsporene afgør det
    g = find.sprog("en", True, plex=["da", "en"])
    assert g["dansk"] is True and g["kilde"] == "plex" and g["tale"] == ["engelsk"]
    g = find.sprog("en", True, plex=["en"])
    assert g["dansk"] is False and g["tale"] == ["engelsk"]
    # kan ønskes: udgavens navn
    assert find.sprog("en", True, udgave=True) == {"orig": "engelsk", "familie": True, "dansk": True, "kilde": "udgave", "tale": []}
    assert find.sprog("en", True, udgave=False)["dansk"] is False
    # ved ikke (Plex svarer ikke / ikke tjekket): intet om dansk tale
    assert find.sprog("en", True)["dansk"] is None
    assert find.sprog("xx", False)["orig"] == ""


def test_tale_i_udgavens_navn():
    ja = ["Frost.2013.DANiSH.1080p.BluRay.x264-GRP", "Inderst.Inde.2015.Dansk.Tale.1080p.WEB", "Vaiana 2 2024 DANISH 2160p"]
    nej = ["Frozen.2013.NORDiC.1080p.BluRay", "Frozen.2013.DKsubs.1080p", "Frozen.2013.Danish.Subs.1080p", "Frozen 2013 dansk tekst 1080p",
           "Frozen.2013.1080p.BluRay.x264"]
    assert all(find.TALE_RE.search(t) for t in ja) and not any(find.TALE_RE.search(t) for t in nej)


def _plex(monkeypatch, streams, tv=False):
    find._PAUD.clear()
    monkeypatch.setattr(find_spor, "plex_find", lambda kind, tmdb, n: {"key": "7", "library": "Animation", "guid": ""})

    def get(path, **k):
        if path.endswith("/allLeaves"):
            assert tv and k.get("X-Plex-Container-Size") == 1
            return {"Metadata": [{"ratingKey": 71}]}
        assert path == ("/library/metadata/71" if tv else "/library/metadata/7")
        return {"Metadata": [{"Media": [{"Part": [{"Stream": streams}]}]}]}
    monkeypatch.setattr(find_spor, "_plex_get", get)


def test_plex_audio(monkeypatch):
    _plex(monkeypatch, [{"streamType": 1}, {"streamType": 2, "languageTag": "da"}, {"streamType": 2, "languageCode": "eng"},
                        {"streamType": 2, "languageTag": "da-DK"}, {"streamType": 3, "languageTag": "sv"}])
    assert find.plex_audio("movie", 1, ["Frost"]) == ["da", "en"]
    _plex(monkeypatch, [{"streamType": 2, "languageTag": "en"}], tv=True)
    assert find.plex_audio("tv", 2, ["Bluey"]) == ["en"]          # serie: første afsnit
    _plex(monkeypatch, [{"streamType": 2}])
    assert find.plex_audio("movie", 3, ["x"]) is None               # Plex kender ikke sproget
    find._PAUD.clear()
    monkeypatch.setattr(find_spor, "plex_find", lambda *a: (_ for _ in ()).throw(RuntimeError("nede")))
    assert find.plex_audio("movie", 4, ["x"]) is None               # Plex nede


def test_guiden_viser_sprog():
    p = pathlib.Path(__file__).resolve().parent.parent / "nyt-login"
    if str(p) not in sys.path:
        sys.path.append(str(p))
    import find_js
    s = find_js.FIND_JS
    assert "function sprogLine(d)" in s and "Originalsprog: " in s and "Findes med dansk tale" in s and "Ikke fundet med dansk tale" in s
    assert "+sprogLine(d)+" in s and "if(j.sprog)T.sprog=j.sprog" in s and ".sg.ja{" in s
