"""2.6.0: Min konto i guiden (/api/konto/...). Alle navne, konti og koder er opdigtede."""

import pytest

import efterligning
from app import beskeder, kob, konto, kunder, main

TOKEN = "t" * 40
H = {"X-Nyt-Token": TOKEN}
PID = 7001


@pytest.fixture(autouse=True)
def setup(client, monkeypatch):
    monkeypatch.setattr(kob, "TOKEN", TOKEN)
    url = main.os.environ["UPTIME_URL"].replace("/uptime", "/seerr")
    from app import oensker
    for m in (beskeder, oensker):
        monkeypatch.setattr(m, "SEERR_URL", url)
        monkeypatch.setattr(m, "SEERR_APIKEY", "test")
    run = kunder.run
    for o in kunder.rows("SELECT id FROM k_customers WHERE name='Mette K. Opdigtet'"):
        for t in ("k_services", "k_iptv", "k_charges", "k_events"):
            run(f"DELETE FROM {t} WHERE customer_id=?", (o["id"],))
    run("DELETE FROM k_customers WHERE name='Mette K. Opdigtet'")
    run("DELETE FROM k_services WHERE plex_user_id=?", (PID,))
    cid = run("INSERT INTO k_customers (name, status, kind, method, freq, cycle, due_day, phone, email, created) VALUES"
              " ('Mette K. Opdigtet','aktiv','kunde','MobilePay','kvartal',2,1,'12345678','mette@eksempel.dk','2025-03-04T10:00:00')")
    cid = kunder.one("SELECT id FROM k_customers WHERE name='Mette K. Opdigtet'")["id"]
    run("INSERT INTO k_services (customer_id, service, price, plex_user_id, username, email, password, active) VALUES (?,?,?,?,?,?,?,1)",
        (cid, "plex", 120, PID, "s365mko0304", "s365mko0304@stream365.vip", "Tog-Kop-4740"))
    run("INSERT INTO k_services (customer_id, service, price, active) VALUES (?,?,?,1)", (cid, "iptv", 50))
    run("INSERT INTO k_iptv (customer_id, label, username, password, expires) VALUES (?,?,?,?,?)", (cid, "Linje 1", "mette365", "8F3K-29QL", "2027-03-01"))
    run("INSERT INTO k_charges (customer_id, period, amount, base, requested_at, paid_at, created) VALUES (?,?,?,?,?,?,?)",
        (cid, "2026-08", 510, 510, "2026-08-01T08:00:00", "2026-08-03T12:00:00", "2026-08-01T08:00:00"))
    main.kv_set("oensker_state", {"at": "x", "can": [{"seerr_id": 55, "plex_user_id": PID}], "usage": {str(PID): {"film": 2, "tv": 0}}})
    run("INSERT OR REPLACE INTO s_pkg (plex_user_id, customer_id, package, started) VALUES (?,?,?,?)", (PID, cid, "populaer", "2026-11-01"))
    efterligning.SEERR["requests"] = [
        {"id": 901, "type": "movie", "status": 2, "createdAt": "2026-11-20T10:00:00.000Z", "requestedBy": {"id": 55, "plexId": PID},
         "media": {"tmdbId": 501, "status": 5}},
        {"id": 902, "type": "tv", "status": 2, "createdAt": "2026-11-26T10:00:00.000Z", "requestedBy": {"id": 55, "plexId": PID},
         "media": {"tmdbId": 601, "status": 3}, "seasons": [{"seasonNumber": 2}]},
        {"id": 903, "type": "movie", "status": 2, "createdAt": "2026-11-27T10:00:00.000Z", "requestedBy": {"id": 99, "plexId": 1},
         "media": {"tmdbId": 502, "status": 2}}]
    yield cid
    efterligning.SEERR["requests"] = []
    run("DELETE FROM s_pkg WHERE plex_user_id=?", (PID,))


def test_needs_token(client):
    assert client.post("/api/konto/mig", json={"uid": PID}).status_code == 404
    assert client.post("/api/konto/mig", json={"uid": PID}, headers={"X-Nyt-Token": "forkert" * 8}).status_code == 404


def test_unknown_account(client):
    r = client.post("/api/konto/mig", json={"uid": 424242}, headers=H)
    assert r.json() == {"status": "ukendt"}


def test_overview_has_own_data_but_no_secrets(client, setup):
    d = client.post("/api/konto/mig", json={"uid": PID}, headers=H).json()
    assert d["status"] == "kunde" and d["first_name"] == "Mette"
    sub = d["subscription"]
    assert sub["cycle"] == "hvert kvartal" and sub["method"] == "MobilePay"
    assert {s["name"] for s in sub["services"]} >= {"Plex", "IPTV"}
    assert d["payments"]["history"][0]["amount"] == 510
    assert d["payments"]["next"] and d["payments"]["next"]["months"] == 3
    assert d["seerr"]["package"]["film_left"] == d["seerr"]["package"]["film"] - 2
    titles = [w["title"] for w in d["wishes"]]
    assert len(titles) == 2, "kun kundens egne ønsker"
    assert d["wishes"][0]["status"] == "Venter" and d["wishes"][0]["can_remove"], "2.7.0: ikke sendt til Sonarr endnu"
    assert d["wishes"][1]["status"] == "Klar i Plex" and not d["wishes"][1]["can_remove"]
    assert d["logins"]["plex"][0]["username"] == "s365mko0304" and d["logins"]["plex"][0]["has_password"]
    assert d["logins"]["iptv"][0]["username"] == "mette365"
    raw = str(d)
    for secret in ("Tog-Kop-4740", "8F3K-29QL", "12345678", "mette@eksempel.dk"):
        assert secret not in raw, "koder, telefon og kundens egen e-mail sendes aldrig med i oversigten"


def test_show_code_only_own_and_logged(client, setup):
    d = client.post("/api/konto/mig", json={"uid": PID}, headers=H).json()
    sid = d["logins"]["plex"][0]["id"]
    iid = d["logins"]["iptv"][0]["id"]
    assert client.post("/api/konto/kode", json={"uid": PID, "kind": "plex", "id": sid}, headers=H).json() == {"password": "Tog-Kop-4740"}
    assert client.post("/api/konto/kode", json={"uid": PID, "kind": "iptv", "id": iid}, headers=H).json() == {"password": "8F3K-29QL"}
    assert client.post("/api/konto/kode", json={"uid": 424242, "kind": "plex", "id": sid}, headers=H).status_code == 404
    ev = kunder.rows("SELECT text FROM k_events WHERE customer_id=? AND kind='guide'", (setup,))
    assert len(ev) >= 2 and all("Tog-Kop" not in e["text"] for e in ev)
    for _ in range(12):
        r = client.post("/api/konto/kode", json={"uid": PID, "kind": "plex", "id": sid}, headers=H)
    assert r.status_code == 429, "grænse for, hvor tit koderne kan hentes"
