"""2.20.0: klokken (ønske klar, svar på henvendelser, kalender) og kundens valg i guiden. Alt er opdigtet."""
import datetime

import efterligning
from app import find, foelg, kunder
from test_28 import PID, post, setup  # noqa: F401  (fixture)
from test_29_watchlist import _nyt


def test_klokke(client, monkeypatch, setup):
    cid = setup
    now = find._now()
    kunder.run("DELETE FROM f_wish WHERE plex_user_id=?", (PID,))
    kunder.run("INSERT INTO f_wish (request_id, plex_user_id, customer_id, kind, tmdb, created, ready_at) VALUES (?,?,?,?,?,?,?)",
               (9901, PID, cid, "movie", 701, find._iso(now), find._iso(now - datetime.timedelta(hours=2))))
    kunder.run("INSERT INTO f_wish (request_id, plex_user_id, customer_id, kind, tmdb, created, ready_at) VALUES (?,?,?,?,?,?,?)",
               (9902, PID, cid, "movie", 702, find._iso(now), find._iso(now - datetime.timedelta(days=30))))
    kunder.run("DELETE FROM g_msg WHERE customer_id=?", (cid,))
    kunder.run("INSERT INTO g_msg (created, kind, customer_id, data, status, handled_at, reply) VALUES (?,?,?,?,?,?,?)",
               (kunder.iso(datetime.datetime.now()), "fejl", cid, '{"title": "Matrix"}', "loest", kunder.iso(datetime.datetime.now()), "Lyden er rettet"))
    kunder.run("DELETE FROM f_follow WHERE uid=?", (PID,))
    monkeypatch.setattr(foelg, "items", lambda uid: [])
    kunder.run("INSERT INTO f_follow (uid, kind, tmdb, title, created, ready_since) VALUES (?,?,?,?,?,?)",
               (PID, "movie", 703, "Fjeldet 2", find._iso(now), find._iso(now - datetime.timedelta(days=1))))
    items = post(client, "klokke", {}).json()["items"]
    kinds = [x["kind"] for x in items]
    assert kinds == ["svar", "klar", "foelg"], items
    assert items[0]["title"] == "Svar på din fejlmelding" and items[0]["text"] == "Lyden er rettet"
    assert items[1]["title"] == "Gamle Gård (1998) er klar i Plex" and items[1]["act"] == {"wish": 9901} and items[1]["id"] == "klar:9901"
    assert items[2]["title"] == "Fjeldet 2 kan ønskes nu" and items[2]["act"] == {"type": "movie", "id": 703}
    assert not any("Fjeldet er klar" in x["title"] for x in items), "over 14 dage gammelt vises ikke"
    kunder.run("DELETE FROM f_follow WHERE uid=?", (PID,))
    kunder.run("DELETE FROM g_msg WHERE customer_id=?", (cid,))


def test_prefs(monkeypatch):
    from fastapi.testclient import TestClient
    A = _nyt()
    monkeypatch.setattr(A, "PREFS_FILE", A.os.path.join(A.DATA_DIR, "indstillinger-test.json"))
    monkeypatch.setattr(A, "session", lambda req: ("77", "kunde"))
    monkeypatch.setattr(A, "has_accepted", lambda uid: True)
    c = TestClient(A.app, base_url="https://nyt.stream365.vip")
    assert c.post("/api/prefs", json={"theme": "varm", "start_off": True}).json()["theme"] == "varm"
    c.post("/api/prefs", json={"news_close": "n1"})
    c.post("/api/prefs", json={"theme": "pink", "news_close": "n2", "bell_seen": True, "news_read": ["n1", "n3"], "bell_hide": ["klar:1"], "wish_hide": ["901"]})
    p = A.prefs_for("77")
    assert p["theme"] == "varm" and p["start_off"] is True and p["news_closed"] == ["n1", "n2"] and p["news_read"] == ["n1", "n3"]
    assert p["bell_seen"].endswith("Z") and p["bell_hidden"] == ["klar:1"] and p["wish_hidden"] == ["901"]
    head = A.prefs_head("77")
    assert head.startswith("<script>window.S365P=") and "s365-start-off" in head and "<script" not in head[8:]
    assert A.prefs_for("78") == {}


def test_giv_oensker(client, monkeypatch, setup):
    """2.22.8: gratis ønsker – enkeltvis og til alle (med fravalg), uden beløb, med besked i klokken, kan fortrydes."""
    from app import oensker
    cid = setup
    monkeypatch.setattr(oensker, "kick", lambda *a, **k: None)
    kunder.run("DELETE FROM s_buy WHERE plex_user_id=?", (PID,))
    before = post(client, "mine", {}).json()["left"]["film"]
    r = client.post("/api/oensker/give", json={"customer_id": cid, "plex_user_id": PID, "film": 2, "tv": 0})
    assert r.status_code == 200, r.text
    assert post(client, "mine", {}).json()["left"]["film"] == before + 2
    g = kunder.one("SELECT * FROM s_buy WHERE plex_user_id=? AND gift=1", (PID,))
    assert g["amount"] == 0 and g["adjust_id"] is None and g["charge_id"] is None
    bell = [x for x in post(client, "klokke", {}).json()["items"] if x["kind"] == "gave"]
    assert bell and bell[0]["title"] == "Du har fået 2 ekstra ønsker 🎁" and bell[0]["text"].startswith("2 film")
    lst = client.get("/api/oensker/give_list").json()
    assert any(x["plex_user_id"] == PID for x in lst)
    r = client.post("/api/oensker/give_all", json={"film": 0, "tv": 1, "accounts": [{"customer_id": cid, "plex_user_id": PID}]})
    assert "1 sæson givet til 1 konto" in r.json()["message"]
    assert client.post("/api/oensker/give_all", json={"film": 1, "tv": 0, "accounts": []}).json()["message"].startswith("1 film givet til 0")
    assert client.delete(f"/api/oensker/buy/{g['id']}").status_code == 200
    kunder.run("DELETE FROM s_buy WHERE plex_user_id=?", (PID,))
