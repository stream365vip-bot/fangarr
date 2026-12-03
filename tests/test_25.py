"""2.5.0: Ny kunde, Stop kunde, Genåbn, prøveperiode og henvisning.

Plex-serveren og plex.tv er efterlignet (tests/efterligning.py). Alle navne, konti og kodeord er opdigtede.
"""

import datetime
import json
import re

import pytest

import efterligning
from app import main, nykunde, tg

CHAT = 731397952


@pytest.fixture(autouse=True)
def plex(client):
    base = main.os.environ["SONARR2_URL"].rsplit("/", 1)[0]
    old = (nykunde.PLEX_URL, nykunde.PLEX_TOKEN, nykunde.PLEX_TV)
    nykunde.PLEX_URL, nykunde.PLEX_TOKEN, nykunde.PLEX_TV = base + "/pms", "ejer", base + "/plextv"
    nykunde._mid.update(id="", at=0.0)
    efterligning.ptv_reset()
    main.kv_set(nykunde.SETTINGS_KEY, {"trial_hour": 0, "stop_hour": 0, "referral_until": "2999-01-01"})
    main.kv_set(nykunde.TRIAL_KEY, {})
    yield
    nykunde.PLEX_URL, nykunde.PLEX_TOKEN, nykunde.PLEX_TV = old


def _press(data):
    m = {"message_id": 1, "chat": {"id": CHAT}, "text": "besked", "reply_markup": {"inline_keyboard": [[{"text": "x", "callback_data": data}]]}}
    return tg.handle_callback({"id": "cb1", "from": {"id": CHAT}, "message": m, "data": data})


def _buttons():
    kb = efterligning.TG["sent"][-1].get("reply_markup") or {}
    return {b["text"]: b["callback_data"] for row in kb.get("inline_keyboard") or [] for b in row}


def _new(client, name="Test S. Kundesen", **kw):
    f = client.post("/api/forloeb/forslag", json={"name": name}).json()
    body = {"name": name, "method": "MobilePay", "freq": "kvartal", "price": 120, "tg": "@testkunde", **f, **kw}
    r = client.post("/api/forloeb/ny", json=body)
    assert r.status_code == 200, r.text
    return r.json(), f


def _charges(cid):
    return main.kunder.rows("SELECT * FROM k_charges WHERE customer_id=? ORDER BY id", (cid,))


def test_suggestion_and_password(client):
    f = client.post("/api/forloeb/forslag", json={"name": "John S. Smith"}).json()
    d = main.now()
    assert f["username"] == f"s365jss{d.month:02d}{d.day:02d}"
    assert f["email"] == f["username"] + "@stream365.vip"
    assert re.fullmatch(r"[A-Z][a-z]+-[A-Z][a-z]+-\d{4}", f["password"]), "to ord uden æøå + fire tal – let at taste på et tv"
    assert nykunde.initials("Anne-Marie Østergaard Hansen") == "amh", "første, anden og sidste – æøå laves om"
    assert nykunde.initials("Ørn Ågesen") == "oa"
    for _ in range(200):
        assert re.fullmatch(r"[A-Za-z]+-[A-Za-z]+-\d{4}", nykunde.password())


def test_new_customer_first_charge_and_taken_username(client):
    fl, f = _new(client, "Bent Testmand")
    c = main.kunder.one("SELECT * FROM k_customers WHERE id=?", (fl["customer_id"],))
    assert c["status"] == "aktiv" and c["freq"] == "kvartal" and c["cycle"] == main.now().month and c["due_day"] == main.now().day
    assert c["email"] == "", "Plex-kontoens adresse er ikke kundens egen e-mail"
    ch = _charges(c["id"])
    assert len(ch) == 1 and ch[0]["amount"] == 360, "første opkrævning i dag for hele kvartalet"
    sv = main.kunder.one("SELECT * FROM k_services WHERE customer_id=? AND service='plex'", (c["id"],))
    assert sv["username"] == f["username"] and sv["password"] == f["password"]
    assert f["password"] not in json.dumps(client.get(f"/api/kunder/customers/{c['id']}").json()), "kodeordet vises kun bag Vis"
    r = client.post("/api/forloeb/ny", json={"name": "Bent Testmand", "method": "MobilePay", "price": 120, **f})
    assert r.status_code == 400 and "allerede brugt" in r.text
    assert client.get("/api/forloeb/ledigt", params={"username": f["username"]}).json()["taken"]
    nxt = client.post("/api/forloeb/forslag", json={"name": "Bent Testmand"}).json()["username"]
    assert nxt != f["username"] and nxt.startswith(f["username"]), "Fangarr foreslår et ledigt navn"


def test_account_steps_all_ok_and_secrets_stay_out(client):
    fl, f = _new(client, "Carla Prøvesen")
    efterligning.ptv_account(777001, f["username"], f["email"], f["password"])
    efterligning.TAUTULLI["users"][777001] = {"user_id": 777001, "username": f["username"], "friendly_name": f["username"],
                                              "keep_history": 0, "allow_guest": 0}
    sent_before = len(efterligning.TG["sent"])
    fl = client.post(f"/api/forloeb/{fl['customer_id']}/konto", json={}).json()
    st = {s["key"]: s["state"] for s in fl["steps"]}
    assert st == {"login": "ok", "settings": "ok", "share": "ok", "accept": "ok", "link": "ok", "seerr": "sprunget", "navn": "ok"}, fl["steps"]
    # 3.12.0: kundens navn sat i Tautulli – og brugerens øvrige valg i Tautulli er bevaret (ældre Tautulli nulstiller ellers)
    tu = efterligning.TAUTULLI["users"][777001]
    assert tu["friendly_name"] == "Carla Prøvesen" and tu["keep_history"] == 0 and tu["allow_guest"] == 0
    assert main.kunder.one("SELECT friendly_name FROM k_plex WHERE user_id=777001")["friendly_name"] == "Carla Prøvesen"
    assert fl["plex_user_id"] == 777001
    sh = efterligning.PLEXTV["shares"]
    assert len(sh) == 1 and sh[0]["accepted"] and sh[0]["user_id"] == 777001
    share_call = next(b for k, b in efterligning.PLEXTV["calls"] if k == "share")
    assert share_call["shared_server"]["library_section_ids"] == [900001, 900002, 900003, 900004], "alle fire biblioteker (plex.tv-id)"
    assert not any(k in ("user", "user/privacy") for k, _ in efterligning.PLEXTV["calls"]), "sprog og privatliv sættes i hånden (plex.tv afviser)"
    profile = next(q for k, q in efterligning.PLEXTV["calls"] if k == "user/profile")
    assert profile["defaultSubtitleLanguage"] == "da" and profile["autoSelectSubtitle"] == "2"
    oo = {q["key"]: q["value"] for k, q in efterligning.PLEXTV["calls"] if k.endswith("opt_outs")}
    assert oo == nykunde.OPT_OUTS and oo["scrobbling"] == "opt_in" and oo["includeSocialProof"] == "opt_out", "mediekilder og Opdag fra, synk til"
    assert profile["mediaReviewsVisibility"] == "3", "Intet indhold"
    dump = json.dumps(main.kv_get(nykunde.STEPS_KEY, {})) + json.dumps(efterligning.TG["sent"][sent_before:])
    assert f["password"] not in dump and "tok777001" not in dump, "kodeord og kontoens nøgle gemmes og sendes aldrig"
    p = main.kunder.one("SELECT * FROM k_plex WHERE user_id=777001")
    assert p and p["active"] == 1 and p["friendly_name"] == "Carla Prøvesen"


def test_account_step_failures_are_isolated(client):
    fl, f = _new(client, "Dennis Fejlsen")
    fl = client.post(f"/api/forloeb/{fl['customer_id']}/konto", json={}).json()
    st = {s["key"]: s for s in fl["steps"]}
    assert st["login"]["state"] == "fejl" and "kodeord" in st["login"]["text"], "kontoen findes ikke endnu"
    assert st["share"]["state"] == "ok", "deling kan laves uden login (med brugernavnet)"
    assert st["accept"]["state"] == "fejl" and "app.plex.tv" in st["accept"]["text"]
    efterligning.ptv_account(777002, f["username"], f["email"], f["password"])
    efterligning.PLEXTV["fail"].add("opt_outs")
    fl = client.post(f"/api/forloeb/{fl['customer_id']}/konto", json={"only": ["login", "settings", "accept", "link"]}).json()
    st = {s["key"]: s for s in fl["steps"]}
    assert st["login"]["state"] == "ok" and st["link"]["state"] == "ok"
    assert st["settings"]["state"] == "delvis" and "mediekilder" in st["settings"]["text"], "kun det delskridt, der fejlede, skal gøres i hånden"


def test_welcome_queue_fills_login_without_storing_password(client):
    fl, f = _new(client, "Ella Velkomsen")
    r = client.post(f"/api/forloeb/{fl['customer_id']}/velkomst").json()
    q = client.get(f"/api/beskeder/koe/{r['queue_id']}").json()
    txt = q["items"][0]["text"]
    assert f["username"] in txt and f["password"] in txt and "{kodeord}" not in txt
    raw = main.kunder.one("SELECT data FROM b_items WHERE queue_id=?", (r["queue_id"],))["data"]
    assert f["password"] not in raw, "kodeordet hentes først, når køen vises – gemmes ikke i køen"
    assert {t["kind"] for t in client.get("/api/beskeder/skabeloner").json()["templates"]} >= {"login", "farvel"}


def test_referral_free_month_and_reward_after_payment(client):
    ref, _ = _new(client, "Frede Henviser")
    new, _ = _new(client, "Gitte Henvist", referred_by=ref["customer_id"])
    ch = _charges(new["customer_id"])
    assert ch[0]["amount"] == 240, "3 måneder minus én gratis"
    assert "Gratis måned – henvist af Frede" in ch[0]["detail"]
    nykunde.rewards()
    assert not main.kunder.rows("SELECT * FROM k_adjust WHERE customer_id=? AND remaining>0", (ref["customer_id"],)), "ingen rabat før betaling"
    client.post(f"/api/kunder/charges/{ch[0]['id']}", json={"action": "paid"})
    assert nykunde.rewards() == 1
    adj = main.kunder.rows("SELECT * FROM k_adjust WHERE customer_id=? AND remaining>0", (ref["customer_id"],))
    assert len(adj) == 1 and adj[0]["amount"] == -120 and "Gitte" in adj[0]["text"]
    assert nykunde.rewards() == 0, "kun én gang"
    main.kv_set(nykunde.SETTINGS_KEY, {"referral_on": False})
    r = client.post("/api/forloeb/ny", json={"name": "Hans Forsent", "method": "MobilePay", "price": 120, "referred_by": ref["customer_id"],
                                             **client.post("/api/forloeb/forslag", json={"name": "Hans Forsent"}).json()})
    assert r.status_code == 400 and "henvisning" in r.text


def test_trial_message_continue_and_undo(client):
    fl, _ = _new(client, "Ida Prøve", trial_days=7)
    cid = fl["customer_id"]
    assert fl["status"] == "prøve" and not _charges(cid), "prøvekunder opkræves ikke"
    main.kunder.run("UPDATE k_customers SET trial_end=? WHERE id=?", (main.now().date().isoformat(), cid))
    n = len(efterligning.TG["sent"])
    nykunde.tick()
    msg = efterligning.TG["sent"][-1]["text"]
    assert len(efterligning.TG["sent"]) == n + 1 and "Ida Prøve" in msg and "fortsætter" in msg
    nykunde.tick()
    assert len(efterligning.TG["sent"]) == n + 1, "kun én besked pr. udløb"
    assert any(t["id"] == cid for t in client.get("/api/overview").json()["nykunde"]["trial"]), "står under Kræver din handling"
    b = _buttons()
    assert set(b) == {"Fortsæt som kunde", "Stop", "+3 dage"}
    assert "fortsætter som kunde" in _press(b["Fortsæt som kunde"])
    assert main.kunder.one("SELECT status FROM k_customers WHERE id=?", (cid,))["status"] == "aktiv" and len(_charges(cid)) == 1
    undo = main.kunder.one("SELECT id FROM tg_actions WHERE kind='trial_go' ORDER BY id DESC LIMIT 1")["id"]
    assert "Fortrudt" in _press(f"u:{undo}")
    assert main.kunder.one("SELECT status FROM k_customers WHERE id=?", (cid,))["status"] == "prøve" and not _charges(cid)


def test_stop_now_removes_share_and_queues_farewell(client):
    fl, f = _new(client, "Jens Stopper")
    cid = fl["customer_id"]
    efterligning.ptv_account(777010, f["username"], f["email"], f["password"])
    client.post(f"/api/forloeb/{cid}/konto", json={})
    client.post("/api/kunder/iptv", json={"customer_id": cid, "label": "Stue", "expires": "2027-01-01", "renew": True})
    p = client.get(f"/api/forloeb/{cid}/stop").json()
    assert p["plex"][0]["shares"] == 1 and p["skip"], "kontrolsiden viser, hvad der sker"
    assert client.post(f"/api/forloeb/{cid}/stop", json={"reason": "selv"}).status_code == 400, "skal bekræftes"
    r = client.post(f"/api/forloeb/{cid}/stop", json={"confirm": True, "reason": "selv", "note": "flytter", "farvel": True})
    assert r.status_code == 200, r.text
    assert not efterligning.PLEXTV["shares"]
    c = main.kunder.one("SELECT * FROM k_customers WHERE id=?", (cid,))
    assert c["status"] == "stoppet" and c["stop_reason"] == "selv"
    assert all(x["skipped"] for x in _charges(cid))
    assert main.kunder.one("SELECT renew FROM k_iptv WHERE customer_id=?", (cid,))["renew"] == 0
    assert main.kunder.one("SELECT q.kind FROM b_queue q JOIN b_items i ON i.queue_id=q.id WHERE i.customer_id=? ORDER BY q.id DESC", (cid,))["kind"] == "farvel"
    # Genåbn: del igen, aktiv, ny opkrævning i dag
    r = client.post(f"/api/forloeb/{cid}/genaabn", json={"date": main.now().date().isoformat(), "iptv": True}).json()
    assert "delt igen" in r["message"]
    assert len(efterligning.PLEXTV["shares"]) == 1 and efterligning.PLEXTV["shares"][0]["user_id"] == 777010
    assert main.kunder.one("SELECT status FROM k_customers WHERE id=?", (cid,))["status"] == "aktiv"
    assert main.kunder.one("SELECT renew FROM k_iptv WHERE customer_id=?", (cid,))["renew"] == 1


def test_stop_refuses_when_several_shares_match(client):
    fl, f = _new(client, "Karen Dobbelt")
    cid = fl["customer_id"]
    main.kunder.run("UPDATE k_services SET plex_user_id=777020 WHERE customer_id=?", (cid,))
    efterligning.ptv_share(777020, f["username"])
    efterligning.ptv_share(777020, f["username"])
    r = client.post(f"/api/forloeb/{cid}/stop", json={"confirm": True, "reason": "betaling"})
    assert r.status_code == 400 and "Intet er ændret" in r.text
    assert len(efterligning.PLEXTV["shares"]) == 2
    assert main.kunder.one("SELECT status FROM k_customers WHERE id=?", (cid,))["status"] == "aktiv"


def test_scheduled_stop_runs_on_the_day(client):
    fl, f = _new(client, "Lars Senere")
    cid = fl["customer_id"]
    main.kunder.run("UPDATE k_services SET plex_user_id=777030 WHERE customer_id=?", (cid,))
    efterligning.ptv_share(777030, f["username"])
    later = (main.now().date() + datetime.timedelta(days=10)).isoformat()
    r = client.post(f"/api/forloeb/{cid}/stop", json={"confirm": True, "reason": "selv", "date": later, "farvel": False}).json()
    assert "planlagt" in r["message"] and len(efterligning.PLEXTV["shares"]) == 1
    nykunde.tick()
    assert main.kunder.one("SELECT status FROM k_customers WHERE id=?", (cid,))["status"] == "aktiv", "ikke før dagen"
    main.kunder.run("UPDATE k_customers SET stop_date=? WHERE id=?", (main.now().date().isoformat(), cid))
    nykunde.tick()
    assert main.kunder.one("SELECT status FROM k_customers WHERE id=?", (cid,))["status"] == "stoppet"
    assert not efterligning.PLEXTV["shares"]
    assert "stoppet som planlagt" in efterligning.TG["sent"][-1]["text"]


def test_trial_status_on_card_and_seerr_reason(client):
    fl, _ = _new(client, "Mette Kort", trial_days=5)
    c = client.get(f"/api/kunder/customers/{fl['customer_id']}").json()
    assert c["status"] == "prøve" and c["trial_end"]
    r = client.put(f"/api/kunder/customers/{c['id']}", json={**{k: c[k] for k in ("name", "kind", "method", "freq")}, "status": "prøve"})
    assert r.status_code == 200, "Prøve er en gyldig status på kundekortet"
