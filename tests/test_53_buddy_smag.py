"""3.31.0–3.32.0, trin C1d: smagen regnes ud på fire måder, side om side i Fangarr. Alle titler og profiler er opdigtede."""
import json

import pytest
from fastapi.testclient import TestClient

from app import kob, main
from app.buddy import guide, katalog, motor, profil, reality, selvset, smag

TOKEN = "t" * 40
H = {"X-Nyt-Token": TOKEN}
JESPER = 9001


def _kat(tmdb, kind="movie", stemmer=1000, titel=None, samling=None, kendskab=0.9, ord=(), **v):
    aik = set(katalog.ai_keys(kind))
    tm = {p["key"]: 0 for p in katalog.PUNKTER if p["key"] not in aik}
    am = {k: 0 for k in aik}
    for k, x in v.items():
        (am if k in aik else tm)[k] = x
    f = {"titel": titel or f"T{tmdb}", "original": titel or f"T{tmdb}", "stemmer": stemmer, "bedoemmelse": 7, "sprog": "en", "noegleord": list(ord),
         "samling": {"id": samling, "navn": "S"} if samling else None}
    main.kunder.run("INSERT INTO b_title (kind, tmdb, title, year, i_plex, facts, tmdb_marks, ai_marks, kendskab, marked_at, status, created) VALUES (?,?,?,?,1,?,?,?,?,?,'fakta','x')",
                    (kind, tmdb, titel or f"T{tmdb}", 2015, json.dumps(f), json.dumps(tm), json.dumps(am), kendskab, "2026-12-05T00:00:00"))


KRIMI = dict(krimi=1, moerk=1, langsom=1, nordisk=1)
KOMEDIE = dict(komedie=1, feelgood=1, let=1, storby=1)
ACTION = dict(action=1, haesblaesende=1, visuel=1, fremtid=1)


@pytest.fixture()
def c(monkeypatch):
    with TestClient(main.app) as cl:
        for t in ("b_profile", "b_set", "b_title", "b_reality"):
            main.kunder.run(f"DELETE FROM {t}")
        for k in ("buddy_motor", "buddy_guide", "buddy_mere", "buddy_smag"):
            main.kv_set(k, "{}")
        monkeypatch.setattr(kob, "TOKEN", TOKEN)
        guide.gem({"konti": {str(JESPER): {"on": True, "test": True, "navn": "Jesper"}}})
        for i in range(1, 11):
            _kat(i, titel=f"Krimi {i}", stemmer=5000 - i, **KRIMI)
            _kat(100 + i, titel=f"Komedie {i}", stemmer=4000 - i, **KOMEDIE)
            _kat(200 + i, titel=f"Action {i}", stemmer=3000 - i, **ACTION)
        _kat(300, titel="Krimikomedie", krimi=1, komedie=1, moerk=0.6, feelgood=0.6)
        motor._C["stempel"] = None
        yield cl


def _top(r, m, n=5):
    return [x["title"] for x in r["metoder"][m][:n]]


def test_tre_maader_og_det_man_har_set_foreslaas_ikke(c):
    svar = {("movie", 1): "elsker", ("movie", 2): "elsker", ("movie", 3): "kan_lide", ("movie", 4): "ikke_set"}
    r = smag.regn(svar)
    assert r["grund"] == "" and set(r["metoder"]) == {"snit", "naer", "bedste", "blandet"} and r["ankre"]["elsker"] == ["Krimi 1", "Krimi 2"]
    for m in r["metoder"]:
        titler = [x["title"] for x in r["metoder"][m]]
        assert not {"Krimi 1", "Krimi 2", "Krimi 3"} & set(titler)
        if m == "blandet":
            continue                               # set og bedømt: foreslås ikke
        assert "Krimi 4" in titler[:7] and all(t.startswith("Krimi") for t in titler[:7])        # "Har ikke set den" kan godt foreslås
    x = r["metoder"]["naer"][0]
    assert x["score"] == 100 and x["fra"][0]["lighed"] == 100 and x["fra"][0]["titel"] in ("Krimi 1", "Krimi 2") and x["straf"] == 0 and len(x["fra"]) == 3
    assert r["metoder"]["bedste"][0]["flere"] == 2                                               # ligner også de to andre krimier, profilen kan lide


def test_for_faa_positive_svar_giver_en_grund(c):
    r = smag.regn({("movie", 1): "elsker", ("movie", 2): "kan_lide", ("movie", 3): "ikke_for_mig", ("movie", 99999): "elsker"})
    assert r["metoder"] == {} and "under 3" in r["grund"] and r["ankre"]["uden_maerker"] == 1


def test_ikke_for_mig_traekker_fra_men_udelukker_ikke(c):
    svar = {("movie", 1): "elsker", ("movie", 2): "elsker", ("movie", 101): "elsker", ("movie", 102): "ikke_for_mig"}
    r = smag.regn(svar, top=40)
    kom = [x for x in r["metoder"]["naer"] if x["title"].startswith("Komedie")]
    assert kom and all(x["straf"] == 10 and x["nej"] == "Komedie 2" for x in kom)                # ligner 100 → højeste straf, men de er der stadig
    assert _top(r, "naer", 8) == [f"Krimi {i}" for i in range(3, 11)]                             # krimierne står nu øverst
    assert "Komedie 2" not in [x["title"] for x in r["metoder"]["naer"]]


def test_fravalg_fjerner_helt_og_film_serie_valget_skubber_kun(c):
    _kat(400, titel="Krimigys", stemmer=9000, gys=1, **KRIMI)
    _kat(401, kind="tv", titel="Krimiserien", stemmer=10, **KRIMI)
    motor._C["stempel"] = None
    svar = {("movie", 1): "elsker", ("movie", 2): "elsker", ("movie", 3): "elsker"}
    assert "Krimigys" in [x["title"] for x in smag.regn(svar)["metoder"]["naer"]]
    assert "Krimigys" not in [x["title"] for x in smag.regn(svar, fravalg={"gys"})["metoder"]["naer"]]    # et fravalg fjerner titlen helt
    assert smag.regn(svar, form="serier")["metoder"]["naer"][0]["title"] == "Krimiserien"                  # +2 til serier løfter den øverst
    film = smag.regn(svar, form="film")["metoder"]["naer"]
    assert "Krimiserien" in [x["title"] for x in film] and film[0]["title"] != "Krimiserien"               # … men valget er aldrig et filter


def test_to_smage_gennemsnittet_bliver_lunkent(c):
    svar = {("movie", 1): "elsker", ("movie", 2): "elsker", ("movie", 101): "elsker", ("movie", 102): "elsker"}
    r = smag.regn(svar)
    assert r["metoder"]["naer"][0]["score"] == 100 and r["metoder"]["bedste"][0]["score"] == 100
    assert r["metoder"]["snit"][0]["score"] < 80                                                 # gennemsnittet rammer ingen af de to smage rent
    assert {x["title"][:5] for x in r["metoder"]["naer"][:16]} == {"Krimi", "Komed"}             # begge smage er med hos "den nærmeste"
    assert any(x["kun_her"] for m in r["metoder"].values() for x in m) or _top(r, "snit", 30) == _top(r, "naer", 30)


def test_hoejst_en_fra_samme_filmserie(c):
    for i in range(500, 505):
        _kat(i, titel=f"Sagaen {i - 499}", samling=7, **KRIMI)
    motor._C["stempel"] = None
    r = smag.regn({("movie", 1): "elsker", ("movie", 2): "elsker", ("movie", 3): "elsker"})
    assert sum(1 for x in r["metoder"]["naer"] if x["title"].startswith("Sagaen")) == 1


def test_testprofilerne_bygges_af_bibliotekets_egne_titler(c):
    for k, navn, *_ in smag.TESTPROFILER:
        tp = smag.testprofil(k)
        assert tp["navn"] == navn and isinstance(tp["svar"], dict)
    tp = smag.testprofil("komedie")
    assert sum(1 for v in tp["svar"].values() if v == "elsker") == 4 and sum(1 for v in tp["svar"].values() if v == "kan_lide") == 4
    assert all(main.kunder.rows("SELECT title FROM b_title WHERE tmdb=?", (t,))[0]["title"].startswith("Komedie") for (_, t), v in tp["svar"].items() if v != "ikke_for_mig")
    delt = smag.testprofil("delt")["svar"]
    assert {main.kunder.rows("SELECT title FROM b_title WHERE tmdb=?", (t,))[0]["title"][:5] for (_, t), v in delt.items() if v != "ikke_for_mig"} == {"Krimi", "Komed"}
    assert smag.testprofil("findes-ikke") is None


def test_lidt_af_det_hele_fordeler_paa_skift_med_loft(c):
    """3.32.0: hver titel leverer fra sin egen rangliste – 4 pr. Elsker, 2 pr. Kan lide – på skift, Elsker først. Ingen fyld."""
    svar = {("movie", 201): "kan_lide", ("movie", 1): "elsker", ("movie", 101): "elsker"}
    r = smag.regn(svar)
    b = r["metoder"]["blandet"]
    assert [x["title"][:5] for x in b] == ["Krimi", "Komed", "Actio", "Krimi", "Komed", "Actio", "Krimi", "Komed", "Krimi", "Komed"]     # 4 + 4 + 2, ikke 30
    assert all(x["via"] == x["fra"][0]["titel"] and x["score"] == 100 for x in b) and len({x["title"] for x in b}) == 10
    assert [(t["titel"], t["svar"], t["gav"], t["bedste"]) for t in r["ankre"]["tal"]] == [("Krimi 1", "elsker", 4, 100), ("Komedie 1", "elsker", 4, 100), ("Action 1", "kan_lide", 2, 100)]
    assert all(x["title"].startswith(("Krimi", "Komed")) for x in r["metoder"]["naer"][:18])       # … hvor "den nærmeste" lader de to Elsker fylde alt
    assert smag.regn(svar, top=5)["metoder"]["blandet"][4]["title"].startswith("Komed") and len(smag.regn(svar, top=5)["metoder"]["blandet"]) == 5


def test_lidt_af_det_hele_fylder_ikke_op_og_tager_ikke_samme_titel_to_gange(c):
    _kat(600, titel="Ene", western=1, musik=1, kostume=1)                    # ligner intet i biblioteket godt nok
    _kat(601, titel="Næsten krimi", krimi=1, moerk=1, langsom=0.6)           # under krimiernes bedste, men inden for 15 point? ellers falder den fra
    for i in range(500, 503):
        _kat(i, titel=f"Sagaen {i - 499}", samling=7, stemmer=9000, **KRIMI)
    motor._C["stempel"] = None
    svar = {("movie", 1): "elsker", ("movie", 2): "elsker", ("movie", 600): "elsker"}
    r = smag.regn(svar)
    b = r["metoder"]["blandet"]
    tal = {t["titel"]: t for t in r["ankre"]["tal"]}
    assert tal["Ene"]["gav"] == 0 and tal["Ene"]["gode"] == 0 and tal["Ene"]["bedste"] < 50          # bundgrænsen: ingen fyld
    assert tal["Krimi 1"]["gav"] == 4 and tal["Krimi 2"]["gav"] == 4 and len(b) == 8 and len({x["tmdb"] for x in b}) == 8
    assert sum(1 for x in b if x["title"].startswith("Sagaen")) == 1                                  # højst én fra samme filmserie
    assert all(x["fra"][0]["lighed"] >= tal[x["via"]]["bedste"] - 15 for x in b)
    ikke = smag.regn({**svar, ("movie", 3): "ikke_for_mig"}, top=40)["metoder"]["blandet"]
    assert ikke and all(x["straf"] == 10 and x["score"] == 90 for x in ikke if x["title"].startswith("Krimi"))   # "Ikke for mig" trækker også fra her


def test_fanen_smag_i_fangarr(c):
    g = c.get("/api/buddy/smag").json()
    assert [m["key"] for m in g["metoder_liste"]] == ["snit", "naer", "bedste", "blandet"] and len(g["testprofiler"]) == 8 and g["profiler"] == [] and "hvem" not in g and g["valgt_metode"] == ""
    t = c.get("/api/buddy/smag?test=komedie").json()
    assert t["hvem"]["navn"] == "Hygge og humor" and len(t["metoder"]["naer"]) > 0 and t["grund"] == ""
    pid = c.post("/api/konto/find/profil", json={"uid": JESPER, "hvad": "opret", "navn": "Jesper"}, headers=H).json()["id"]
    for tmdb, svar in ((1, "elsker"), (2, "elsker"), (3, "kan_lide"), (101, "ikke_for_mig")):
        main.kunder.run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, at) VALUES (?,?,?,?,?,?)", (pid, JESPER, "movie", tmdb, svar, "2026-12-05T20:00:00"))
    selvset.gem_spoergsmaal(JESPER, pid, [], "film")
    p = c.get(f"/api/buddy/smag?pid={pid}").json()
    assert p["profiler"] == [{"pid": pid, "navn": "Jesper", "konto": str(JESPER)}] and p["hvem"]["form"] == "film" and p["ankre"]["ikke_for_mig"] == ["Komedie 1"]
    assert p["metoder"]["bedste"][0]["title"].startswith("Krimi")
    assert c.get("/api/buddy/smag?pid=99999").json()["grund"] == "Ukendt profil" and c.get("/api/buddy/smag?test=x").json()["grund"] == "Ukendt testprofil"
    assert c.post("/api/buddy/smag/valg", json={"metode": "bedste"}).json() == {"metode": "bedste"} and c.get("/api/buddy/smag").json()["valgt_metode"] == "bedste"
    assert c.post("/api/buddy/smag/valg", json={"metode": "magi"}).status_code == 400
    js = open("app/static/js/buddy.js", encoding="utf-8").read()
    for x in ('["smag", "Smag"]', "buSmagVaelg", "Kopiér til Claude", "Faste testprofiler", "Brug denne måde", "kun her", "det gav hver titel", "loft_elsker"):
        assert x in js, x
