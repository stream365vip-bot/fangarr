"""2.7.0: Fra guiden – Henvis en ven, Meld en fejl og Ønsker til abonnementet fra Min konto. Alt er opdigtet."""

import json

import pytest

from app import henvend, kob, kunder, main, nykunde

TOKEN = "t" * 40
H = {"X-Nyt-Token": TOKEN}
PID = 7101
NAME = "Lone B. Opdigtet"


@pytest.fixture(autouse=True)
def setup(client, monkeypatch):
    monkeypatch.setattr(kob, "TOKEN", TOKEN)
    kob._rate.clear()
    run = kunder.run
    for o in kunder.rows("SELECT id FROM k_customers WHERE name=?", (NAME,)):
        for t in ("k_services", "k_iptv", "k_charges", "k_events", "g_msg"):
            run(f"DELETE FROM {t} WHERE customer_id=?", (o["id"],))
    run("DELETE FROM k_customers WHERE name=?", (NAME,))
    run("DELETE FROM k_services WHERE plex_user_id=?", (PID,))
    cid = run("INSERT INTO k_customers (name, status, kind, method, freq, cycle, due_day, phone, created) VALUES"
              " (?,'aktiv','kunde','MobilePay','kvartal',2,1,'87654321','2026-11-12T10:00:00')", (NAME,))
    run("INSERT INTO k_services (customer_id, service, price, plex_user_id, username, active) VALUES (?,?,?,?,?,1)",
        (cid, "plex", 120, PID, "s365lbo1112"))
    run("INSERT INTO k_services (customer_id, service, price, active) VALUES (?,?,?,1)", (cid, "iptv", 150))
    run("INSERT INTO k_iptv (customer_id, label, username, password, expires) VALUES (?,?,?,?,?)", (cid, "", "lone365", "Q7-PL-22", "2027-03-18"))
    main.kv_set(nykunde.SETTINGS_KEY, {"referral_on": True, "referral_until": "2099-01-01"})
    yield cid
    main.kv_set(nykunde.SETTINGS_KEY, {})


def post(client, kind, body):
    return client.post(f"/api/konto/send/{kind}", json={"uid": PID, **body}, headers=H)


def test_no_since_and_no_iptv_expiry(client):
    d = client.post("/api/konto/mig", json={"uid": PID}, headers=H).json()
    assert "since" not in d["subscription"], "\"Kunde siden\" vises ikke længere (datoen passede ikke)"
    assert "expires" not in d["logins"]["iptv"][0]
    assert d["options"]["referral"] and ["sms", "SMS"] in d["options"]["methods"]
    assert "stop_iptv" in [o[0] for o in d["options"]["aendring"]] and "add_iptv" not in [o[0] for o in d["options"]["aendring"]]
    assert d["inbox"] == {"ven": [], "fejl": [], "aendring": []}


def test_send_needs_token(client):
    assert client.post("/api/konto/send/ven", json={"uid": PID}).status_code == 404


@pytest.mark.parametrize("method,value,link,show", [
    ("sms", "12 34 56 78", "sms:+4512345678", "12 34 56 78"),
    ("sms", "+46 70 123 45 67", "sms:+46701234567", "+46701234567"),
    ("tg", "@per_hansen", "https://t.me/per_hansen", "@per_hansen"),
    ("tg", "https://t.me/perhansen", "https://t.me/perhansen", "@perhansen"),
    ("fb", "https://www.facebook.com/per.hansen.12", "https://www.facebook.com/per.hansen.12", "facebook.com/per.hansen.12"),
    ("fb", "m.me/per.hansen.12", "https://m.me/per.hansen.12", "m.me/per.hansen.12"),
])
def test_contact_links(method, value, link, show):
    assert henvend.contact(method, value) == (link, show)


@pytest.mark.parametrize("method,value", [("sms", "1234"), ("fb", "https://evil.example/x"), ("tg", "@ab"), ("xx", "1")])
def test_contact_rejects(method, value):
    with pytest.raises(ValueError):
        henvend.contact(method, value)


def test_referral_flow(client, setup):
    r = post(client, "ven", {"name": "Per Hansen", "method": "sms", "value": "12345678", "note": "Vil gerne have IPTV", "consent": False})
    assert r.status_code == 400 and "flueben" in r.json()["detail"]
    sent = []
    henvend.D["telegram"], old = sent.append, henvend.D["telegram"]
    r = post(client, "ven", {"name": "Per Hansen", "method": "sms", "value": "12345678", "note": "Vil gerne have IPTV", "consent": True})
    assert r.status_code == 200, r.text
    assert r.json()["items"]["ven"][0] == {"title": "Per Hansen", "date": r.json()["items"]["ven"][0]["date"], "status": "Sendt", "done": False, "reply": ""}
    henvend.D["telegram"] = old
    msg = sent[0]
    assert "Lone B. Opdigtet" in msg and "Per Hansen" in msg
    assert "12345678" not in msg and "sms:" not in msg, "telefon og links kommer aldrig i Telegram"
    lst = client.get("/api/fraguiden").json()
    it = next(x for x in lst["items"] if x["customer_id"] == setup)
    assert it["data"]["link"] == "sms:+4512345678" and lst["new"]["ven"] >= 1
    assert client.get("/api/overview").json()["fraguiden"]["ven"] >= 1
    r = client.post(f"/api/fraguiden/{it['id']}", json={"status": "kunde", "reply": "Velkommen til Per!"})
    assert r.json()["status_da"] == "Blev kunde"
    d = client.post("/api/konto/mig", json={"uid": PID}, headers=H).json()
    assert d["inbox"]["ven"][0]["status"] == "Blev kunde ✓" and d["inbox"]["ven"][0]["reply"] == "Velkommen til Per!"
    assert "sms:" not in json.dumps(d) and "12345678" not in json.dumps(d), "kunden får ikke vennens nummer tilbage"
    ev = [e["text"] for e in kunder.rows("SELECT text FROM k_events WHERE customer_id=?", (setup,))]
    assert any("henviste Per Hansen" in t for t in ev) and any("markeret blev kunde" in t for t in ev)


def test_referral_closed(client):
    main.kv_set(nykunde.SETTINGS_KEY, {"referral_on": False})
    r = post(client, "ven", {"name": "Per Hansen", "method": "tg", "value": "@per_hansen", "consent": True})
    assert r.status_code == 400 and "ikke åben" in r.json()["detail"]


def test_fejl_and_limit(client, setup):
    assert post(client, "fejl", {"what": "titel", "device": "tv", "title": "", "text": "Den mangler"}).status_code == 400
    for i in range(henvend.PER_DAY):
        kob._rate.clear()
        r = post(client, "fejl", {"what": "plex", "device": "tv", "text": f"Billedet hakker {i}"})
        assert r.status_code == 200, r.text
    kob._rate.clear()
    assert post(client, "fejl", {"what": "plex", "device": "tv", "text": "Igen"}).status_code == 429
    it = client.get("/api/fraguiden?kind=fejl").json()["items"][0]
    assert it["what_da"] == "Plex" and it["device_da"] == "Tv"


def test_aendring(client, setup):
    assert post(client, "aendring", {"choice": "add_iptv"}).status_code == 400, "har allerede IPTV"
    assert post(client, "aendring", {"choice": "freq", "freq": "kvartal"}).status_code == 400, "samme hyppighed som nu"
    r = post(client, "aendring", {"choice": "freq", "freq": "maaned", "text": "Fra januar"})
    assert r.status_code == 200 and r.json()["items"]["aendring"][0]["title"] == "Skift hvor tit jeg betaler: månedlig"
    assert post(client, "aendring", {"choice": "freq", "freq": "aar"}).status_code == 400, "samme ønske er allerede åbent"
    assert post(client, "aendring", {"choice": "andet", "text": ""}).status_code == 400
    c = kunder.one("SELECT freq FROM k_customers WHERE id=?", (setup,))
    assert c["freq"] == "kvartal", "Fangarr ændrer aldrig abonnementet selv"
    it = client.get("/api/fraguiden?kind=aendring").json()["items"][0]
    assert client.post(f"/api/fraguiden/{it['id']}", json={"status": "forkert"}).status_code == 400
    assert client.post(f"/api/fraguiden/{it['id']}", json={"status": "udfoert"}).json()["status_da"] == "Udført"
