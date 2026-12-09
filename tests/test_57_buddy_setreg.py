"""3.38.0: set-registeret, trin S1 – hvad en profil har set, adskilt fra smagen. Tautulli er efterlignet; alt er opdigtet."""
import datetime

import pytest

from app import main
from app.buddy import bud, motor, setreg, smag
from test_53_buddy_smag import H, JESPER, c  # noqa: F401
from test_56_buddy_bud import DAG, _bedoem, _kat, _svar, p  # noqa: F401

T0 = int(datetime.datetime(2026, 11, 1, 20, 0).timestamp())


def _film(rk, pct, dage=0, sek=3600):
    return {"media_type": "movie", "rating_key": rk, "full_title": "Film %s" % rk, "date": T0 + dage * 86400, "percent_complete": pct, "play_duration": sek}


def _afsnit(serie, rk, pct, dage=0, sek=1500):
    return {"media_type": "episode", "rating_key": rk, "grandparent_rating_key": serie, "grandparent_title": "Serie %s" % serie, "date": T0 + dage * 86400, "percent_complete": pct, "play_duration": sek}


@pytest.fixture()
def t(p, monkeypatch):  # noqa: F811
    cl, pid = p
    hist = {"rows": [], "kald": []}

    def tautulli(cmd, **kw):
        hist["kald"].append(kw)
        return {"data": hist["rows"][kw.get("start", 0):kw.get("start", 0) + kw["length"]]}
    monkeypatch.setitem(setreg.D, "tautulli", tautulli)
    monkeypatch.setitem(setreg.D, "tautulli_enabled", lambda: True)
    monkeypatch.setitem(setreg.D, "rk_tmdb", lambda rk, kind, title: int(rk) if int(rk) < 90000 else None)
    main.kunder.run("DELETE FROM b_afspillet")
    main.kunder.run("DELETE FROM b_afspillet_konto")
    return cl, pid, hist


def test_hvornaar_en_afspilning_taeller(t):
    cl, pid, hist = t
    hist["rows"] = [_film(4, 92), _film(5, 49, 0, 600), _film(5, 30, 1, 600), _film(6, 50), _film(99999, 100),
                    _afsnit(700, 1, 95), _afsnit(700, 2, 60, 1),          # to afsnit: tæller
                    _afsnit(701, 3, 95),                                   # ét afsnit på 25 min.: tæller ikke
                    _afsnit(702, 4, 40, 0, 1500), _afsnit(702, 5, 45, 1, 1500),   # ingen afsnit på 50 %, 50 min. i alt: tæller IKKE længere (3.39.0)
                    _film(8, 30, 0, 3000),                                 # lang film: 30 %, men 50 min.: tæller (3.39.0)
                    {"media_type": "track", "rating_key": 1, "date": T0, "percent_complete": 100}]
    s = setreg.hent(JESPER)
    assert (s["afspilninger"], s["titler"], s["fejl"], s["fra"][:10]) == (11, 7, "", "2026-11-01")
    main.kunder.run("DELETE FROM b_profile WHERE plex_user_id=? AND id<>?", (JESPER, pid))
    c.post if False else None
    cl.post("/api/konto/find/profil", json={"uid": JESPER, "hvad": "opret", "navn": "Anden"}, headers=H)      # to profiler: kontoens historik er "Set på kontoen"
    T = setreg.tilstande(JESPER, pid)
    assert {k for k, v in T.items() if v["t"] == "konto"} == {("movie", 4), ("movie", 6), ("movie", 8), ("tv", 700)}
    assert all(v["kilde"] == "kontoens historik" and v["at"] for v in T.values())
    assert setreg.spring_over(JESPER, 0) == {("movie", 4), ("movie", 6), ("movie", 8), ("tv", 700)}            # "Hele familien"


def test_profilens_svar_gaar_forud_men_efter_tid(t):
    cl, pid, hist = t
    cl.post("/api/konto/find/profil", json={"uid": JESPER, "hvad": "opret", "navn": "Anden"}, headers=H)
    hist["rows"] = [_film(4, 92), _film(5, 92), _film(6, 92, 60)]
    setreg.hent(JESPER)
    main.kunder.run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, at) VALUES (?,?,?,?,?,?)", (pid, JESPER, "movie", 4, "ikke_set", "2026-12-01T10:00:00"))   # efter afspilningen
    main.kunder.run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, at) VALUES (?,?,?,?,?,?)", (pid, JESPER, "movie", 6, "ikke_set", "2026-12-01T10:00:00"))   # FØR en nyere afspilning
    main.kunder.run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, at) VALUES (?,?,?,?,?,?)", (pid, JESPER, "movie", 7, "elsker", "2026-12-01T10:00:00"))
    main.kunder.run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, at) VALUES (?,?,?,?,?,?)", (pid, JESPER, "movie", 8, "ved_ikke", "2026-12-01T10:00:00"))
    T = setreg.tilstande(JESPER, pid)
    assert T[("movie", 4)]["t"] == "ikke" and T[("movie", 5)]["t"] == "konto" and T[("movie", 7)] == {"t": "mig", "kilde": "bedømt", "at": "2026-12-01T10:00:00"}
    assert T[("movie", 6)]["t"] == "konto" and T[("movie", 6)]["kilde"] == "afspillet efter Ikke set" and ("movie", 8) not in T
    assert setreg.spring_over(JESPER, pid) == {("movie", 5), ("movie", 6), ("movie", 7)}
    o = setreg.oversigt(JESPER, pid)
    assert o["tal"] == {"mig": 1, "ikke": 1, "konto": 2} and o["profiler"] == 2 and o["konto"]["titler"] == 3


def test_konti_med_en_profil_og_hele_historikken_i_sider(t, monkeypatch):
    cl, pid, hist = t
    monkeypatch.setattr(setreg, "SIDE", 2)
    hist["rows"] = [_film(4, 92), _film(5, 92), _film(6, 92), _film(7, 92), _film(8, 92)]
    setreg.hent(JESPER)
    assert [k["start"] for k in hist["kald"]] == [0, 2, 4] and setreg.status(JESPER)["titler"] == 5       # der bladres, til historikken er slut
    T = setreg.tilstande(JESPER, pid)
    assert all(v == {"t": "mig", "kilde": "eneste profil", "at": v["at"]} for v in T.values()) and len(T) == 5
    # Tautulli nede: det, der ligger, bliver liggende
    monkeypatch.setitem(setreg.D, "tautulli", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("nede")))
    s = setreg.hent(JESPER)
    assert s["fejl"] == "RuntimeError" and s["titler"] == 5 and len(setreg.tilstande(JESPER, pid)) == 5
    # frisk(): hentes kun, når det er gammelt
    kald = []
    monkeypatch.setattr(setreg, "hent", lambda uid: kald.append(uid) or setreg.status(uid))
    setreg.frisk(JESPER)
    main.kunder.run("UPDATE b_afspillet_konto SET at='2020-01-01T00:00:00' WHERE uid=?", (JESPER,))
    setreg.frisk(JESPER)
    assert kald == [JESPER]


def test_de_tre_bud_springer_det_sete_over_og_smagen_er_uroert(t):
    cl, pid, hist = t
    cl.post("/api/konto/find/profil", json={"uid": JESPER, "hvad": "opret", "navn": "Anden"}, headers=H)
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    foer = bud.forloeb(JESPER, pid, 5, DAG)
    se_foer = [d["bud"]["se"]["tmdb"] for d in foer]
    joker_foer = {x["title"] for x in foer[0]["kandidater"]["joker"]}
    assert "Den gode western" in joker_foer
    hist["rows"] = [_film(se_foer[0], 95), _film(301, 80), _film(9002, 90)]           # kontoen har set dagens Se nu, jokeren og ønsket
    setreg.hent(JESPER)
    efter = bud.forloeb(JESPER, pid, 5, DAG)
    assert se_foer[0] not in [d["bud"]["se"]["tmdb"] for d in efter if d["bud"]["se"]]
    assert "Den gode western" not in {x["title"] for x in efter[0]["kandidater"]["joker"]}
    assert "Ønske fælles" not in {x["title"] for d in efter for x in d["kandidater"]["oensk"]}
    # smagen er den samme: det sete giver ingen smagspoint
    sv = {("movie", 1): "elsker", ("movie", 2): "elsker", ("movie", 3): "kan_lide"}
    a, b = smag.regn(sv, med_alle=True), smag.regn(sv, med_alle=True, spring={("movie", se_foer[0])})
    assert efter[0]["profil"] == foer[0]["profil"] and a["ankre"]["elsker"] == b["ankre"]["elsker"] and ("movie", se_foer[0]) not in b["alle"]
    assert all(a["alle"][k] == v for k, v in b["alle"].items())                         # de øvrige titlers point er uændrede
    # "Ikke set" fra profilen åbner titlen igen
    main.kunder.run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, at) VALUES (?,?,?,?,?,?)", (pid, JESPER, "movie", 301, "ikke_set", "2026-12-05T10:00:00"))
    assert "Den gode western" in {x["title"] for x in bud.dagens(JESPER, pid, DAG)["kandidater"]["joker"]}
    j = cl.get(f"/api/buddy/bud?pid={pid}").json()
    assert j["set"]["tal"]["konto"] == 2 and j["set"]["tal"]["ikke"] == 1 and j["set"]["konto"]["afspilninger"] == 3 and j["regler"]["joker_kendte"] == 1500


def test_jokeren_undgaar_de_mest_kendte(t, monkeypatch):
    cl, pid, hist = t
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    monkeypatch.setattr(bud, "JOKER_FRA", 1)
    main.kunder.run("UPDATE b_title SET facts=json_set(facts, '$.stemmer', 999999) WHERE tmdb=301")           # den mest kendte i hele biblioteket
    motor._C["stempel"] = None
    assert "Den gode western" not in {x["title"] for x in bud.dagens(JESPER, pid, DAG)["kandidater"]["joker"]}
    js = open("app/static/js/buddy.js", encoding="utf-8").read()
    for x in ("Set-registeret:", "Hent historikken igen", "&hent=1"):
        assert x in js, x
