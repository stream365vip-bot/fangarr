"""3.26.0, trin C1b: "Hvad har du selv set?" – profilen bekræfter selv, hvad der er dens. Alle titler og konti er opdigtede."""
import datetime
import json
import pathlib
import shutil
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from app import kob, main
from app.buddy import guide, mere, motor, profil, reality, selvset

TOKEN = "t" * 40
H = {"X-Nyt-Token": TOKEN}
JESPER, NABO, KUNDE = 9001, 9003, 9002
NU = datetime.datetime(2026, 12, 5, 16, 0, 0)


def _ts(dage):
    return int((NU - datetime.timedelta(days=dage)).timestamp())


@pytest.fixture()
def c(monkeypatch):
    with TestClient(main.app) as cl:
        for t in ("b_profile", "b_set", "b_title", "b_plakat", "b_liste", "b_reality"):
            main.kunder.run(f"DELETE FROM {t}")
        for k in ("buddy_motor", "buddy_guide", "buddy_mere"):
            main.kv_set(k, "{}")
        motor._C["stempel"] = None
        selvset._H.clear(), selvset._rate.clear(), profil._rate.clear()
        monkeypatch.setattr(kob, "TOKEN", TOKEN)
        monkeypatch.setattr(selvset, "MIN_RUNDE", 0)                 # de fleste tests handler om historikken – fyldet med kendte titler prøves for sig
        for mod in (selvset, guide, profil):
            monkeypatch.setitem(mod.D, "nu", lambda: NU)
        monkeypatch.setitem(mere.D, "tmdb", lambda path, **p: {"posterPath": "/p%s.jpg" % path.rsplit("/", 1)[1]})
        guide.gem({"konti": {str(JESPER): {"on": True, "test": True, "navn": "Jesper"}, str(NABO): {"on": True, "test": False, "navn": "Nabo"}}})
        yield cl


@pytest.fixture()
def hist(c, monkeypatch):
    """hist(uid, [(kind, tmdb, dage siden, procent, afsnit)]) – kontoens afspilninger hos Tautulli. Titlerne lægges også i kataloget."""
    data = {}

    def taut(cmd, **kw):
        return {"data": data.get(kw.get("user_id"), [])}
    monkeypatch.setitem(guide.D, "tautulli", taut)
    monkeypatch.setitem(guide.D, "rk_tmdb", lambda rk, kind, title: int(str(rk).split("-")[0]))

    def laeg(uid, spil, samling=None, i_plex=True):
        for kind, tmdb, dage, pct, *afsnit in spil:
            ep = afsnit[0] if afsnit else 1
            r = {"media_type": "movie" if kind == "movie" else "episode", "date": _ts(dage), "percent_complete": pct,
                 "rating_key": f"{tmdb}-{ep}", "grandparent_rating_key": f"{tmdb}", "title": f"T{tmdb}", "full_title": f"T{tmdb}", "grandparent_title": f"T{tmdb}"}
            data.setdefault(uid, []).append(r)
            if not main.kunder.rows("SELECT 1 x FROM b_title WHERE kind=? AND tmdb=?", (kind, tmdb)):
                f = {"titel": f"Titel {tmdb}", "original": f"Titel {tmdb}", "samling": {"id": samling, "navn": "S"} if samling else None, "sprog": "en", "stemmer": 500, "bedoemmelse": 7}
                main.kunder.run("INSERT INTO b_title (kind, tmdb, title, year, i_plex, facts, tmdb_marks, ai_marks, kendskab, marked_at, status, created) VALUES (?,?,?,?,?,?,?,?,?,?,'fakta','x')",
                                (kind, tmdb, f"Titel {tmdb}", 2020, 1 if i_plex else 0, json.dumps(f), "{}", "{}", 0.9, "2026-12-05T00:00:00"))
        motor._C["stempel"] = None
        selvset._H.clear()
    return laeg


def _s(c, pid, uid=JESPER, **b):
    return c.post("/api/konto/find/selvset", json={"uid": uid, "pid": pid, **b}, headers=H).json()


def _ny(c, navn="Jesper", uid=JESPER, spurgt=True):
    pid = c.post("/api/konto/find/profil", json={"uid": uid, "hvad": "opret", "navn": navn}, headers=H).json()["id"]
    if spurgt:                                                       # de to spørgsmål er besvaret, medmindre testen handler om dem
        main.kunder.run("UPDATE b_profile SET smag_at='2026-12-01T00:00:00', fravalg='[]', form='begge' WHERE id=?", (pid,))
    return pid


def test_kun_faerdigsete_titler_og_kun_konti_med_buddy(c, hist):
    hist(JESPER, [("movie", 1, 2, 95), ("movie", 2, 3, 40), ("tv", 3, 4, 90, 1), ("tv", 3, 4, 90, 2), ("tv", 4, 5, 90, 1), ("tv", 5, 6, 90, 1), ("tv", 5, 6, 50, 2)])
    pid = _ny(c)
    d = _s(c, pid)
    assert d["on"] is True and d["vis"] is True and d["kort"] is False and d["bekraeftet"] == 0 and d["faerdig"] is False
    assert [(x["type"], x["id"]) for x in d["titler"]] == [("movie", 1), ("tv", 3)]          # film under 85 % og serier med ét færdigt afsnit er ikke med
    x = d["titler"][0]
    assert x == {"type": "movie", "id": 1, "title": "Titel 1", "year": 2020, "set": "2026-12-03", "poster": "https://image.tmdb.org/t/p/w185/p1.jpg"}
    assert _s(c, pid, uid=KUNDE) == {"on": False}
    assert c.post("/api/konto/find/selvset", json={"uid": JESPER, "pid": pid}).status_code == 404
    tom = _s(c, 0)                                                                            # Hele familien bliver ikke spurgt
    assert tom["vis"] is False and tom["titler"] == [] and _s(c, "x")["vis"] is False


def test_hoejst_ti_blandet_med_et_par_aeldre_og_en_pr_filmserie(c, hist):
    hist(JESPER, [("movie", i, i, 95) for i in range(1, 12)])                                  # 11 nye film
    hist(JESPER, [("tv", 20 + i, 20 + i, 95, e) for i in range(4) for e in (1, 2)])           # 4 nye serier
    hist(JESPER, [("movie", 40 + i, 100 + i, 95) for i in range(7)])                           # 7 ældre film
    hist(JESPER, [("movie", 60, 0, 95), ("movie", 61, 1, 95)], samling=7)                     # to film fra samme filmserie
    d = _s(c, _ny(c))["titler"]
    ids = [(x["type"], x["id"]) for x in d]
    assert len(d) == 15 and [x["set"] for x in d] == sorted((x["set"] for x in d), reverse=True)        # vises nyeste først
    assert ("movie", 60) in ids and ("movie", 61) not in ids                                   # højst én pr. filmserie
    assert sum(1 for k, _ in ids if k == "tv") >= 2                                            # serierne kommer med, selv om filmene er nyere
    assert sum(1 for x in d if x["set"] < "2026-09-06") == 5                                   # fem af de femten er set for mere end 90 dage siden


def test_svar_gemmes_og_kun_mig_og_sammen_er_bekraeftet(c, hist):
    hist(JESPER, [("movie", i, i, 95) for i in range(1, 6)])
    pid = _ny(c)
    for tmdb, svar in ((1, "mig"), (2, "sammen"), (3, "ikke"), (4, "ved_ikke")):
        assert _s(c, pid, hvad="svar", type="movie", id=tmdb, svar=svar)["ok"] is True
    assert selvset.bekraeftet(pid) == {("movie", 1), ("movie", 2)} and _s(c, pid, hvad="svar", type="movie", id=1, svar="mig")["bekraeftet"] == 2
    assert [x["id"] for x in _s(c, pid)["titler"]] == [5]                                      # besvarede titler spørges der ikke om igen
    assert _s(c, pid, hvad="svar", type="movie", id=1, svar="ikke")["bekraeftet"] == 1          # et svar kan ændres
    for b in (dict(type="movie", id=99, svar="mig"), dict(type="movie", id=5, svar="hader"), dict(type="bog", id=5, svar="mig"), dict(type="movie", id="x", svar="mig")):
        assert _s(c, pid, hvad="svar", **b)["ok"] is False                                     # kun titler, kontoen har set, og kun de kendte svar
    assert _s(c, 0, hvad="svar", type="movie", id=5, svar="mig").get("ok") is None              # Hele familien kan ikke svare
    r = main.kunder.rows("SELECT uid, svar, set_dato FROM b_set WHERE pid=? AND tmdb=2", (pid,))[0]
    assert (r["uid"], r["svar"], r["set_dato"][:10]) == (JESPER, "sammen", "2026-12-03")


def test_et_tryk_giver_baade_set_og_smag(c, hist):
    hist(JESPER, [("movie", i, i, 95) for i in range(1, 7)])
    pid = _ny(c)
    for tmdb, svar in ((1, "elsker"), (2, "kan_lide"), (3, "ikke_for_mig"), (4, "ikke_set"), (5, "ved_ikke")):
        assert _s(c, pid, hvad="svar", type="movie", id=tmdb, svar=svar)["ok"] is True
    assert selvset.bekraeftet(pid) == {("movie", 1), ("movie", 2), ("movie", 3)}                 # "Ikke for mig" er også set – "Har ikke set den" er ikke
    assert selvset.smag(pid) == {("movie", 1): "elsker", ("movie", 2): "kan_lide", ("movie", 3): "ikke_for_mig"}
    assert {k: selvset.tal()[pid][k] for k in ("set", "elsker", "kan_lide", "ikke_for_mig")} == {"set": 3, "elsker": 1, "kan_lide": 1, "ikke_for_mig": 1}
    assert [x["id"] for x in _s(c, pid)["titler"]] == [6]
    g = c.get("/api/buddy/guide").json()["profiler"][str(JESPER)][0]
    assert g["smag"] == {"set": 3, "elsker": 1, "kan_lide": 1, "ikke_for_mig": 1, "fravalg": [], "form": "begge", "laert": ""}


def test_en_konto_kan_ikke_svare_for_en_anden_kontos_profil(c, hist):
    hist(JESPER, [("movie", 1, 1, 95)])
    hist(NABO, [("movie", 1, 1, 95)])
    mit, fremmed = _ny(c), _ny(c, "Nabo", NABO)
    assert _s(c, mit, uid=NABO, hvad="svar", type="movie", id=1, svar="mig").get("ok") is None and _s(c, mit, uid=NABO)["titler"] == []
    assert _s(c, mit, uid=NABO, hvad="slut", on=True).get("ok") is None
    assert selvset.bekraeftet(mit) == set() and main.kunder.rows("SELECT set_at FROM b_profile WHERE id=?", (mit,))[0]["set_at"] is None
    assert _s(c, fremmed, uid=NABO, hvad="svar", type="movie", id=1, svar="sammen")["ok"] is True
    assert selvset.bekraeftet(mit) == set() and selvset.bekraeftet(fremmed) == {("movie", 1)}     # "Vi så den sammen" bekræfter kun for den, der svarer


def test_forlad_og_kortet_og_nyt_set_paa_kontoen(c, hist):
    hist(JESPER, [("movie", i, 10 + i, 95) for i in range(1, 4)])
    pid = _ny(c)
    assert _s(c, pid)["vis"] is True
    _s(c, pid, hvad="svar", type="movie", id=1, svar="mig")
    assert _s(c, pid, hvad="slut", on=False)["ok"] is True                                       # "Gør resten senere"
    d = _s(c, pid)
    assert d["vis"] is False and d["kort"] is True and d["faerdig"] is False and [x["id"] for x in d["titler"]] == [2, 3]      # kortet: du mangler to
    for i in (2, 3):
        _s(c, pid, hvad="svar", type="movie", id=i, svar="ikke")
    _s(c, pid, hvad="slut", on=True)
    d = _s(c, pid)
    assert d["vis"] is False and d["kort"] is False and d["titler"] == [] and d["faerdig"] is True and d["bekraeftet"] == 1
    hist(JESPER, [("movie", 50, 0, 95), ("movie", 51, 400, 95)])                                 # noget nyt er set … og en gammel dukker op i historikken
    selvset.D["nu"] = lambda: NU + datetime.timedelta(hours=1)
    d = _s(c, pid)
    assert d["kort"] is False and d["faerdig"] is True and d["titler"] == []                     # set FØR profilen blev færdig tæller ikke som nyt
    selvset._H.clear()
    main.kunder.run("UPDATE b_profile SET set_at='2026-12-04T00:00:00' WHERE id=?", (pid,))
    assert [x["id"] for x in _s(c, pid)["titler"]] == [50]                                       # kun det, der er set siden


def test_profilen_kan_selv_bede_om_flere(c, hist):
    hist(JESPER, [("movie", i, i, 95) for i in range(1, 21)])
    pid = _ny(c)
    d = _s(c, pid)
    assert len(d["titler"]) == 15 and d["rest"] == 5
    for x in d["titler"]:
        _s(c, pid, hvad="svar", type="movie", id=x["id"], svar="mig")
    _s(c, pid, hvad="slut", on=True)
    assert _s(c, pid)["titler"] == [] and _s(c, pid)["rest"] == 5 and _s(c, pid)["kort"] is False     # færdig: de gamle dukker ikke op af sig selv
    f = _s(c, pid, hvad="flere")
    assert len(f["titler"]) == 5 and f["rest"] == 0 and f["kort"] is False and f["vis"] is False        # … men profilen kan selv tage dem
    assert "Fortsæt med " in open("nyt-login/buddy_js.py", encoding="utf-8").read()


def test_tautulli_svarer_ikke_saa_spoerges_der_bare_ikke(c, hist, monkeypatch):
    pid = _ny(c)
    monkeypatch.setitem(guide.D, "tautulli", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("nede")))
    d = _s(c, pid)
    assert d == {"on": True, "vis": False, "kort": False, "titler": [], "bekraeftet": 0, "faerdig": False, "rest": 0, "spm": False}
    assert _s(c, pid, hvad="svar", type="movie", id=1, svar="mig")["ok"] is False


def test_titler_uden_for_plex_og_ulaeselige_titler_vises_ikke(c, hist):
    hist(JESPER, [("movie", 1, 1, 95)], i_plex=False)
    hist(JESPER, [("movie", 2, 2, 95), ("movie", 3, 3, 95)])
    main.kunder.run("UPDATE b_title SET title='기생충', facts=? WHERE tmdb=3", (json.dumps({"titel": "기생충", "original": "기생충"}),))
    motor._C["stempel"] = None
    assert [x["id"] for x in _s(c, _ny(c))["titler"]] == [2]


def _kat(tmdb, kind="movie", stemmer=1000, sprog="en", samling=None, **v):
    """En titel i kataloget med AI-mærker (til det kendte fyld og til "lært")."""
    from app.buddy import katalog
    aik = set(katalog.ai_keys(kind))
    tm = {p["key"]: 0 for p in katalog.PUNKTER if p["key"] not in aik}
    am = {k: 0 for k in aik}
    for k, x in v.items():
        (am if k in aik else tm)[k] = x
    f = {"titel": f"Kendt {tmdb}", "original": f"Kendt {tmdb}", "stemmer": stemmer, "bedoemmelse": 7, "sprog": sprog, "samling": {"id": samling, "navn": "S"} if samling else None}
    main.kunder.run("DELETE FROM b_title WHERE kind=? AND tmdb=?", (kind, tmdb))
    main.kunder.run("INSERT INTO b_title (kind, tmdb, title, year, i_plex, facts, tmdb_marks, ai_marks, kendskab, marked_at, status, created) VALUES (?,?,?,?,1,?,?,?,?,?,'fakta','x')",
                    (kind, tmdb, f"Kendt {tmdb}", 2015, json.dumps(f), json.dumps(tm), json.dumps(am), 0.9, "2026-12-05T00:00:00"))
    motor._C["stempel"] = None


def test_ny_kunde_uden_historik_faar_kendte_titler(c, hist, monkeypatch):
    monkeypatch.setattr(selvset, "MIN_RUNDE", 8)
    for i, g in enumerate(["krimi", "komedie", "scifi", "drama", "fantasy", "gys", "western", "krig", "romantik", "musik"]):
        _kat(100 + i, kind="tv" if i % 2 else "movie", stemmer=9000 - i * 100, **{g: 1})
    _kat(200, stemmer=9500, krimi=1), _kat(201, stemmer=9400, krimi=1, samling=7), _kat(202, stemmer=9300, komedie=1, samling=7)      # flere af samme slags
    _kat(300, stemmer=50, sprog="da", drama=1), _kat(301, kind="tv", stemmer=40, sprog="da", krimi=1)                               # to danske med få stemmer
    hist(JESPER, [("movie", 1, 2, 95)])                                                        # kontoen har kun set én titel færdig
    pid = _ny(c, spurgt=False)
    d = _s(c, pid)
    t = d["titler"]
    assert d["vis"] is True and len(t) == 8 and (t[0]["id"], t[0].get("kendt")) == (1, None) and all(x.get("kendt") for x in t[1:])    # historikken først
    ids = [x["id"] for x in t[1:]]
    assert 300 in ids and 301 in ids                                                           # et par danske, selv om få har stemt
    assert 200 in ids and 201 not in ids                                                       # den mest kendte krimi – ikke en krimi mere
    assert "set" not in t[1] and t[1]["title"].startswith("Kendt") and t[1]["poster"].endswith(".jpg")
    assert 2 <= sum(1 for x in t if x["type"] == "tv") <= 5                                    # film og serier blandet
    assert _s(c, pid, hvad="svar", type="movie", id=200, svar="elsker")["ok"] is True          # en kendt titel kan besvares, selv om kontoen ikke har set den
    assert _s(c, pid, hvad="svar", type="movie", id=99999, svar="elsker")["ok"] is False       # … men ikke en titel, der slet ikke ligger i Plex
    assert selvset.bekraeftet(pid) == {("movie", 200)} and 200 not in [x["id"] for x in _s(c, pid)["titler"]]
    _s(c, pid, hvad="slut", on=True)
    assert [x for x in _s(c, pid)["titler"] if x.get("kendt")] == []                           # fyldet kommer kun i første runde


def test_de_to_spoergsmaal_og_fravalg(c, hist):
    hist(JESPER, [("movie", 1, 2, 95)])
    pid = _ny(c, spurgt=False)
    d = _s(c, pid)
    assert d["spm"] is True and [x["key"] for x in d["fravalg_valg"]] == ["gys", "vold", "reality", "anime", "superhelte", "western", "musical"] and d["fravalg_valg"][0]["navn"] == "Gys"
    _s(c, pid, hvad="svar", type="movie", id=1, svar="elsker"), _s(c, pid, hvad="slut", on=False)
    assert _s(c, pid)["kort"] is True and _s(c, pid)["titler"] == [] and _s(c, pid)["spm"] is True      # titlerne er klaret, men spørgsmålene mangler: kortet står der
    r = _s(c, pid, hvad="smag", fravalg=["gys", "western", "hacket", 7], form="serier")
    assert r["ok"] is True and selvset.fravalgt(pid) == {"gys", "western"} and selvset.spoergsmaal(JESPER, pid) == {"spurgt": True, "fravalg": ["gys", "western"], "form": "serier"}
    d = _s(c, pid)
    assert d["spm"] is False and d["kort"] is False and d["fravalg_valg"] == []
    assert _s(c, pid, hvad="smag", fravalg="gys", form="alt")["ok"] is True and selvset.spoergsmaal(JESPER, pid)["form"] == "begge" and selvset.fravalgt(pid) == set()
    fremmed = _ny(c, "Nabo", NABO, spurgt=False)
    assert _s(c, fremmed, hvad="smag", fravalg=["gys"], form="film").get("ok") is None and selvset.fravalgt(fremmed) == set()          # en anden kontos profil kan ikke ændres
    g = c.get("/api/buddy/guide").json()["profiler"][str(JESPER)][0]["smag"]
    assert g["form"] == "begge" and g["fravalg"] == []


def test_fravalg_er_smalle_og_genkendes_paa_maerker_genre_og_noegleord(c, hist):
    _kat(1, gys=1), _kat(2, western=0.6), _kat(3, vold=1), _kat(4, vold=0.6, romantik=1, animation=1, krig=1, scifi=1, dokumentar=1)
    for tmdb, kind, ekstra in ((5, "tv", {"genrer": [10764]}), (6, "tv", {"noegleord": ["Anime"]}), (7, "movie", {"noegleord": ["superhero", "based on comic"]}),
                               (8, "movie", {"noegleord": ["musical"]}), (9, "movie", {"noegleord": ["based on comic"]})):
        _kat(tmdb, kind=kind)
        f = json.loads(main.kunder.rows("SELECT facts FROM b_title WHERE kind=? AND tmdb=?", (kind, tmdb))[0]["facts"])
        main.kunder.run("UPDATE b_title SET facts=? WHERE kind=? AND tmdb=?", (json.dumps({**f, **ekstra}), kind, tmdb))
    _kat(10, animation=1, sprog="ja"), _kat(11, kind="tv")
    f = json.loads(main.kunder.rows("SELECT facts FROM b_title WHERE kind='tv' AND tmdb=11")[0]["facts"])
    main.kunder.run("UPDATE b_title SET facts=? WHERE kind='tv' AND tmdb=11", (json.dumps({**f, "genrer": [10764]}),))
    reality.gem({("tv", 5): "dating", ("tv", 11): "arbejde"}, "jesper")          # nr. 5 er et datingprogram, nr. 11 et bilprogram
    motor._C["stempel"] = None
    K = selvset.fravalg_kort()
    assert K == {("movie", 1): {"gys"}, ("movie", 2): {"western"}, ("movie", 3): {"vold"}, ("tv", 5): {"reality"}, ("tv", 6): {"anime"}, ("movie", 7): {"superhelte"},
                 ("movie", 8): {"musical"}, ("movie", 10): {"anime"}}          # brede genrer, vold på 0,6, bilprogrammet og "based on comic" alene rammer intet
    assert {k for k, _ in selvset.FRAVALG}.isdisjoint({"romantik", "animation", "dokumentar", "scifi", "krig"})
    tal = {f["key"]: f for f in c.get("/api/buddy/guide").json()["fravalg"]}
    assert tal["anime"]["antal"] == 2 and tal["gys"] == {"key": "gys", "navn": "Gys", "antal": 1, "eksempler": ["Kendt 1"]} and tal["vold"]["navn"] == "Meget vold" and tal["vold"]["antal"] == 1 and tal["reality"]["navn"] == "Dating- og kendisreality" and tal["reality"]["antal"] == 1
    pid = _ny(c, spurgt=False)
    assert _s(c, pid, hvad="smag", fravalg=["romantik", "animation", "anime"], form="film")["ok"] is True and selvset.fravalgt(pid) == {"anime"}       # gamle, brede valg gemmes ikke
    r = _s(c, pid, hvad="ret")
    assert r["fravalg"] == ["anime"] and r["form"] == "film" and len(r["fravalg_valg"]) == 7        # profilen kan rette sine svar bagefter
    _s(c, pid, hvad="smag", fravalg=[], form="serier")
    assert _s(c, pid, hvad="ret")["fravalg"] == [] and _s(c, pid, hvad="ret")["form"] == "serier"
    assert _s(c, 0, hvad="ret").get("fravalg_valg") is None


def test_laert_tager_genren_med_selv_om_den_er_almindelig_og_gentager_ikke_ord(c, hist):
    for i in range(1, 7):
        _kat(i, drama=1, dialog=1, alvorlig=1 if i < 5 else 0, jordnaer=1)
    for i in range(20, 60):
        _kat(i, drama=1)                                                                          # drama er lige så almindeligt i biblioteket
    hist(JESPER, [("movie", i, i, 95) for i in range(1, 7)])
    pid = _ny(c)
    for i in range(1, 7):
        _s(c, pid, hvad="svar", type="movie", id=i, svar="kan_lide")
    assert selvset.laert(pid) == "alvorlige dramaer, realistiske historier og gode dialoger"      # før: "gode dialoger, alvorlige historier og realistiske historier"


def test_laert_naevner_kun_det_der_tydeligt_gaar_igen(c, hist):
    _kat(1, komedie=1, feelgood=1, smaaby=1), _kat(2, komedie=1, feelgood=1), _kat(3, komedie=1, feelgood=1), _kat(4, drama=1, storby=1)
    for i in range(20, 60):
        _kat(i, krimi=1, moerk=1)
    hist(JESPER, [("movie", i, i, 95) for i in range(1, 5)])
    pid = _ny(c)
    for i in range(1, 5):
        _s(c, pid, hvad="svar", type="movie", id=i, svar="kan_lide")
    assert selvset.laert(pid) == "varme komedier"                                                  # småby og storby står kun på én titel hver – nævnes ikke


def test_buddy_siger_hvad_han_har_laert(c, hist):
    for i in range(1, 6):
        _kat(i, krimi=1, moerk=1, langsom=0.8)
    for i in range(20, 60):
        _kat(i, komedie=1, feelgood=1)                                                        # biblioteket er ellers mest varme komedier
    hist(JESPER, [("movie", i, i, 95) for i in range(1, 6)] + [("movie", 20, 9, 95)])
    for i in range(1, 6):
        main.kunder.run("UPDATE b_title SET title=? WHERE tmdb=?", (f"Titel {i}", i))
    motor._C["stempel"] = None
    pid = _ny(c)
    assert selvset.laert(pid) == "" and _s(c, pid, hvad="laert")["laert"] == ""                # ingen svar endnu
    _s(c, pid, hvad="svar", type="movie", id=1, svar="elsker"), _s(c, pid, hvad="svar", type="movie", id=2, svar="kan_lide")
    assert selvset.laert(pid) == ""                                                            # to positive svar er for lidt
    _s(c, pid, hvad="svar", type="movie", id=3, svar="elsker"), _s(c, pid, hvad="svar", type="movie", id=20, svar="ikke_for_mig")
    t = _s(c, pid, hvad="laert")["laert"]
    assert t == "mørke krimier og roligt tempo" and not any(ch.isdigit() for ch in t)          # hverdagssprog, ingen tal
    assert c.get("/api/buddy/guide").json()["profiler"][str(JESPER)][0]["smag"]["laert"] == t


def test_slet_profil_og_start_forfra_sletter_svarene(c, hist):
    hist(JESPER, [("movie", 1, 1, 95), ("movie", 2, 2, 95)])
    a, b = _ny(c), _ny(c, "Sigi")
    _s(c, a, hvad="svar", type="movie", id=1, svar="mig"), _s(c, b, hvad="svar", type="movie", id=2, svar="mig")
    g = c.get("/api/buddy/guide").json()["profiler"][str(JESPER)]
    assert [(p["navn"], p["smag"]["set"]) for p in g] == [("Jesper", 1), ("Sigi", 1)]
    c.post("/api/konto/find/profil", json={"uid": JESPER, "hvad": "slet", "pid": a}, headers=H)
    assert selvset.svar_for(a) == {} and selvset.bekraeftet(b) == {("movie", 2)}
    assert c.post("/api/buddy/guide/forfra", json={"uid": JESPER}).json()["slettet"] == 2
    assert main.kunder.rows("SELECT COUNT(*) n FROM b_set")[0]["n"] == 0


def test_guiden_har_hvad_har_du_selv_set(tmp_path):
    p = pathlib.Path(__file__).resolve().parent.parent / "nyt-login"
    if str(p) not in sys.path:
        sys.path.append(str(p))
    import buddy_js
    s = buddy_js.BUDDY_JS
    for x in ("Hvad syntes du?", "Elsker den", "Kan lide den", "Ikke for mig", "Har ikke set den", "Gør resten senere", "nye titler er set på kontoen", '"/api/find/selvset"',
              "blander jeg ikke de andres ind", "Svar nu", "setflere", "slipper du for at lede længe i aften", "Til forsiden", "NÅR I SER SAMMEN", "kælenavn",
              "Er der noget, du aldrig vil se?", "Hvad foretrækker du?", "Mest film", "Begge dele", "Indtil videre ser det ud til, at du er til", "Her er nogle kendte titler", 'hvad:"smag"',
              "Kan ikke huske det", "Ret det, du aldrig vil se", 'hvad:"ret"', "Du kan altid rette det under Min konto"):
        assert x in s, x
    app = (p / "app.py").read_text(encoding="utf-8")
    assert '"selvset": 300' in app and '"navn", "svar", "fravalg", "form", "rolle", "sete", "ikke", "spring", "at", "tekst", "chat", "hele")' in app
    js = open("app/static/js/buddy.js", encoding="utf-8").read()
    assert "bekræftet set" in js and "p.smag.elsker" in js
    assert "data-v='mig'" not in s and "Jeg så den" not in s                                     # ét tryk: ingen grøn "Jeg så den"-knap længere
    assert s.index("data-a='ny'") < s.index("NÅR I SER SAMMEN")                                  # Ny profil står før Hele familien
    if shutil.which("node"):
        f = tmp_path / "b.js"
        f.write_text(s)
        assert subprocess.run(["node", "--check", str(f)]).returncode == 0
