"""3.33.0–3.36.0, trin C1e og siden Nyt: profilens egne hylder på guidens forside. Alle titler og profiler er opdigtede."""
import pytest

from app import hylder, kob, main
from app.buddy import forside, guide, mere, motor, selvset, smag
from test_53_buddy_smag import ACTION, H, JESPER, KOMEDIE, KRIMI, TOKEN, _kat, c  # noqa: F401

ANDEN = 9002
GAMLE = {"shelves": [{"id": "1", "shelf": 1, "title": "Nyt på Stream365", "items": [1]}, {"id": "2", "shelf": 2, "title": "Nyt på Netflix", "items": [1]},
                     {"id": "3:X", "shelf": 3, "title": "Fordi du så X", "items": [1]}, {"id": "4:Y", "shelf": 4, "title": "Kan ønskes – fordi du så Y", "items": [1]},
                     {"id": "4:K", "shelf": 4, "title": "Kan ønskes – fordi du så Krimi 1 (2015)", "name": "Kan ønskes – fordi du så …", "items": [1]},
                     {"id": "4:S", "shelf": 4, "title": "Kan ønskes – fordi du så Smash (2012)", "name": "Kan ønskes – fordi du så …", "items": [1]},
                     {"id": "5", "shelf": 5, "title": "Gør serien færdig", "items": [1]}, {"id": "6", "shelf": 6, "title": "Jul", "items": [1]},
                     {"id": "7", "shelf": 7, "title": "Klassikere", "items": [1]}, {"id": "8", "shelf": 8, "title": "Mere med en skuespiller", "items": [1]}]}
KILDER = {1: "plex_nyt", 2: "mdblist", 3: "forslag_plex", 4: "forslag", 5: "serie", 6: "manuel", 7: "klassik", 8: "actor"}
DAG = "2026-12-06"


@pytest.fixture()
def f(c, monkeypatch):  # noqa: F811
    main.kunder.run("DELETE FROM b_plakat")
    monkeypatch.setitem(mere.D, "tmdb", lambda path, **p: {"posterPath": "/p%s.jpg" % path.rsplit("/", 1)[1]})
    monkeypatch.setitem(mere.D, "set_af", lambda uid: set())
    forside._C.clear()
    forside._NYT.update(at=0.0, par=[])
    smag.gem("blandet")
    from app.buddy import profil
    profil._rate.clear()
    pid = c.post("/api/konto/find/profil", json={"uid": JESPER, "hvad": "opret", "navn": "Jesper"}, headers=H).json()["id"]
    return c, pid


def _svar(pid, **svar):
    for tmdb, v in svar.items():
        main.kunder.run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, at) VALUES (?,?,?,?,?,?)", (pid, JESPER, "movie", int(tmdb[1:]), v, "2026-12-06T06:00:00"))


def _h(pid, uid=JESPER, **kw):
    return forside.for_guiden(uid, pid, GAMLE, KILDER, dag=DAG, **kw)


def test_uden_buddy_uden_profil_og_fremmed_profil_er_forsiden_uaendret(f):
    cl, pid = f
    assert _h(None) is GAMLE and _h(pid, uid=ANDEN) is GAMLE and _h(99999) is GAMLE and _h("sludder") is GAMLE
    guide.gem({"slukket": True})
    assert _h(pid) is GAMLE                                                          # nødbremsen går forud


def test_profilens_hylder_staar_oeverst_og_de_gamle_skjules(f):
    cl, pid = f
    _svar(pid, m1="elsker", m101="elsker", m201="kan_lide", m2="ikke_set")
    r = _h(pid)
    titler = [x["title"] for x in r["shelves"]]
    assert r["buddy"] is True and titler[0] == "Rammer din smag"
    # tjenesten, gammel Fordi, Klassikere og skuespiller er væk. 3.34.0: "Nyt på Stream365" bliver, når profilen ikke har sin egen Nyt-hylde,
    # og "Kan ønskes – fordi du så …" kun for titler, profilen selv har bekræftet (Krimi 1 – ikke Smash)
    # 3.35.0: "Gør serien færdig" (og filmserien) vises ikke for konti med Buddy – heller ikke for "Hele familien"
    # 3.36.0: "Nyt på Stream365" og tjenesten står ikke længere på forsiden – de er flyttet til siden "Nyt"
    assert titler[-3:] == ["Kan ønskes – fordi du så Y", "Kan ønskes – fordi du så Krimi 1 (2015)", "Jul"]
    assert not {"Nyt på Stream365", "Nyt på Netflix", "Fordi du så X", "Klassikere", "Mere med en skuespiller", "Kan ønskes – fordi du så Smash (2012)", "Gør serien færdig"} & set(titler)
    assert [x["title"] for x in r["nyt"]["shelves"]] == ["Nyt på Stream365", "Nyt på Netflix"] and r["nyt"]["uge"] == 0
    assert [x["title"] for x in _h(0)["nyt"]["shelves"]] == ["Nyt på Stream365", "Nyt på Netflix"]        # også for "Hele familien"
    assert "Gør serien færdig" not in [x["title"] for x in _h(0)["shelves"]]
    assert "Kan ønskes – fordi du så Smash (2012)" in [x["title"] for x in _h(0)["shelves"]]            # "Hele familien" ser dem alle
    sm = r["shelves"][0]
    assert (sm["id"], sm["shelf"], sm["view"], sm["head"]) == ("b:smag", "b-smag", "row", "text") and len(sm["items"]) == 10
    x = sm["items"][0]
    assert sm["liste"] > 0 and set(x) == {"type", "id", "title", "year", "poster", "badge", "sub"} and x["badge"] == "SE NU" and x["poster"].endswith("/p%d.jpg" % x["id"])
    assert x["sub"] in ("Minder om Krimi 1", "Minder om Komedie 1") and not any(ch.isdigit() for ch in x["sub"].replace("Krimi 1", "").replace("Komedie 1", ""))
    assert not {1, 101, 201} & {i["id"] for i in sm["items"]}                                         # det, profilen har bedømt, foreslås ikke
    fordi = [x for x in r["shelves"] if x["shelf"] == "b-fordi"]
    assert 1 <= len(fordi) <= 3 and all(x["title"].startswith("Fordi du kunne lide ") and x["name"] == "Fordi du kunne lide …" and len(x["items"]) >= 4 for x in fordi)
    alle = [(i["type"], i["id"]) for x in r["shelves"] if x.get("buddy") for i in x["items"]]
    assert len(alle) == len(set(alle))                                                                # en titel står kun i én af Buddys hylder
    assert not [x for x in r["shelves"] if x["shelf"] in ("b-nu-movie", "b-nu-tv")]                   # ingen neutrale hylder, når smagen er der


def test_fravalg_og_ikke_for_mig_kommer_aldrig_med(f):
    cl, pid = f
    _kat(400, titel="Krimigys", stemmer=9000, gys=1, **KRIMI)
    motor._C["stempel"] = None
    _svar(pid, m1="elsker", m2="elsker", m3="elsker", m5="ikke_for_mig")
    med = {i["title"] for x in _h(pid)["shelves"] if x.get("buddy") for i in x["items"]}
    assert "Krimigys" in med and "Krimi 5" not in med
    selvset.gem_spoergsmaal(JESPER, pid, ["gys"], "begge")
    med = {i["title"] for x in _h(pid)["shelves"] if x.get("buddy") for i in x["items"]}
    assert "Krimigys" not in med and "Krimi 4" in med                                                 # svarene er ændret, så det huskede kasseres


def test_for_faa_svar_giver_fordi_raekke_og_neutrale_hylder(f):
    cl, pid = f
    _kat(700, kind="tv", titel="Hyggeserien", stemmer=8000, **KOMEDIE)
    for i in range(701, 706):
        _kat(i, kind="tv", titel=f"Serie {i}", stemmer=7000 - i, **KOMEDIE)
    _kat(710, titel="Blodbadet", stemmer=99999, vold=1, **ACTION)
    motor._C["stempel"] = None
    _svar(pid, m1="mig")                                                                             # kun bekræftet set – ingen bedømmelse
    r = _h(pid)
    titler = [x["title"] for x in r["shelves"] if x.get("buddy")]
    assert titler == ["Mere som Krimi 1", "Film, du kan se nu", "Serier, du kan se nu"]
    film = next(x for x in r["shelves"] if x["shelf"] == "b-nu-movie")
    assert len(film["items"]) == 20 and "Blodbadet" not in [i["title"] for i in film["items"]] and "Krimi 1" not in [i["title"] for i in film["items"]]
    assert "sub" not in film["items"][0]
    assert [i["id"] for i in _h(pid)["shelves"][1]["items"]] == [i["id"] for i in film["items"]]      # samme dag: samme udvalg
    assert [i["id"] for i in forside.for_guiden(JESPER, pid, GAMLE, KILDER, dag="2026-12-07")["shelves"][1]["items"]] != [i["id"] for i in film["items"]]


def test_hele_familien_faar_neutrale_hylder_uden_det_kontoen_har_set(f):
    cl, pid = f
    _svar(pid, m1="elsker", m2="elsker", m3="elsker")
    r = _h(0, sete=lambda uid: {("movie", 4), ("movie", 105)})
    b = [x for x in r["shelves"] if x.get("buddy")]
    assert [x["title"] for x in b] == ["Film, du kan se nu"]                                          # der er ingen serier i det opdigtede bibliotek
    ids = {i["id"] for i in b[0]["items"]}
    assert not {4, 105} & ids and len(ids) == 20 and "Kan ønskes – fordi du så Y" in [x["title"] for x in r["shelves"]]


def test_ingen_valgt_maade_eller_fejl_giver_aldrig_en_tom_forside(f, monkeypatch):
    cl, pid = f
    _svar(pid, m1="elsker", m2="elsker", m3="elsker")
    main.kv_set("buddy_smag", "{}")
    assert "Rammer din smag" not in [x["title"] for x in _h(pid)["shelves"]] and "Film, du kan se nu" in [x["title"] for x in _h(pid)["shelves"]]
    monkeypatch.setattr(forside, "_personlige", lambda *a: (_ for _ in ()).throw(RuntimeError("av")))
    assert _h(pid) is GAMLE


def test_den_staerkeste_elsker_vaelger_foerst(f):
    cl, pid = f
    _kat(800, titel="Halv komedie", komedie=1, feelgood=1, let=0.6)
    main.kunder.run("DELETE FROM b_title WHERE tmdb BETWEEN 102 AND 110")
    motor._C["stempel"] = None
    r = smag.regn({("movie", 101): "elsker", ("movie", 1): "elsker", ("movie", 201): "kan_lide"})
    tal = r["ankre"]["tal"]
    assert [t["titel"] for t in tal] == ["Krimi 1", "Komedie 1", "Action 1"] and tal[0]["bedste"] > tal[1]["bedste"]     # Krimi 1 har det bedste match og vælger først
    assert r["metoder"]["blandet"][0]["via"] == "Krimi 1"


def test_gennem_guidens_vej_og_i_scripts(f, monkeypatch):
    cl, pid = f
    _svar(pid, m1="elsker", m101="elsker", m201="kan_lide")
    monkeypatch.setattr(kob, "_who", lambda uid: ({"kind": "kunde"}, {"x": 1}))
    monkeypatch.setattr(hylder, "for_guide", lambda uid, cu, hide=True: GAMLE)
    monkeypatch.setattr(hylder, "shelves", lambda: [{"id": k, "source": v} for k, v in KILDER.items()])
    uden = cl.post("/api/konto/find/hylder", json={"uid": JESPER}, headers=H).json()
    assert [x["title"] for x in uden["shelves"]] == [x["title"] for x in GAMLE["shelves"]] and "buddy" not in uden      # uden profil: som før
    assert uden["buddy_konto"] is True and "buddy_konto" not in cl.post("/api/konto/find/hylder", json={"uid": ANDEN}, headers=H).json()
    monkeypatch.setattr(hylder, "plex_new", lambda dage, size=80: (dage, size) == (90, 400) and [("movie", i, "x", "2015") for i in (8, 9, 10, 108, 109, 110)])
    med = cl.post("/api/konto/find/hylder", json={"uid": JESPER, "pid": pid}, headers=H).json()
    assert [x["title"] for x in med["shelves"]][:2] == ["Rammer din smag", "Nyt, som passer til dig"] and "Nyt på Netflix" not in [x["title"] for x in med["shelves"]]
    anden = cl.post("/api/konto/find/hylder", json={"uid": ANDEN, "pid": pid}, headers=H).json()
    assert [x["title"] for x in anden["shelves"]] == [x["title"] for x in GAMLE["shelves"]]                              # en anden konto kan ikke bruge profilen
    fj = open("nyt-login/find_js.py", encoding="utf-8").read()
    bj = open("nyt-login/buddy_js.py", encoding="utf-8").read()
    for x in ("data-bl='\"+(+l)+\"'", "data-bs='\"+(+r.liste)+\"'", "function hySynlig()", 'if(b.getAttribute("data-bl"))buddyTryk(b)'):
        assert x in fj, x
    for x in ("Dine første forslag", "function saetForslag", "/api/find/buddyh", 'a==="fs"', "forslagHtml()+", 'hvad:"forslag"', "Finder dine første forslag", "S.venter=true"):
        assert x in bj, x
    for x in ("if(window.S365BuddyKonto){t.setAttribute", "if(j.buddy_konto&&!window.S365BuddyKonto)"):
        assert x in fj, x
    for x in ('api("hylder",{hide:hyHide(),pid:bPid()})', 'addEventListener("s365profil",hyIgen)', 'addEventListener("s365buddy",hyIgen)', 'x.id.indexOf("b-")===0'):
        assert x in fj, x
    assert bj.count('CustomEvent("s365buddy")') == 2


def test_nyt_som_passer_til_dig_og_maalingen_pr_hylde(f):
    """3.34.0: det nye i Plex, sorteret efter profilens smag – og hver hylde får sit eget listenummer med profilen på."""
    cl, pid = f
    _svar(pid, m1="elsker", m101="elsker", m201="kan_lide")
    forside._NYT.update(at=0.0, par=[])
    kald = []
    nyt = lambda: kald.append(1) or [("movie", 205, "", ""), ("movie", 9, "", ""), ("movie", 1, "", ""), ("movie", 109, "", ""), ("movie", 8, "", ""), ("movie", 300, "", ""), ("movie", 99999, "", "")]  # noqa: E731
    r = _h(pid, nyt=nyt)
    titler = [x["title"] for x in r["shelves"]]
    assert titler[:2] == ["Rammer din smag", "Nyt, som passer til dig"] and "Nyt på Stream365" not in titler
    ny = r["shelves"][1]
    smag_ids = {i["id"] for i in r["shelves"][0]["items"]}
    assert {i["id"] for i in ny["items"]} <= {205, 9, 109, 8, 300} and len(ny["items"]) >= 4 and 1 not in {i["id"] for i in ny["items"]}
    assert not smag_ids & {i["id"] for i in ny["items"]} and all(i["sub"].startswith("Minder om ") for i in ny["items"])
    _h(pid, nyt=nyt)
    assert len(kald) == 1                                                                                              # Plex spørges ikke ved hver visning
    L = {x["sted"]: x for x in main.kunder.rows("SELECT sted, pid, uid, anker_tmdb, motor FROM b_liste WHERE id IN (%s)" % ",".join(str(x["liste"]) for x in r["shelves"] if x.get("buddy")))}
    assert set(L) == {"smag", "nytdig", "hylde"} and all(x["pid"] == pid and x["uid"] == JESPER and x["motor"] == motor.MOTOR_VERSION for x in L.values()) and L["hylde"]["anker_tmdb"]
    x = ny["items"][0]
    assert cl.post("/api/konto/find/buddyh", json={"uid": JESPER, "liste": ny["liste"], "hvad": "synlig"}, headers=H).json() == {"ok": True}
    assert cl.post("/api/konto/find/buddyh", json={"uid": JESPER, "liste": ny["liste"], "hvad": "aaben", "type": x["type"], "id": x["id"]}, headers=H).json() == {"ok": True}
    assert cl.post("/api/konto/find/buddyh", json={"uid": ANDEN, "liste": ny["liste"], "hvad": "aaben", "type": x["type"], "id": x["id"]}, headers=H).json() == {"ok": False}
    forside._NYT.update(at=0.0, par=[])
    r = _h(pid, nyt=lambda: (_ for _ in ()).throw(RuntimeError("Plex nede")))
    assert r["shelves"][0]["title"] == "Rammer din smag" and "Nyt, som passer til dig" not in [x["title"] for x in r["shelves"]]   # svarer Plex ikke: ingen personlig Nyt-hylde
    assert "Nyt på Stream365" in [x["title"] for x in r["nyt"]["shelves"]]                                                          # … men siden Nyt har stadig den fælles
    assert "nu" in {x["sted"] for x in main.kunder.rows("SELECT sted FROM b_liste WHERE id IN (%s)" % ",".join(str(x["liste"]) for x in _h(0)["shelves"] if x.get("buddy")))}


def test_de_tre_foerste_forslag_paa_slutskaermen(f):
    cl, pid = f
    assert forside.foerste(JESPER, pid) is None and forside.foerste(JESPER, 0) is None                 # ingen svar endnu · "Hele familien" har ingen
    _svar(pid, m1="elsker", m101="elsker", m201="kan_lide")
    fs = forside.foerste(JESPER, pid)
    assert len(fs["items"]) == 3 and fs["liste"] > 0 and all(set(x) == {"type", "id", "title", "year", "poster", "badge", "sub"} for x in fs["items"])
    assert main.kunder.rows("SELECT sted, pid FROM b_liste WHERE id=?", (fs["liste"],))[0]["sted"] == "start"
    assert forside.foerste(ANDEN, pid) is None
    # 3.34.1: forslagene hentes for sig, så "Det har jeg lært" ikke skal vente på, at smagen regnes ud
    j = cl.post("/api/konto/find/selvset", json={"uid": JESPER, "pid": pid, "hvad": "forslag"}, headers=H).json()
    assert len(j["forslag"]["items"]) == 3 and j["on"] is True
    assert "forslag" not in cl.post("/api/konto/find/selvset", json={"uid": JESPER, "pid": pid, "hvad": "laert"}, headers=H).json()
    assert "forslag" not in cl.post("/api/konto/find/selvset", json={"uid": JESPER, "pid": pid}, headers=H).json()
    assert cl.post("/api/konto/find/selvset", json={"uid": ANDEN, "pid": pid, "hvad": "forslag"}, headers=H).json() == {"on": False}
    assert cl.post("/api/konto/find/selvset", json={"uid": JESPER, "pid": 0, "hvad": "forslag"}, headers=H).json() == {"on": True, "forslag": None}
    main.kunder.run("DELETE FROM b_title WHERE tmdb BETWEEN 2 AND 10 OR tmdb BETWEEN 102 AND 110 OR tmdb BETWEEN 202 AND 210")
    main.kunder.run("DELETE FROM b_set WHERE tmdb=201")
    _kat(900, titel="Halv", krimi=1)
    _svar(pid, m900="kan_lide")
    motor._C["stempel"] = None
    forside._C.clear()
    assert forside.foerste(JESPER, pid) is None                                                          # for få gode forslag: ingen vises


def test_fordi_du_saa_sammenlignes_uden_aarstal_og_tegn(f):
    cl, pid = f
    assert forside._norm("Smash (2012)") == "smash" and forside._norm("20/20: Britain’s Most…") == "20 20 britain s most"
    egne = {"krimi 1"}
    R = lambda t, n="Kan ønskes – fordi du så …": {"title": t, "name": n}  # noqa: E731
    assert forside._er_profilens(R("Kan ønskes – fordi du så Krimi 1"), egne) and forside._er_profilens(R("Kan ønskes – fordi du så KRIMI 1 (2015)"), egne)
    assert not forside._er_profilens(R("Kan ønskes – fordi du så Smash (2012)"), egne)
    assert forside._er_profilens(R("Kan ønskes", "Kan ønskes"), egne) and forside._er_profilens(R("Noget helt andet"), egne)     # uden titel i navnet: beholdes


def test_nyt_status_til_fangarr_forklarer_hvorfor_hylden_mangler(f, monkeypatch):
    """3.35.0: fanen Smag viser, hvor mange nye titler Plex gav, og hvor mange der passer til profilen."""
    cl, pid = f
    _svar(pid, m1="elsker", m101="elsker", m201="kan_lide")
    monkeypatch.setattr(hylder, "plex_new", lambda dage, size=80: [("movie", 2, "", ""), ("movie", 9, "", ""), ("movie", 1, "", ""), ("movie", 99999, "", "")])
    n = cl.get(f"/api/buddy/smag?pid={pid}").json()["nyt"]
    assert (n["dage"], n["krav"], n["plex"], n["i_katalog"], n["maerket"], n["kan"], n["passer"], n["i_smag"], n["vises"], n["har_smag"]) == (90, 4, 4, 3, 3, 2, 1, 1, False, True)
    assert [t["title"] for t in n["top"]] == ["Krimi 2", "Krimi 9"] or {t["title"] for t in n["top"]} == {"Krimi 2", "Krimi 9"}
    assert n["top"][0]["point"] == 100 and n["top"][0]["via"] == "Krimi 1" and any(t["i_smag"] for t in n["top"])
    assert "nyt" not in cl.get("/api/buddy/smag?test=komedie").json()
    js = open("app/static/js/buddy.js", encoding="utf-8").read()
    for x in ("function buSmagNyt(", "vises ikke", "buSmagNytTekst(s.nyt)", "De bedste nye"):
        assert x in js, x


def test_nyt_fordeles_paa_skift_mellem_profilens_titler(f):
    """3.35.1: én smag må ikke fylde hele "Nyt, som passer til dig" – rækkefølgen går på skift, men intet falder fra."""
    assert forside._paa_skift([(1, "A"), (2, "A"), (3, "A"), (4, "B"), (5, "A"), (6, "C"), (7, "B")]) == [1, 4, 6, 2, 7, 3, 5]
    assert forside._paa_skift([]) == [] and forside._paa_skift([(1, "A"), (2, "A")]) == [1, 2]
    cl, pid = f
    _svar(pid, m1="elsker", m101="elsker", m201="kan_lide")
    forside._NYT.update(at=0.0, par=[])
    r = _h(pid, nyt=lambda: [("movie", i, "", "") for i in (6, 7, 8, 9, 10, 106, 107, 206)])
    ny = next(x for x in r["shelves"] if x["title"] == "Nyt, som passer til dig")
    assert [i["title"][:5] for i in ny["items"]][:6] == ["Krimi", "Komed", "Actio", "Krimi", "Komed", "Krimi"] and len(ny["items"]) == 8


def test_siden_nyt_faar_tjenesternes_hylder_og_ugens_antal(f, monkeypatch):
    """3.36.0 (vej A): "Nyt på Stream365" og MDBList-hylderne flytter fra forsiden til siden "Nyt" – kun for konti med Buddy."""
    cl, pid = f
    gamle = {"shelves": [{"id": "1", "shelf": 1, "title": "Nyt på Stream365", "items": [{"type": "movie", "id": 11}, {"type": "movie", "id": 12}]},
                         {"id": "2", "shelf": 2, "title": "Nyt på Netflix", "items": [{"type": "tv", "id": 21}, {"type": "movie", "id": 12}, {"type": "movie", "id": 13}]},
                         {"id": "6", "shelf": 6, "title": "Jul", "items": [{"type": "movie", "id": 99}]}]}
    spurgt = []
    nye = lambda ids, dage=7: spurgt.append((set(ids), dage)) or {("movie", 12), ("tv", 21), ("movie", 555)}  # noqa: E731
    r = forside.for_guiden(JESPER, 0, gamle, KILDER, dag=DAG, nye=nye)
    assert [x["title"] for x in r["nyt"]["shelves"]] == ["Nyt på Stream365", "Nyt på Netflix"] and r["nyt"]["uge"] == 2      # kun titler, der faktisk vises, tæller – og kun én gang
    assert spurgt == [({1, 2}, 7)] and "Jul" in [x["title"] for x in r["shelves"]] and "Nyt på Netflix" not in [x["title"] for x in r["shelves"]]
    assert "nyt" not in forside.for_guiden(JESPER, 0, {"shelves": [gamle["shelves"][2]]}, KILDER, dag=DAG, nye=nye)          # ingen nyhedshylder: ingen side
    assert forside.for_guiden(JESPER, 0, gamle, KILDER, dag=DAG, nye=lambda *a: (_ for _ in ()).throw(RuntimeError("av")))["nyt"]["uge"] == 0
    assert forside.for_guiden(ANDEN, 0, gamle, KILDER, dag=DAG, nye=nye) is gamle                                           # uden Buddy: forsiden som før
    # ugens nye læses fra hyldernes titler: premieredato inden for 7 dage – eller, uden dato, kommet på hylden inden for 7 dage
    import datetime
    i_dag = datetime.date.today()
    main.kunder.run("DELETE FROM g_shelf_item WHERE shelf_id IN (901, 902)")
    for sid, tmdb, start, added in ((901, 1, (i_dag - datetime.timedelta(days=2)).isoformat(), "2020-01-01T00:00:00"), (901, 2, (i_dag - datetime.timedelta(days=20)).isoformat(), i_dag.isoformat()),
                                    (902, 3, "", i_dag.isoformat() + "T03:00:00"), (902, 4, "", "2020-01-01T00:00:00"), (902, 5, (i_dag + datetime.timedelta(days=9)).isoformat(), "")):
        main.kunder.run("INSERT INTO g_shelf_item (shelf_id, pos, kind, tmdb, title, year, poster, added, st, start) VALUES (?,?,?,?,?,?,?,?,?,?)", (sid, tmdb, "movie", tmdb, "T", "2026", "", added, "plex", start))
    assert hylder.nye_titler({901, 902, "b-smag"}) == {("movie", 1), ("movie", 3)} and hylder.nye_titler([]) == set()
    main.kunder.run("DELETE FROM g_shelf_item WHERE shelf_id IN (901, 902)")
    fj = open("nyt-login/find_js.py", encoding="utf-8").read()
    for x in ("HYN=j.nyt&&j.nyt.shelves&&j.nyt.shelves.length?j.nyt:null", "data-a='ny'", "data-a='nyx'", 'location.hash==="#nyt"', "i denne uge", "a[data-nav='nyt']"):
        assert x in fj, x
    assert '<a href="#nyt" data-nav="nyt" style="display:none">' in open("nyt-login/guide.html", encoding="utf-8").read()
