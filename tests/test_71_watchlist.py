"""3.57.0: Plex watchlist pr. profil – hver profil ser kun sit eget; kun kontoens admin (hovedprofilen) ser hele listen."""
from app import find, main
from test_50_buddy_profil import H, JESPER, KUNDE, _p, c  # noqa: F401


def _wl(c, uid=JESPER, **b):
    return c.post("/api/konto/find/wl", json={"uid": uid, **b}, headers=H).json()


def test_hver_profil_har_sin_egen_liste(c, monkeypatch):
    monkeypatch.setattr(find, "_sx", lambda path, **kw: {"title": "Filmen", "releaseDate": "2020-01-01", "posterPath": "/a.jpg"})
    main.kunder.run("CREATE TABLE IF NOT EXISTS g_wl (uid INTEGER, pid INTEGER, kind TEXT, tmdb INTEGER, title TEXT, year TEXT, poster TEXT, at TEXT, PRIMARY KEY (uid, pid, kind, tmdb))")
    main.kunder.run("DELETE FROM g_wl")
    jesper = _p(c, hvad="opret", navn="Jesper")["id"]
    sigi = _p(c, hvad="opret", navn="Sigi")["id"]
    _wl(c, hvad="tilfoej", pid=jesper, type="movie", id=12)
    a = _wl(c, hvad="tilfoej", pid=sigi, type="movie", id=11)
    assert [x["id"] for x in a["items"]] == [11] and a["items"][0]["title"] == "Filmen" and a["master"] is False
    assert [x["id"] for x in _wl(c, pid=jesper)["items"]] == [12] and _wl(c, pid=jesper)["master"] is True   # Jesper ser ikke Sigis
    _wl(c, hvad="tilfoej", pid=sigi, type="movie", id=12)
    assert _wl(c, hvad="andre", pid=jesper, type="movie", id=12)["andre"] is True                      # Sigi har den også – må ikke fjernes i Plex
    assert _wl(c, hvad="andre", pid=jesper, type="movie", id=13)["andre"] is False
    _wl(c, hvad="fjern", pid=sigi, type="movie", id=12)
    assert _wl(c, hvad="master", pid=sigi) == {"master": False} and _wl(c, hvad="master", pid=jesper) == {"master": True}
    assert _wl(c, hvad="fjern", pid=sigi, type="movie", id=11)["items"] == []
    assert _wl(c, pid=99999)["items"] == []                                                          # en profil fra en anden konto
    # en konto uden Buddy er sin egen admin
    assert _wl(c, KUNDE, hvad="tilfoej", type="tv", id=5)["master"] is True
