"""3.60.0: hvad en profil må (ønske / ønske med godkendelse / købe / loft), admin-koden og godkendelser. Alt er opdigtet."""
import time

import pytest

import efterligning
from app import find, kunder, main, point
from app.buddy import guide, profil, ret
from test_28 import H, PID, post, setup  # noqa: F401  (fixturen bruges af alle test her)


_SOV = time.sleep      # den rigtige sleep, før test_28's fixture slår den fra


@pytest.fixture(autouse=True)
def buddy(setup, monkeypatch):  # noqa: F811
    # test_28 gør time.sleep til ingenting, så baggrundsløkkerne fra tidligere test løber i ring og stjæler al tiden.
    # Her sover de kort i stedet, så testene med mange kald bliver færdige.
    monkeypatch.setattr(find.time, "sleep", lambda s: _SOV(min(float(s or 0), 0.2)))
    for t in ("p_ledger", "b_profile", "b_pin", "b_godk"):
        kunder.run(f"DELETE FROM {t}")
    kunder.run("DELETE FROM k_adjust WHERE customer_id=?", (setup,))
    main.kv_set("point_settings", {"on": True})
    profil._rate.clear()
    guide.gem({"konti": {str(PID): {"on": True, "test": True, "navn": "Ida"}}})
    yield setup
    main.kv_set("point_settings", {})
    main.kv_set("buddy_guide", "{}")


def _p(client, **b):
    return client.post("/api/konto/find/profil", json={"uid": PID, **b}, headers=H).json()


def _g(client, **b):
    return client.post("/api/konto/find/godk", json={"uid": PID, **b}, headers=H).json()


def _familie(client, **barn):
    """Admin Ida med koden 4729 og en profil mere. Returnerer (admin-id, den andens id, beviset)."""
    a = _p(client, hvad="opret", navn="Ida")["id"]
    adm = _p(client, hvad="kode", ny="4729")["adm"]
    b = _p(client, hvad="opret", navn="Emma", adm=adm, **{"oensk": 0, "koeb": False, **barn})
    assert "fejl" not in b, b
    return a, b["id"], adm


def test_uden_profiler_gaelder_ingen_regler(client, buddy):
    point.give(buddy, PID, 100, "Test")
    post(client, "check", {"type": "movie", "id": 701})
    assert post(client, "wish", {"type": "movie", "id": 701}).status_code == 200
    assert ret.maa(PID, None)["master"] is True and ret.maa(999999, 5) == ret.FULD        # en konto uden Buddy


def test_foerste_profil_er_admin_og_begraensninger_kraever_kode(client, buddy):
    d = _p(client, hvad="opret", navn="Ida")
    assert d["profiler"][0]["master"] is True and d["profiler"][0]["oensk"] == 1 and d["profiler"][0]["koeb"] is True and d["kode"] is False
    # en profil med begrænsninger kræver en admin-kode – ellers kunne enhver bare vælge admin-profilen
    d = _p(client, hvad="opret", navn="Emma", oensk=0, koeb=False)
    assert d["kraever_kode"] is True and len(d["profiler"]) == 1
    d = _p(client, hvad="opret", navn="Emma", oensk=1, koeb=True)                       # må det hele: ingen kode nødvendig
    assert "fejl" not in d and d["profiler"][1]["oensk"] == 1 and d["profiler"][1]["koeb"] is True


def test_admin_koden(client, buddy):
    _p(client, hvad="opret", navn="Ida")
    assert _p(client, hvad="kode", ny="12")["fejl"] == "Koden skal være fire tal."
    d = _p(client, hvad="kode", ny="4729")
    adm = d["adm"]
    assert d["kode"] is True and d["er_admin"] is True and ret.bevis_ok(PID, adm) and not ret.bevis_ok(PID + 1, adm)
    r = kunder.rows("SELECT hash, salt FROM b_pin WHERE uid=?", (PID,))[0]
    assert "4729" not in r["hash"] and len(r["hash"]) == 64                              # kun hash gemmes
    assert _p(client)["er_admin"] is False and _p(client, adm=adm)["er_admin"] is True
    assert _p(client, hvad="laas", kode="0000")["fejl"] == "Koden passer ikke. Prøv igen."
    assert ret.bevis_ok(PID, _p(client, hvad="laas", kode="4729")["adm"])
    # uden beviset kan profiler hverken oprettes, omdøbes, slettes eller rettes – og koden kan ikke skiftes
    for b in ({"hvad": "opret", "navn": "Tyv", "oensk": 1, "koeb": True}, {"hvad": "kode", "ny": "1111"}):
        assert _p(client, **b)["laast"] is True
    assert len(_p(client)["profiler"]) == 1
    ny = _p(client, hvad="kode", ny="1111", adm=adm)["adm"]
    assert ret.bevis_ok(PID, ny) and not ret.bevis_ok(PID, adm)                          # det gamle bevis gælder ikke efter et kodeskift
    for _ in range(ret.FORSOEG):
        d = _p(client, hvad="laas", kode="9999")
    assert "kvarter" in d["fejl"] and "kvarter" in _p(client, hvad="laas", kode="1111")["fejl"]      # låst – også for den rigtige kode


def test_profil_der_ikke_maa_oenske_og_admin_uden_kode(client, buddy):
    a, e, adm = _familie(client)
    point.give(buddy, PID, 200, "Test")
    post(client, "check", {"type": "movie", "id": 701})
    r = post(client, "wish", {"type": "movie", "id": 701, "pid": e})
    assert r.status_code == 409 and "må ikke ønske" in r.json()["detail"]
    for pid in (a, 0, None):                                                             # admin, Hele familien og uden profil: koden skal være tastet
        r = post(client, "wish", {"type": "movie", "id": 701, "pid": pid})
        assert r.status_code == 409 and "admin-koden" in r.json()["detail"], pid
    assert not efterligning.SEERR["posted"] and point.balance(buddy) == 200
    r = post(client, "pointkoeb", {"n": 0, "pid": e})
    assert r.status_code == 409 and "må ikke købe" in r.json()["detail"]
    w = post(client, "wish", {"type": "movie", "id": 701, "pid": a, "adm": adm})
    assert w.status_code == 200 and point.balance(buddy) == 136


def test_maa_oenske_men_ikke_koebe_og_loft(client, buddy):
    a, e, adm = _familie(client, oensk=1, koeb=False, loft=100)
    post(client, "check", {"type": "movie", "id": 701})
    r = post(client, "wish", {"type": "movie", "id": 701, "pid": e, "pay": "single"})
    assert r.status_code == 409 and "må ikke købe" in r.json()["detail"]
    r = post(client, "wish", {"type": "movie", "id": 701, "pid": e, "pk": [0]})
    assert r.status_code == 409 and "må ikke købe" in r.json()["detail"] and point.balance(buddy) == 0
    point.give(buddy, PID, 300, "Test")
    w = post(client, "wish", {"type": "movie", "id": 701, "pid": e})
    assert w.status_code == 200 and w.json()["points"] == 64
    assert ret.brugt(e) == 64 and ret.maa(PID, e)["brugt"] == 64                        # pointene er bogført på profilen
    _p(client, hvad="ret", pid=e, oensk=1, koeb=False, loft=50, adm=adm)
    assert ret.maa(PID, e)["loft"] == 50
    assert _p(client, hvad="ret", pid=e, oensk=1, koeb=True, loft=None)["laast"] is True       # uden beviset kan rettighederne ikke ændres


def test_oenske_med_godkendelse(client, buddy):
    a, e, adm = _familie(client, oensk=2, koeb=False)
    point.give(buddy, PID, 100, "Test")
    post(client, "check", {"type": "movie", "id": 701})
    w = post(client, "wish", {"type": "movie", "id": 701, "pid": e})
    assert w.status_code == 200 and w.json()["venter"] is True and w.json()["points"] == 64
    assert not efterligning.SEERR["posted"] and point.balance(buddy) == 100             # intet er sendt, og ingen point er trukket
    assert "venter allerede" in post(client, "wish", {"type": "movie", "id": 701, "pid": e}).json()["detail"]
    assert _p(client)["venter"] == 1
    egne = _g(client, pid=e)
    assert egne["admin"] is False and len(egne["venter"]) == 1 and egne["venter"][0]["navn"] == "Emma" and egne["seneste"] == []
    gid = egne["venter"][0]["id"]
    assert _g(client, pid=e, hvad="ja", id=gid)["laast"] is True                         # profilen kan ikke godkende sig selv
    assert _g(client, pid=a, hvad="ja", id=gid)["laast"] is True                         # admin-profilen uden koden heller ikke
    d = _g(client, pid=a, adm=adm, hvad="ja", id=gid)
    assert d["admin"] is True and "Gamle Gård" in d["oensket"] and d["venter"] == [] and "fejl" not in d
    assert efterligning.SEERR["posted"] and point.balance(buddy) == 36 and ret.brugt(e) == 64
    assert d["seneste"][0]["navn"] == "Emma" and d["seneste"][0]["points"] == 64         # admin kan se, hvad profilen har brugt
    assert _g(client, pid=a, adm=adm, hvad="ja", id=gid)["fejl"] == "Ønsket venter ikke længere."


def test_afvis_og_fortryd(client, buddy):
    a, e, adm = _familie(client, oensk=2)
    point.give(buddy, PID, 100, "Test")
    post(client, "check", {"type": "movie", "id": 701})
    post(client, "wish", {"type": "movie", "id": 701, "pid": e})
    gid = _g(client, pid=e)["venter"][0]["id"]
    assert _g(client, pid=a, adm=adm, hvad="nej", id=gid)["venter"] == [] and point.balance(buddy) == 100
    post(client, "wish", {"type": "movie", "id": 701, "pid": e})
    gid = _g(client, pid=e)["venter"][0]["id"]
    assert _g(client, pid=e, hvad="fortryd", id=gid)["venter"] == []
    assert not efterligning.SEERR["posted"]


def test_gamle_profiler_beholder_alt(client, buddy):
    kunder.run("INSERT INTO b_profile (plex_user_id, navn, type, master, maa_bruge, maa_koebe, status) VALUES (?,?,?,?,?,?,?)", (PID, "Ida", "voksen", 1, 0, 0, "aktiv"))
    kunder.run("INSERT INTO b_profile (plex_user_id, navn, type, master, maa_bruge, maa_koebe, status) VALUES (?,?,?,?,?,?,?)", (PID, "Emma", "voksen", 0, 0, 0, "aktiv"))
    kunder.run("ALTER TABLE b_profile DROP COLUMN ret_v")
    ret.init()                                                                           # opgraderingen: profiler fra før 3.60.0 må det samme som før
    assert [(p["oensk"], p["koeb"]) for p in profil.liste(PID)] == [(1, True), (1, True)]


def test_fangarr_kan_nulstille_en_glemt_kode(client, buddy):
    a, e, adm = _familie(client, oensk=2)
    d = client.get("/api/buddy/guide").json()
    assert PID in d["koder"] and [p for p in d["profiler"][str(PID)] if p["navn"] == "Emma"][0]["oensk"] == 2
    d = client.post("/api/buddy/guide/kode", json={"uid": PID}).json()
    assert PID not in d["koder"] and not ret.har_kode(PID) and not ret.bevis_ok(PID, adm)
    assert ret.maa(PID, e)["oensk"] == 2                                                 # det, profilen må, bliver stående
    assert client.post("/api/buddy/guide/kode", json={"uid": PID}).status_code == 400


def test_guiden_har_skaermene():
    import pathlib
    import sys
    nyt = pathlib.Path(__file__).resolve().parent.parent / "nyt-login"
    if str(nyt) not in sys.path:
        sys.path.append(str(nyt))
    import buddy_js
    import find_js
    b, f = buddy_js.BUDDY_JS, find_js.FIND_JS
    for x in ("Må ønske film og serier", "Ja, når admin har godkendt", "Må købe point", "Loft for point pr. måned", "Vælg en admin-kode", "Admin-kode",
              "VENTER PÅ DIN GODKENDELSE", "SENESTE FRA PROFILERNE", "ADMIN · KRÆVER KODE", '"/api/find/godk"', "window.S365Profil.maa=", "window.S365Profil.adm="):
        assert x in b, x
    assert "type='password' inputmode='numeric'" in b and "localStorage.setItem(AKEY,v)" in b
    assert "4729" not in b and "console.log" not in b
    for x in ('if(p==="wish"||p==="pointkoeb")', "b.adm=pf.adm()", "Sendt til godkendelse", "Bed admin om ", "Din profil må ikke ønske.", "Din profil må ikke købe point."):
        assert x in f, x
    app = (nyt / "app.py").read_text(encoding="utf-8")
    assert '"godk": 200' in app and '("adm", "kode", "ny", "oensk", "koeb", "loft", "farve")' in app
    g = (nyt / "guide.html").read_text(encoding="utf-8")
    assert "ønsker venter på godkendelse" in g and "S365Profil.godk()" in g


def test_kode_paa_en_almindelig_profil(client, buddy):
    """3.60.1: admin kan sætte en kode på hver profil. Uden den kan profilen hverken vælges, ønske eller købe."""
    a = _p(client, hvad="opret", navn="Ida")["id"]
    e = _p(client, hvad="opret", navn="Emma")["id"]                                      # må det hele, ingen admin-kode endnu
    assert _p(client, hvad="pkode", pid=e, ny="2468")["kraever_kode"] is True            # en profilkode kræver en admin-kode
    adm = _p(client, hvad="kode", ny="4729")["adm"]
    assert _p(client, hvad="pkode", pid=e, ny="2468")["laast"] is True                   # kun admin kan sætte den
    assert _p(client, hvad="pkode", pid=a, ny="2468", adm=adm)["fejl"] == "Admin-profilen bruger admin-koden."
    d = _p(client, hvad="pkode", pid=e, ny="2468", adm=adm)
    assert "fejl" not in d and [p["kode"] for p in d["profiler"]] == [False, True]
    r = kunder.rows("SELECT pin_hash FROM b_profile WHERE id=?", (e,))[0]
    assert "2468" not in r["pin_hash"] and len(r["pin_hash"]) == 64
    point.give(buddy, PID, 200, "Test")
    post(client, "check", {"type": "movie", "id": 701})
    r = post(client, "wish", {"type": "movie", "id": 701, "pid": e})
    assert r.status_code == 409 and "profilens kode" in r.json()["detail"]
    assert post(client, "wish", {"type": "movie", "id": 701, "pid": e, "adm": adm}).status_code == 409     # admins bevis gælder ikke for Emmas profil
    assert _p(client, hvad="plaas", pid=e, kode="0000")["fejl"] == "Koden passer ikke. Prøv igen."
    pb = _p(client, hvad="plaas", pid=e, kode="2468")["pbevis"]
    assert ret.pbevis_ok(PID, e, pb) and not ret.pbevis_ok(PID, a, pb) and not ret.bevis_ok(PID, pb)
    assert post(client, "wish", {"type": "movie", "id": 701, "pid": e, "adm": pb}).status_code == 200
    _p(client, hvad="pkode", pid=e, ny="1357", adm=adm)                                  # skiftes koden, gælder det gamle bevis ikke
    assert not ret.pbevis_ok(PID, e, pb)
    d = _p(client, hvad="pkode", pid=e, ny="", adm=adm)                                  # admin fjerner koden
    assert [p["kode"] for p in d["profiler"]] == [False, False] and ret.maa(PID, e)["laast"] is False
    _p(client, hvad="pkode", pid=e, ny="1357", adm=adm)
    for _ in range(ret.FORSOEG):
        d = _p(client, hvad="plaas", pid=e, kode="9999")
    assert "kvarter" in d["fejl"] and "kvarter" in _p(client, hvad="plaas", pid=e, kode="1357")["fejl"]


def test_guiden_glemmer_admin_beviset_ved_profilskift():
    import pathlib
    import sys
    nyt = pathlib.Path(__file__).resolve().parent.parent / "nyt-login"
    if str(nyt) not in sys.path:
        sys.path.append(str(nyt))
    import buddy_js
    b = buddy_js.BUDDY_JS
    assert "function saet(p){if(!p.master)glemAdm();" in b                              # Jesper 12. dec.: koden skal kræves, hver gang der skiftes til admin
    assert "if(!(lp&&lp.master))glemAdm();" in b and "if(!p.master)glemAdm();CUR.navn=p.navn" in b
    for x in ("Kode til profilen", "data-a='pkodefjern'", 'hvad:"plaas"', 'hvad:"pkode"', "KRÆVER KODE", "hver gang der skiftes til admin-profilen"):
        assert x in b, x
    assert "huskes på denne enhed i 30 dage" not in b
