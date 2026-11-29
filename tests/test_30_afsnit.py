"""2.9.10: afsnit i Plex i guiden (Toppen af poppen: sæson 14 lå i Plex, men guiden sagde "Kommer automatisk")."""


def _setup(monkeypatch, peps):
    from app import find, find_spor
    find._PEPS.clear()
    monkeypatch.setattr(find_spor, "plex_find", lambda kind, tmdb, title: {"key": "9", "library": "Serier", "guid": ""})
    leaves = [{"parentIndex": sn, "index": en, "title": f"Afsnit {en}"} for sn, eps in peps.items() for en in eps]
    monkeypatch.setattr(find_spor, "_plex_get", lambda path, **k: {"Metadata": leaves} if path.endswith("/allLeaves") else {})
    return find


def test_plex_episodes_og_saeson(monkeypatch):
    find = _setup(monkeypatch, {13: [1, 2, 3, 4], 14: [1, 2, 3, 4, 5, 6]})
    assert find.plex_episodes(77, ["Toppen af poppen"]) == {13: {1: "Afsnit 1", 2: "Afsnit 2", 3: "Afsnit 3", 4: "Afsnit 4"},
                                                            14: {e: f"Afsnit {e}" for e in range(1, 7)}}

    def sx(path, **k):
        if path == "/tv/77/season/13":
            return {"episodes": [{"episodeNumber": e, "name": f"Navn {e}", "airDate": "2022-01-01"} for e in range(1, 7)]}
        return {"name": "Toppen af poppen"}
    monkeypatch.setattr(find, "_sx", sx)
    r = find.season_episodes(77, 13)
    assert r["inplex"] == 4 and [e["plex"] for e in r["episodes"]] == [True] * 4 + [False] * 2
    assert r["episodes"][0]["title"] == "Afsnit 1" and r["episodes"][5]["title"] == "Navn 6"


def test_plex_episodes_plex_nede(monkeypatch):
    from app import find, find_spor
    find._PEPS.clear()
    monkeypatch.setattr(find_spor, "plex_find", lambda *a: (_ for _ in ()).throw(RuntimeError("nede")))
    assert find.plex_episodes(77, ["x"]) is None and 77 not in find._PEPS
