"""3.33.0, trin C1e (første del): profilens egne hylder på guidens forside. Alle titler og profiler er opdigtede."""
import pytest

from app import hylder, kob, main
from app.buddy import forside, guide, mere, motor, selvset, smag
from test_53_buddy_smag import ACTION, H, JESPER, KOMEDIE, KRIMI, TOKEN, _kat, c  # noqa: F401

ANDEN = 9002
GAMLE = {"shelves": [{"id": "1", "shelf": 1, "title": "Nyt på Stream365", "items": [1]}, {"id": "2", "shelf": 2, "title": "Nyt på Netflix", "items": [1]},
                     {"id": "3:X", "shelf": 3, "title": "Fordi du så X", "items": [1]}, {"id": "4:Y", "shelf": 4, "title": "Kan ønskes – fordi du så Y", "items": [1]},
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
    smag.gem("blandet")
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
    assert titler[-3:] == ["Kan ønskes – fordi du så Y", "Gør serien færdig", "Jul"]                  # de blev; Nyt, tjenesten, gammel Fordi, Klassikere og skuespiller er væk
    assert not {"Nyt på Stream365", "Nyt på Netflix", "Fordi du så X", "Klassikere", "Mere med en skuespiller"} & set(titler)
    sm = r["shelves"][0]
    assert (sm["id"], sm["shelf"], sm["view"], sm["head"]) == ("b:smag", "b-smag", "row", "text") and len(sm["items"]) == 10
    x = sm["items"][0]
    assert set(x) == {"type", "id", "title", "year", "poster", "badge", "sub"} and x["badge"] == "SE NU" and x["poster"].endswith("/p%d.jpg" % x["id"])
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
    med = cl.post("/api/konto/find/hylder", json={"uid": JESPER, "pid": pid}, headers=H).json()
    assert med["shelves"][0]["title"] == "Rammer din smag" and "Nyt på Netflix" not in [x["title"] for x in med["shelves"]]
    anden = cl.post("/api/konto/find/hylder", json={"uid": ANDEN, "pid": pid}, headers=H).json()
    assert [x["title"] for x in anden["shelves"]] == [x["title"] for x in GAMLE["shelves"]]                              # en anden konto kan ikke bruge profilen
    fj = open("nyt-login/find_js.py", encoding="utf-8").read()
    bj = open("nyt-login/buddy_js.py", encoding="utf-8").read()
    for x in ('api("hylder",{hide:hyHide(),pid:bPid()})', 'addEventListener("s365profil",hyIgen)', 'addEventListener("s365buddy",hyIgen)', 'x.id.indexOf("b-")===0'):
        assert x in fj, x
    assert bj.count('CustomEvent("s365buddy")') == 2
