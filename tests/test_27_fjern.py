"""2.7.0: Kunden fjerner sit eget Seerr-ønske i Min konto, så længe intet er hentet. Alt er opdigtet."""

import pytest

import efterligning
from app import beskeder, kob, kunder, main, oensker

TOKEN = "t" * 40
H = {"X-Nyt-Token": TOKEN}
PID = 7201
SID = 66
NAME = "Bo F. Opdigtet"


def req(rid, kind, tmdb, ext, seasons=None, by=SID, ms=3):
    r = {"id": rid, "type": kind, "status": 2, "createdAt": f"2026-11-2{rid % 10}T10:00:00.000Z", "requestedBy": {"id": by},
         "media": {"tmdbId": tmdb, "status": ms, "externalServiceId": ext}}
    if seasons:
        r["seasons"] = [{"seasonNumber": s} for s in seasons]
    return r


@pytest.fixture(autouse=True)
def setup(client, monkeypatch):
    monkeypatch.setattr(kob, "TOKEN", TOKEN)
    kob._rate.clear()
    url = main.os.environ["UPTIME_URL"].replace("/uptime", "/seerr")
    for m in (beskeder, oensker):
        monkeypatch.setattr(m, "SEERR_URL", url)
        monkeypatch.setattr(m, "SEERR_APIKEY", "test")
    run = kunder.run
    for o in kunder.rows("SELECT id FROM k_customers WHERE name=?", (NAME,)):
        for t in ("k_services", "k_events"):
            run(f"DELETE FROM {t} WHERE customer_id=?", (o["id"],))
    run("DELETE FROM k_customers WHERE name=?", (NAME,))
    cid = run("INSERT INTO k_customers (name, status, kind, method, freq, cycle, due_day, created) VALUES (?,'aktiv','kunde','MobilePay','kvartal',2,1,'2026-11-12')", (NAME,))
    run("INSERT INTO k_services (customer_id, service, price, plex_user_id, username, active) VALUES (?,?,?,?,?,1)", (cid, "plex", 120, PID, "s365bfo"))
    main.kv_set("oensker_state", {"at": "x", "can": [{"seerr_id": SID, "plex_user_id": PID}], "usage": {}})
    efterligning.SEERR["requests"] = [req(911, "movie", 501, 201), req(912, "movie", 502, 202), req(913, "tv", 601, 301, [2]),
                                      req(914, "movie", 503, 203, by=99)]
    efterligning.ARR.update(queue={"radarr": [{"movieId": 202}]}, calls=[],
                            movies={201: {"id": 201, "hasFile": False, "tags": [7]}, 202: {"id": 202, "hasFile": False, "tags": [7]},
                                    203: {"id": 203, "hasFile": False, "tags": [7]}},
                            series={301: {"id": 301, "tags": [7], "seasons": [{"seasonNumber": 1, "monitored": True}, {"seasonNumber": 2, "monitored": True}]}},
                            episodes={301: [{"id": 1, "seasonNumber": 1, "hasFile": True}, {"id": 2, "seasonNumber": 2, "hasFile": False},
                                            {"id": 3, "seasonNumber": 2, "hasFile": False}]})
    run("DELETE FROM s_used WHERE request_id IN (911,912,913)")
    run("INSERT INTO s_used (request_id, plex_user_id, kind, units, created) VALUES (911,?,'film',1,'2026-11-21')", (PID,))
    yield cid
    efterligning.SEERR["requests"] = []
    efterligning.ARR.update(queue={}, movies={}, series={}, episodes={}, calls=[])


def wishes(client):
    return {w["id"]: w for w in client.post("/api/konto/mig", json={"uid": PID}, headers=H).json()["wishes"]}


def test_which_can_be_removed(client):
    w = wishes(client)
    assert w[911]["can_remove"] and w[911]["status"] == "Venter", "intet fundet endnu – står som Venter, ikke Hentes"
    assert not w[912]["can_remove"] and w[912]["status"] == "Hentes", "i køen i Radarr"
    assert w[913]["can_remove"], "sæson 2 har ingen filer"
    assert 914 not in w


def test_remove_movie_deletes_in_seerr_and_radarr_and_refunds(client, setup):
    r = client.post("/api/konto/fjern", json={"uid": PID, "id": 911}, headers=H)
    assert r.status_code == 200, r.text
    assert r.json()["refunded"] and 911 not in {x["id"] for x in r.json()["wishes"]}
    assert 911 in efterligning.SEERR["deleted"]
    assert ("DELETE", "radarr", "movie/201", {"deleteFiles": "false", "addImportExclusion": "false"}, None) in efterligning.ARR["calls"]
    assert not kunder.one("SELECT 1 x FROM s_used WHERE request_id=911"), "det købte ønske er givet tilbage"
    ev = [e["text"] for e in kunder.rows("SELECT text FROM k_events WHERE customer_id=?", (setup,))]
    assert any("Fjernede sit Seerr-ønske Den Opdigtede Film" in t and "købt ønske givet tilbage" in t for t in ev)


def test_cannot_remove_when_downloading_or_others(client):
    r = client.post("/api/konto/fjern", json={"uid": PID, "id": 912}, headers=H)
    assert r.status_code == 409 and "hentet" in r.json()["detail"]
    assert client.post("/api/konto/fjern", json={"uid": PID, "id": 914}, headers=H).status_code == 404, "andres ønsker kan ikke fjernes"
    assert not [c for c in efterligning.ARR["calls"] if c[0] == "DELETE"]


def test_remove_season_only_unmonitors(client):
    r = client.post("/api/konto/fjern", json={"uid": PID, "id": 913}, headers=H)
    assert r.status_code == 200, r.text
    calls = efterligning.ARR["calls"]
    assert not [c for c in calls if c[0] == "DELETE"], "serien har filer – den slettes ikke"
    put = next(c for c in calls if c[2] == "series/301")
    assert [s["monitored"] for s in put[4]["seasons"]] == [True, False]
    assert ("PUT", "sonarr2", "episode/monitor", {}, {"episodeIds": [2, 3], "monitored": False}) in calls


def test_other_customer_wants_it_too(client):
    efterligning.SEERR["requests"].append(req(915, "movie", 501, 201, by=99))
    assert client.post("/api/konto/fjern", json={"uid": PID, "id": 911}, headers=H).status_code == 200
    assert not [c for c in efterligning.ARR["calls"] if c[0] == "DELETE"], "en anden kunde har også ønsket filmen"
