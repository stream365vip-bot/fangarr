"""3.40.0: forsiden hurtigere – ikoner for sig, Prowlarr-svar i ét opslag, tiden til Plex husket, og smagen regnes ikke om af "Har set den"."""
import json
import pathlib
import sys

from app import find, forslag, hylder, kunder
from app.buddy import forside, selvset, smag
from test_53_buddy_smag import H, JESPER, c  # noqa: F401
from test_56_buddy_bud import _svar, p  # noqa: F401


def test_prowlarr_svar_i_et_opslag_giver_det_samme(client):  # noqa: F811
    nu, senere = find._iso(find._now()), "2099-01-01T00:00:00"
    for key, found, data in (("movie:1", 1, {"best": {"size": 5}}), ("movie:2", 0, {}), ("tv:3", 1, {"complete": True}), ("tv:4", 1, {"complete": False}), ("tv:5", 1, {})):
        kunder.run("INSERT OR REPLACE INTO f_avail (key, found, data, checked, next_check) VALUES (?,?,?,?,?)", (key, found, json.dumps(data), nu, senere))
    alle = hylder._avail_alle()
    for kind, tmdb in (("movie", 1), ("movie", 2), ("tv", 3), ("tv", 4), ("movie", 999)):
        assert hylder._avail_fra(alle, kind, tmdb) == forslag._avail(kind, tmdb), (kind, tmdb)
    # et gammelt seriesvar uden "complete" går gennem forslag._avail, som beder køen tjekke det igen
    assert hylder._avail_fra(alle, "tv", 5)["found"] is False
    assert kunder.one("SELECT next_check FROM f_avail WHERE key='tv:5'")["next_check"] < senere


def test_tiden_til_plex_huskes(client, monkeypatch):  # noqa: F811
    find._LP.clear()
    kald = []
    rigtig = kunder.rows
    monkeypatch.setattr(kunder, "rows", lambda sql, args=(): (kald.append(sql) if "f_wish" in sql else None) or rigtig(sql, args))      # kun opslagene efter tiden – andre job kører i baggrunden
    a = find.learned_post(True)
    n = len(kald)
    assert find.learned_post(True) == a and len(kald) == n            # andet opslag rører ikke databasen
    find.learned_post(False)
    assert len(kald) > n                                               # den anden slags tekster har sit eget svar
    find._LP.clear()


def test_har_set_den_regner_ikke_smagen_om(p, monkeypatch):  # noqa: F811
    cl, pid = p
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    monkeypatch.setattr(smag, "indst", lambda: {"metode": "blandet"})
    kald = []
    rigtig = smag.regn
    monkeypatch.setattr(smag, "regn", lambda *a, **k: kald.append(1) or rigtig(*a, **k))
    forside._C.clear()
    q = selvset.spoergsmaal(JESPER, pid)
    liste, alle = forside._smag(pid, selvset.svar_for(pid), set(q["fravalg"]), q["form"] or "begge")
    foer = len(kald)
    assert liste
    set_den = liste[0][:2]
    kunder.run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, at) VALUES (?,?,?,?,?,?)", (pid, JESPER, set_den[0], set_den[1], "set", "2026-12-09T14:00:00"))
    assert forside._smag(pid, selvset.svar_for(pid), set(q["fravalg"]), q["form"] or "begge")[0] == liste and len(kald) == foer      # husket
    hylder_nu, har_smag, brugt, _ = forside._personlige(JESPER, pid, "2026-12-09")
    assert set_den not in {(x["type"], x["id"]) for r in hylder_nu for x in r["items"]}                                               # men titlen vises ikke
    kunder.run("UPDATE b_set SET svar='elsker' WHERE pid=? AND tmdb=?", (pid, set_den[1]))
    forside._smag(pid, selvset.svar_for(pid), set(q["fravalg"]), q["form"] or "begge")
    assert len(kald) == foer + 1 and forside.HUSK >= 3600                                                                               # en bedømmelse regner om


def test_guiden_henter_ikoner_for_sig_og_ikke_hylderne_igen():
    nyt = pathlib.Path(__file__).resolve().parents[1] / "nyt-login"
    app = (nyt / "app.py").read_text(encoding="utf-8")
    assert '@app.get("/api/ikon/{sid}")' in app and "max-age=31536000, immutable" in app and "konto_allowed(req)" in app[app.index('"/api/ikon/{sid}"'):][:900]
    sys.path.insert(0, str(nyt))
    try:
        import find_js
        s = find_js.FIND_JS
    finally:
        sys.path.remove(str(nyt))
    assert "function hyFjern(" in s and 'if(a==="bs")hyFjern(q.type,q.id)' in s and 'if(a==="bf")hyIgen()' in s


def test_smagen_regnes_ud_paa_forhaand(p, monkeypatch):  # noqa: F811
    """3.40.1: efter en genstart regnes smagen ud i baggrunden for de profiler, der har brugt guiden for nylig."""
    cl, pid = p
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    monkeypatch.setattr(smag, "indst", lambda: {"metode": "blandet"})
    kald = []
    rigtig = smag.regn
    monkeypatch.setattr(smag, "regn", lambda *a, **k: kald.append(1) or rigtig(*a, **k))
    forside._C.clear()
    kunder.run("DELETE FROM b_liste")
    assert forside.varm_op(pause=0) == 0 and not kald                                  # ingen har brugt guiden: intet at regne
    from app.buddy import guide
    assert guide.ny_liste(JESPER, "smag", [("movie", 1)], pid=pid)                     # profilen har åbnet forsiden – det giver en målelinje
    assert kunder.rows("SELECT 1 FROM b_liste WHERE pid=?", (pid,))
    forside._C.clear()
    kald.clear()
    lister = kunder.one("SELECT COUNT(*) n FROM b_liste")["n"]
    assert forside.varm_op(pause=0) == 1 and len(kald) == 1                            # "genstart": smagen regnes ud én gang på forhånd
    assert forside.VARM["forslag"] and forside.VARM["forslag"][0] > 0 and forside.VARM["metode"] == "blandet" and forside.VARM["titler"] > 0
    assert " forslag · måden blandet · " in forside.varm_tal()                         # 3.40.3: loggen viser, hvad der blev regnet
    assert kunder.one("SELECT COUNT(*) n FROM b_liste")["n"] == lister                 # … uden at gemme eller måle noget
    q = selvset.spoergsmaal(JESPER, pid)
    forside._smag(pid, selvset.svar_for(pid), set(q["fravalg"]), q["form"] or "begge")
    assert len(kald) == 1                                                              # forsiden bruger det, der er regnet
    kunder.run("UPDATE b_liste SET at='2026-01-01T00:00:00'")
    forside._C.clear()
    assert forside.varm_op(pause=0) == 0                                               # profiler, der ikke har været der i 14 dage, regnes ikke
    from app import main
    assert main.buddy.VARM_VENT is None


def test_kan_oenskes_skifter_mellem_profilens_titler(p):  # noqa: F811
    """3.40.1: flere kandidater (20 i stedet for 5), og dag for dag skiftes der mellem de titler, ønskerne bygger på."""
    import datetime

    from app.buddy import bud
    cl, pid = p
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    assert (bud.OENSK_ANKRE, bud.OENSK_ANTAL) == (12, 20)
    dag = datetime.date(2026, 12, 6)
    foerste = [bud.dagens(JESPER, pid, dag + datetime.timedelta(days=i))["bud"]["oensk"]["ankre"][0] for i in range(4)]
    assert len(set(foerste)) >= 2                                                      # ikke samme titel bag ønsket fire dage i træk


def test_punkterne_huskes_og_giver_det_samme():
    """3.40.3: punkterne bygges ikke forfra for hvert par af titler – og resultatet er det samme som før."""
    from app.buddy import katalog, motor
    motor._PK.clear()
    a = motor._punkter()
    assert motor._punkter() is a and motor._gruppe_idx() is motor._gruppe_idx()
    frisk = [(p["key"], p["navn"], motor._FLYT.get(p["key"], p["gruppe"])) for p in katalog.PUNKTER
             if p["key"] not in motor._IKKE and motor._FLYT.get(p["key"], p["gruppe"]) in dict(motor.GRUPPER)]
    assert a == frisk
    assert motor._gruppe_idx() == [(g, [i for i, (_, _, pg) in enumerate(a) if pg == g]) for g, _ in motor.GRUPPER]
