"""2.24.0: traileren afspilles i titelkortet, når YouTube tillader det."""
import pytest

from app import find


class R:
    def __init__(self, code):
        self.status_code = code


def _d(*vids):
    return {"relatedVideos": [{"site": "YouTube", "type": t, "key": k} for t, k in vids]}


@pytest.mark.youtube
def test_vaelger_foerste_der_maa_afspilles(monkeypatch):
    find._YT.clear()
    codes = {"gone": 404, "blok": 401, "ok": 200}
    monkeypatch.setattr(find.httpx, "get", lambda url, params, timeout: R(codes[params["url"].split("=")[-1]]))
    t = find._trailer(_d(("Trailer", "gone"), ("Trailer", "blok"), ("Teaser", "ok")))
    assert t == {"trailer": "https://www.youtube.com/watch?v=ok", "trailer_key": "ok", "trailer_embed": True}


@pytest.mark.youtube
def test_kun_youtube_giver_link(monkeypatch):
    find._YT.clear()
    monkeypatch.setattr(find.httpx, "get", lambda url, params, timeout: R(401))
    t = find._trailer(_d(("Trailer", "x1")))
    assert t["trailer_embed"] is False and t["trailer"].endswith("x1")


@pytest.mark.youtube
def test_netfejl_proever_afspilning(monkeypatch):
    find._YT.clear()
    def boom(*a, **k):
        raise OSError("nede")
    monkeypatch.setattr(find.httpx, "get", boom)
    assert find._trailer(_d(("Trailer", "x2")))["trailer_embed"] is True


def test_trailer_foer_teaser_og_ingen():
    assert find._trailer({})["trailer"] == ""
    assert find._trailer(_d(("Teaser", "t"), ("Trailer", "a")))["trailer_key"] == "a"


def test_plex_knap(monkeypatch):
    """3.3.3: titler i Plex får adressen til titlen i vores Plex."""
    from app import find, find_spor
    find._POPEN.clear()
    monkeypatch.setattr(find_spor, "plex_find", lambda kind, tmdb, n: {"key": "123", "library": "Film"} if n == "The Odyssey" else None)
    monkeypatch.setattr(find_spor, "plex_link", lambda key: f"https://app.plex.tv/desktop/#!/server/x/details?key=%2Flibrary%2Fmetadata%2F{key}")
    r = find.plex_open("movie", 1, ["Odysseen", "The Odyssey"])
    assert r["library"] == "Film" and r["url"].endswith("%2F123")
    monkeypatch.setattr(find_spor, "plex_find", lambda *a: None)
    assert find.plex_open("movie", 1, ["x"])["library"] == "Film"     # gemt
    assert find.plex_open("movie", 2, ["x"]) == {}
