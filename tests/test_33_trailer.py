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
