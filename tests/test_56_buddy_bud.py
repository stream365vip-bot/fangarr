"""3.37.0: dine tre bud, trin 1 – valget af Se nu, Kan ønskes og Jokeren uden AI. Alle titler og profiler er opdigtede."""
import datetime
import json

import pytest

from app import main
from app.buddy import bud, motor, smag
from test_53_buddy_smag import ACTION, H, JESPER, KOMEDIE, KRIMI, _kat, c  # noqa: F401

DAG = datetime.date(2026, 12, 6)


def _bedoem(tmdb, score):
    r = main.kunder.one("SELECT facts FROM b_title WHERE kind='movie' AND tmdb=?", (tmdb,))
    f = json.loads(r["facts"])
    f["bedoemmelse"] = score
    main.kunder.run("UPDATE b_title SET facts=? WHERE kind='movie' AND tmdb=?", (json.dumps(f), tmdb))


@pytest.fixture()
def p(c, monkeypatch):  # noqa: F811
    # jokere: westerns med mørk stemning (broen til krimierne) – én god, én for dårligt bedømt, én uden bro, én der er gys (fravalg)
    _kat(301, titel="Den gode western", stemmer=9000, western=1, moerk=1)
    _kat(302, titel="Den sløje western", stemmer=9000, western=1, moerk=1)
    _kat(303, titel="Western uden bro", stemmer=9000, western=1, feelgood=1)
    _kat(304, titel="Gyserwestern", stemmer=9000, western=1, moerk=1, gys=1)
    _kat(305, titel="Musikfilmen", stemmer=8000, musik=1, moerk=1)
    for t, s in ((301, 8.1), (302, 6.0), (303, 8.5), (304, 8.4), (305, 7.6)):
        _bedoem(t, s)
    motor._C["stempel"] = None
    bud._HUSK.clear()
    from app.buddy import profil
    profil._rate.clear()
    pid = c.post("/api/konto/find/profil", json={"uid": JESPER, "hvad": "opret", "navn": "Jesper"}, headers=H).json()["id"]
    oensker = {1: [{"type": "movie", "id": 9001, "title": "Ønske A", "year": "2024", "genres": [80], "pos": 0, "dansk": False},
                   {"type": "movie", "id": 9002, "title": "Ønske fælles", "year": "2023", "genres": [80], "pos": 3, "dansk": False},
                   {"type": "movie", "id": 9003, "title": "Ønske gys", "year": "2023", "genres": [27], "pos": 1, "dansk": True},
                   {"type": "movie", "id": 5, "title": "Ligger i Plex", "year": "2015", "genres": [80], "pos": 2, "dansk": True}],
               2: [{"type": "movie", "id": 9002, "title": "Ønske fælles", "year": "2023", "genres": [80], "pos": 5, "dansk": False},
                   {"type": "movie", "id": 9004, "title": "Ønske med tekster", "year": "2022", "genres": [80], "pos": 9, "dansk": True}]}
    monkeypatch.setattr(bud, "_ligner", lambda kind, tmdb: oensker.get(tmdb, []))
    monkeypatch.setattr(bud, "_pris", lambda kind, tmdb: 2)
    monkeypatch.setattr(bud, "JOKER_FRA", 0)          # det opdigtede bibliotek er for lille til "plads 100–700" (3.38.0)
    return c, pid


def _svar(pid, **svar):
    for tmdb, v in svar.items():
        main.kunder.run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, at) VALUES (?,?,?,?,?,?)", (pid, JESPER, "movie", int(tmdb[1:]), v, "2026-12-06T06:00:00"))


def test_de_tre_roller_for_en_profil_med_smag(p):
    cl, pid = p
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    d = bud.dagens(JESPER, pid, DAG)
    se, oe, jo = d["bud"]["se"], d["bud"]["oensk"], d["bud"]["joker"]
    assert d["tilstand"] == "personlig" and se["title"].startswith("Krimi") and se["point"] >= bud.SE_MIN and se["linje"] == "Minder om " + se["via"]
    assert se["tmdb"] not in (1, 2, 3)
    # Kan ønskes: titlen, der går igen for to af profilens titler, vinder; den i Plex er ikke et ønske
    assert oe["title"] == "Ønske fælles" and oe["ankre"] == ["Krimi 1", "Krimi 2"] and oe["linje"] == "Fordi du kunne lide Krimi 1 og Krimi 2" and oe["pris"] == 2
    assert "Ligger i Plex" not in [x["title"] for x in d["kandidater"]["oensk"]]
    # Jokeren: en anden hovedgenre med et træk, profilen kan lide – og kun de godt bedømte
    assert d["profil"]["hovedgenrer"] == ["krimi"] and "moerk" in d["profil"]["kan_lide"]
    kand = [x["title"] for x in d["kandidater"]["joker"]]
    assert "Den sløje western" not in kand and "Western uden bro" not in kand and set(kand) == {"Den gode western", "Gyserwestern", "Musikfilmen"}
    assert jo["title"] in kand and jo["point"] < bud.JOKER_MAX and jo["linje"].startswith("Noget andet, end du plejer (") and "mørk stemning" in jo["linje"]
    assert not any(ch.isdigit() for ch in jo["linje"] + oe["linje"].replace("Krimi 1", "").replace("Krimi 2", ""))      # ingen tal i det, kunden skal læse


def test_fravalg_gaelder_alle_tre_roller(p):
    cl, pid = p
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    from app.buddy import selvset
    selvset.gem_spoergsmaal(JESPER, pid, ["gys"], "begge")
    f = bud.forloeb(JESPER, pid, 7, DAG)
    assert "Gyserwestern" not in [x["title"] for x in f[0]["kandidater"]["joker"]]
    assert "Ønske gys" not in [x["title"] for d in f for x in d["kandidater"]["oensk"]]
    selvset.gem_spoergsmaal(JESPER, pid, [], "begge")
    assert "Ønske gys" in [x["title"] for x in bud.dagens(JESPER, pid, DAG)["kandidater"]["oensk"]]                  # … og danske tekster løfter den op
    assert [x["title"] for x in bud.dagens(JESPER, pid, DAG)["kandidater"]["oensk"]][:2] == ["Ønske fælles", "Ønske gys"]


def test_buddene_skifter_og_gentages_ikke_inden_for_14_dage(p):
    cl, pid = p
    _svar(pid, m1="elsker", m101="elsker", m201="kan_lide")
    f = bud.forloeb(JESPER, pid, 7, DAG)
    viste = [(r, d["bud"][r]["title"]) for d in f for r in ("se", "oensk", "joker") if d["bud"][r]]
    titler = [t for _, t in viste]
    assert len(titler) == len(set(titler))                                             # ingen titel to gange på en uge – uanset rolle
    se = [d["bud"]["se"] for d in f]
    assert all(se) and len({x["via"] for x in se[:3]}) == 3                            # dag for dag skifter også, hvilken af profilens titler der driver buddet
    assert bud.dagens(JESPER, pid, DAG) == bud.dagens(JESPER, pid, DAG)                # samme dag: samme bud
    igen = bud.dagens(JESPER, pid, DAG + datetime.timedelta(days=20), [(DAG, ("movie", f[0]["bud"]["se"]["tmdb"]))])
    assert igen["bud"]["se"]                                                           # efter 14 dage må en titel komme igen
    tom = [d["bud"]["oensk"] for d in f]
    assert tom[0] and not all(tom)                                                     # hellere et tomt bud end en gentagelse


def test_for_faa_svar_giver_generelle_favoritter(p):
    cl, pid = p
    for t in (4, 104, 204):
        _bedoem(t, 8.0)
    main.kunder.run("UPDATE b_title SET facts=json_set(facts, '$.stemmer', 50000) WHERE tmdb IN (4, 104, 204)")
    motor._C["stempel"] = None
    _svar(pid, m1="elsker")
    d = bud.dagens(JESPER, pid, DAG)
    assert d["tilstand"] == "favoritter" and d["bud"]["se"]["linje"] == "En af de mest elskede titler på Stream365." and d["bud"]["se"]["tmdb"] != 1
    assert d["bud"]["joker"] and d["bud"]["joker"]["tmdb"] != d["bud"]["se"]["tmdb"] and d["bud"]["oensk"]["title"].startswith("Ønske")     # ét positivt svar er nok til Kan ønskes
    assert [x["title"] for x in d["kandidater"]["oensk"]] == ["Ønske gys", "Ønske A", "Ønske fælles"]                                 # danske tekster først, ellers TMDB's rækkefølge
    fam = bud.dagens(JESPER, 0, DAG)
    assert fam["tilstand"] == "favoritter" and fam["bud"]["se"] and fam["bud"]["oensk"] is None                                       # "Hele familien": ingen ønsker


def test_fanen_i_fangarr(p):
    cl, pid = p
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    j = cl.get(f"/api/buddy/bud?pid={pid}").json()
    assert [r["navn"] for r in j["roller"]] == ["Se nu", "Kan ønskes", "Jokeren"] and len(j["dage"]) == 7 and j["regler"]["igen_dage"] == 14
    assert cl.get("/api/buddy/bud?pid=99999").json() == {"fejl": "Profilen findes ikke."} and cl.get("/api/buddy/bud").json() == {"fejl": "Vælg en profil."}
    assert main.kunder.rows("SELECT * FROM b_bud") == []                                              # Fangarrs visning gemmer intet – kun guiden gør (3.39.0)
    js = open("app/static/js/buddy.js", encoding="utf-8").read()
    for x in ("async function buBud(pid, hent)", "function buBudKopi()", "Dine tre bud", "vises ikke i guiden endnu", "/api/buddy/bud?pid="):
        assert x in js, x
