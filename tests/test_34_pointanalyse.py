"""2.25.0: pointanalysen læser og regner – uden navne i oversigten."""
import json

from app import main, pointanalyse as P


def test_run(monkeypatch, tmp_path):
    monkeypatch.setattr(P, "OUT", str(tmp_path / "p.json"))
    monkeypatch.setattr(main, "INSTANCES", {"radarr": {"type": "radarr", "url": "x", "apikey": "k"},
                                            "sonarr2": {"type": "sonarr", "url": "y", "apikey": "k"}})
    def get(inst, path, **p):
        if inst["type"] == "radarr":
            return [{"runtime": 120, "movieFile": {"size": 8e9, "quality": {"quality": {"resolution": 1080}}}},
                    {"runtime": 100, "movieFile": {"size": 50e9, "quality": {"quality": {"resolution": 2160}}}}]
        return [{"runtime": 45, "statistics": {"episodeFileCount": 10, "sizeOnDisk": 15e9}, "seasons": [{"seasonNumber": 1}]}]
    monkeypatch.setattr(P, "get", get)
    now = P.NOW.isoformat()
    def sx(method, path, **kw):
        if path == "/request":
            return {"results": [
                {"type": "movie", "createdAt": now, "media": {"tmdbId": 1}, "requestedBy": {"id": 7}, "status": 2},
                {"type": "tv", "createdAt": now, "media": {"tmdbId": 2}, "requestedBy": {"id": 7}, "status": 2, "seasons": [{"seasonNumber": 1}]},
                {"type": "movie", "createdAt": now, "media": {"tmdbId": 3}, "requestedBy": {"id": 8}, "status": 3}]}
        if path == "/movie/1":
            return {"runtime": 110}
        if path == "/tv/2":
            return {"episodeRunTime": [42], "seasons": [{"seasonNumber": 1, "episodeCount": 10}]}
        return {}
    monkeypatch.setattr(P.oensker, "_sx", sx)
    monkeypatch.setattr(main, "OVERSAETTER_URL", "http://ov"); monkeypatch.setattr(main, "OVERSAETTER_TOKEN", "t")
    def ov(path, params=None):
        if path == "/api/spend":
            return {"days": [{"day": "2026-11-02", "type": "movie", "titles": 2, "usd": 0.5}], "budget_usd": 120}
        return {"items": [{"media_type": "movie", "cost_usd": 0.25}, {"media_type": "episode", "cost_usd": 0.05}]}
    monkeypatch.setattr(main, "ov_get", ov)
    r = P.run()
    assert r["bibliotek"]["radarr"]["gb_pr_time"]["1080p"]["median"] == 4.0
    assert r["bibliotek"]["sonarr2"]["gb_pr_time"]["median"] == 2.0
    w = r["oensker"]
    assert w["film"]["antal"] == 1 and w["saesoner"]["antal"] == 1 and w["saesoner"]["timer"]["median"] == 7.0
    assert w["fordeling_pr_bruger"] == [2]
    assert r["oversaettelser"]["pr_maaned"]["2026-11"]["usd"] == 0.5
    assert "guide" in r and json.load(open(tmp_path / "p.json"))["dage"] == P.DAYS
