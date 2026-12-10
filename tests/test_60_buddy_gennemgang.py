"""3.41.0: Buddy trin S3 – gennemgangen "Hvad har du selv set?". Tautulli er efterlignet; alt er opdigtet."""
import pathlib
import sys

from app import main
from app.buddy import bud, forside, gennemgang, motor, selvset, setreg, smag
from test_53_buddy_smag import H, JESPER, c  # noqa: F401
from test_56_buddy_bud import DAG, _svar, p  # noqa: F401
from test_57_buddy_setreg import _afsnit, _film, t  # noqa: F401

ANDEN = 424242


def _klar(t, antal_film=6):  # noqa: F811
    """To profiler på kontoen og en historik med film, der ligger i kataloget – så står de som "Set på kontoen"."""
    cl, pid, hist = t
    cl.post("/api/konto/find/profil", json={"uid": JESPER, "hvad": "opret", "navn": "Anden"}, headers=H)
    T = motor.titler()
    film = sorted(m for k, m in T if k == "movie")[:antal_film]
    hist["rows"] = [_film(m, 95, dage=i) for i, m in enumerate(film)] + [_film(99999, 100), _film(88001, 95)]      # de to sidste: ukendt titel · ikke i kataloget
    setreg.hent(JESPER)
    return cl, pid, film


def test_holdet_er_kontoens_sete_titler_i_plex(t):  # noqa: F811
    cl, pid, film = _klar(t)
    j = gennemgang.for_guiden(JESPER, pid)
    assert j["on"] and j["i_alt"] == len(film) and j["rest"] == 0 and len(j["titler"]) == len(film)
    assert {x["id"] for x in j["titler"]} == set(film) and all(x["type"] == "movie" and x["title"] and x["set"] for x in j["titler"])
    assert [x["id"] for x in j["titler"]] == sorted(film, reverse=True)            # uden smag: nyeste afspilning først
    assert not any(k in x for x in j["titler"] for k in ("point", "pct", "minutter"))
    assert gennemgang.antal(JESPER, pid) == len(film) and bud.for_guiden(JESPER, pid, dag=DAG)["gen"] == len(film)
    # "Hele familien", en profil fra en anden konto og en konto uden Buddy får intet
    assert gennemgang.for_guiden(JESPER, 0)["titler"] == [] and gennemgang.antal(JESPER, 0) == 0
    assert gennemgang.for_guiden(JESPER, pid + 999)["titler"] == [] and gennemgang.for_guiden(ANDEN, pid) == {"on": False}
    # gennem guidens vej – og ikke uden guidens nøgle
    g = cl.post("/api/konto/find/gennemgang", json={"uid": JESPER, "pid": pid}, headers=H).json()
    assert g["i_alt"] == len(film)
    assert cl.post("/api/konto/find/gennemgang", json={"uid": JESPER, "pid": pid}).status_code in (401, 403, 404)


def test_med_smag_kommer_det_buddy_ville_foreslaa_foerst(t, monkeypatch):  # noqa: F811
    cl, pid, film = _klar(t)
    alle = {("movie", film[0]): (91.0, "X"), ("movie", film[2]): (75.0, "X")}
    monkeypatch.setattr(forside, "_smag", lambda *a, **k: ([], alle))
    ids = [x["id"] for x in gennemgang.for_guiden(JESPER, pid)["titler"]]
    assert ids[:2] == [film[0], film[2]] and ids[2:] == sorted(set(film) - {film[0], film[2]}, reverse=True)      # resten: nyeste først


def test_gem_et_hold_og_fortryd(t):  # noqa: F811
    cl, pid, film = _klar(t)
    foer_smag = selvset.smag(pid)
    sete, ikke = ["movie:%d" % film[0], "movie:%d" % film[1]], ["movie:%d" % m for m in film[2:5]]
    j = cl.post("/api/konto/find/gennemgang", json={"uid": JESPER, "pid": pid, "hvad": "svar", "sete": sete + ["movie:987654", "tv:1", "sludder"], "ikke": ikke + sete}, headers=H).json()
    assert j["gemt"]["sete"] == 2 and j["gemt"]["ikke"] == 3 and j["gemt"]["at"]                       # ukendte titler og dubletter tæller ikke med
    assert [x["id"] for x in j["titler"]] == [film[5]] and j["i_alt"] == 1                            # kun den, der ikke blev svaret på, er tilbage
    T = setreg.tilstande(JESPER, pid)
    assert T[("movie", film[0])]["t"] == "mig" and T[("movie", film[2])]["t"] == "ikke" and T[("movie", film[5])]["t"] == "konto"
    assert selvset.smag(pid) == foer_smag                                                            # aldrig smag
    sp = setreg.spring_over(JESPER, pid)
    assert ("movie", film[0]) in sp and ("movie", film[2]) not in sp                                  # "Ikke set" må foreslås igen
    rk = main.kunder.rows("SELECT svar, kilde, at FROM b_set WHERE pid=? AND kilde='gennemgang'", (pid,))
    assert sorted(r["svar"] for r in rk) == ["ikke_set"] * 3 + ["set"] * 2 and len({r["at"] for r in rk}) == 1
    assert gennemgang.tal(JESPER, pid) == {"sete": 2, "ikke": 3, "tilbage": 1}
    # den anden profil på kontoen er ikke berørt
    anden = next(r["id"] for r in main.kunder.rows("SELECT id FROM b_profile WHERE plex_user_id=? AND id<>?", (JESPER, pid)))
    assert gennemgang.antal(JESPER, anden) == len(film)
    # fortryd: hele holdet er tilbage som "Set på kontoen" – og kun det hold
    f = cl.post("/api/konto/find/gennemgang", json={"uid": JESPER, "pid": pid, "hvad": "fortryd", "at": j["gemt"]["at"]}, headers=H).json()
    assert f["fortrudt"] == 5 and f["i_alt"] == len(film) and gennemgang.tal(JESPER, pid)["sete"] == 0
    assert cl.post("/api/konto/find/gennemgang", json={"uid": JESPER, "pid": pid, "hvad": "fortryd", "at": "2020-01-01T00:00:00"}, headers=H).json()["fortrudt"] == 0


def test_spring_over_aendrer_intet_og_en_bedoemmelse_roeres_ikke(t):  # noqa: F811
    cl, pid, film = _klar(t)
    foer = main.kunder.rows("SELECT * FROM b_set ORDER BY pid, kind, tmdb")
    j = gennemgang.for_guiden(JESPER, pid, spring=["movie:%d" % m for m in film[:4]])
    assert {x["id"] for x in j["titler"]} == set(film[4:]) and j["i_alt"] == 2
    assert main.kunder.rows("SELECT * FROM b_set ORDER BY pid, kind, tmdb") == foer
    # en titel, profilen selv har bedømt, er ikke "Set på kontoen" – den kan ikke ændres herfra
    main.kunder.run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, at) VALUES (?,?,?,?,?,?)", (pid, JESPER, "movie", film[0], "elsker", "2026-12-09T10:00:00"))
    assert film[0] not in {x["id"] for x in gennemgang.for_guiden(JESPER, pid)["titler"]}
    gennemgang.for_guiden(JESPER, pid, "svar", sete=[], ikke=["movie:%d" % film[0]])
    assert selvset.svar_for(pid)[("movie", film[0])] == "elsker"
    # mange hold: højst 20 pr. side, og resten tælles
    assert gennemgang.ANTAL == 20 and smag is not None


def test_alene_paa_kontoen_har_intet_at_gaa_igennem(t):  # noqa: F811
    cl, pid, hist = t
    main.kunder.run("DELETE FROM b_profile WHERE plex_user_id=? AND id<>?", (JESPER, pid))
    hist["rows"] = [_film(sorted(m for k, m in motor.titler() if k == "movie")[0], 95)]
    setreg.hent(JESPER)
    assert gennemgang.antal(JESPER, pid) == 0 and gennemgang.for_guiden(JESPER, pid)["titler"] == []      # hele historikken er allerede profilens


def test_guiden_har_gennemgangen():
    nyt = pathlib.Path(__file__).resolve().parents[1] / "nyt-login"
    sys.path.insert(0, str(nyt))
    try:
        import buddy_js
        import find_js
        b, f = buddy_js.BUDDY_JS, find_js.FIND_JS
    finally:
        sys.path.remove(str(nyt))
    for x in ("Hvad har du selv set?", "resten har jeg ikke set", "Spring over", "Fortryd", "/api/find/gennemgang", "window.S365Profil.gennemgang=genAaben", "aria-pressed"):
        assert x in b, x
    assert "Gå dem igennem" in f and 'a==="gen"' in f
    app = (nyt / "app.py").read_text(encoding="utf-8")
    assert '"gennemgang": 6000' in app and '"sete", "ikke", "spring", "at", "tekst", "chat", "hele")' in app
