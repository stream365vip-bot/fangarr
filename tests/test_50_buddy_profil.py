"""3.25.0, trin C1a: profiler og "Hvem ser?". Alle konti og navne er opdigtede."""
import pathlib
import shutil
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from app import kob, main
from app.buddy import guide, mere, motor, profil

TOKEN = "t" * 40
H = {"X-Nyt-Token": TOKEN}
JESPER, NABO, KUNDE = 9001, 9003, 9002


@pytest.fixture()
def c(monkeypatch):
    with TestClient(main.app) as cl:
        for t in ("b_profile", "b_liste", "b_haendelse", "b_title", "b_plakat"):
            main.kunder.run(f"DELETE FROM {t}")
        for k in ("buddy_motor", "buddy_guide", "buddy_mere"):
            main.kv_set(k, "{}")
        motor._C["stempel"] = None
        mere._C.update(stempel=None, svar={})
        profil._rate.clear()
        monkeypatch.setattr(kob, "TOKEN", TOKEN)
        guide.gem({"konti": {str(JESPER): {"on": True, "test": True, "navn": "Jesper"}, str(NABO): {"on": True, "test": False, "navn": "Nabo"}}})
        yield cl


def _p(c, uid=JESPER, **b):
    return c.post("/api/konto/find/profil", json={"uid": uid, **b}, headers=H).json()


def test_en_konto_uden_buddy_har_ingen_profiler(c):
    assert _p(c, KUNDE) == {"on": False} and _p(c, KUNDE, hvad="opret", navn="Ida") == {"on": False}
    assert main.kunder.rows("SELECT COUNT(*) n FROM b_profile")[0]["n"] == 0
    assert c.post("/api/konto/find/profil", json={"uid": JESPER}).status_code == 404                # uden guidens nøgle
    guide.gem({"slukket": True})
    assert _p(c) == {"on": False}                                                                     # nødbremsen


def test_hvem_ser_foerste_gang_og_opret_profil(c):
    d = _p(c)
    assert d["on"] is True and d["test"] is True and d["profiler"] == [] and d["max"] == 5 and d["husk_dage"] == 30
    assert d["faelles"] == {"id": 0, "navn": "Hele familien", "faelles": True} and "fejl" not in d
    d = _p(c, hvad="opret", navn="  Jesper  ")
    assert d["profiler"] == [{"id": d["id"], "navn": "Jesper", "master": True, "farve": "", "oensk": 1, "koeb": True, "loft": None, "kode": False}] and "fejl" not in d       # den første er master
    d2 = _p(c, hvad="opret", navn="Sigi")
    assert [(p["navn"], p["master"]) for p in d2["profiler"]] == [("Jesper", True), ("Sigi", False)]
    r = main.kunder.rows("SELECT type, status, plex_user_id FROM b_profile WHERE id=?", (d2["id"],))[0]
    assert (r["type"], r["status"], r["plex_user_id"]) == ("voksen", "aktiv", JESPER)                   # kun voksne i første udgave


def test_navne_renses_og_skal_vaere_forskellige(c):
    assert _p(c, hvad="opret", navn="")["fejl"] == "Skriv et navn med bogstaver eller tal."
    assert _p(c, hvad="opret", navn="<script>")["profiler"][0]["navn"] == "script"                       # tegn, der ikke hører til i et navn, fjernes
    assert _p(c, hvad="opret", navn="SCRIPT")["fejl"] == "Der er allerede en profil med det navn."
    assert _p(c, hvad="opret", navn="hele familien")["fejl"] == "Der er allerede en profil med det navn."
    assert _p(c, hvad="opret", navn="Anne-Marie Østergaard Jensen den Anden")["profiler"][-1]["navn"] == "Anne-Marie Østergaar"       # højst 20 tegn
    assert profil.rens_navn("  Bo \n  Åge ") == "Bo Åge" and profil.rens_navn("!!!") == "" and profil.rens_navn(None) == ""


def test_hoejst_fem_profiler(c):
    for n in ("A1", "B2", "C3", "D4", "E5"):
        assert "fejl" not in _p(c, hvad="opret", navn=n)
    d = _p(c, hvad="opret", navn="F6")
    assert d["fejl"] == "Der kan højst være 5 profiler på en konto." and len(d["profiler"]) == 5


def test_omdoeb_og_slet_og_ny_master(c):
    a = _p(c, hvad="opret", navn="Jesper")["id"]
    b = _p(c, hvad="opret", navn="Sigi")["id"]
    assert _p(c, hvad="omdoeb", pid=b, navn="Jesper")["fejl"] == "Der er allerede en profil med det navn."
    assert _p(c, hvad="omdoeb", pid=b, navn="Sigrid")["profiler"][1]["navn"] == "Sigrid"
    assert _p(c, hvad="omdoeb", pid=0, navn="Os")["fejl"] == "Profilen findes ikke."                    # Hele familien kan ikke omdøbes eller slettes
    assert _p(c, hvad="slet", pid=0)["fejl"] == "Profilen findes ikke."
    d = _p(c, hvad="slet", pid=a)
    assert d["profiler"] == [{"id": b, "navn": "Sigrid", "master": True, "farve": "", "oensk": 1, "koeb": True, "loft": None, "kode": False}]                                # den tilbageværende bliver master
    assert _p(c, hvad="slet", pid=a)["fejl"] == "Profilen findes ikke."
    assert "fejl" not in _p(c, hvad="opret", navn="Jesper")                                               # navnet er frit igen


def test_en_konto_kan_aldrig_roere_en_anden_kontos_profil(c):
    mit = _p(c, hvad="opret", navn="Jesper")["id"]
    assert _p(c, NABO)["profiler"] == []                                                                 # naboen ser ikke min profil
    assert _p(c, NABO, hvad="omdoeb", pid=mit, navn="Hacket")["fejl"] == "Profilen findes ikke."
    assert _p(c, NABO, hvad="slet", pid=mit)["fejl"] == "Profilen findes ikke."
    assert _p(c)["profiler"] == [{"id": mit, "navn": "Jesper", "master": True, "farve": "", "oensk": 1, "koeb": True, "loft": None, "kode": False}]
    assert profil.findes(JESPER, mit) and not profil.findes(NABO, mit) and profil.findes(NABO, 0) and not profil.findes(KUNDE, 0)
    assert profil.gyldig_pid(NABO, mit) is None and profil.gyldig_pid(JESPER, str(mit)) == mit and profil.gyldig_pid(JESPER, "x") is None
    assert profil.gyldig_pid(JESPER, None) is None and profil.gyldig_pid(JESPER, 0) == 0


def test_for_mange_aendringer_bremses(c):
    for i in range(30):
        _p(c, hvad="omdoeb", pid=999, navn="x")
    assert _p(c, hvad="opret", navn="Jesper")["fejl"] == "Vent lidt, og prøv igen."
    assert "fejl" not in _p(c) and "fejl" not in _p(c, NABO, hvad="opret", navn="Nabo")                  # at se listen bremses ikke; andre konti heller ikke


def test_maalingen_faar_profilen_med(c, monkeypatch):
    monkeypatch.setitem(mere.D, "tmdb", lambda path, **p: {"posterPath": ""})
    monkeypatch.setitem(mere.D, "set_af", lambda uid: set())
    mit = _p(c, hvad="opret", navn="Jesper")["id"]
    fremmed = _p(c, NABO, hvad="opret", navn="Nabo")["id"]
    assert guide.ny_liste(JESPER, "mere", [("movie", 1)], pid=mit) > 0
    assert main.kunder.rows("SELECT pid FROM b_liste ORDER BY id DESC LIMIT 1")[0]["pid"] == mit
    kald = []
    monkeypatch.setattr(mere, "for_guiden", lambda uid, kind, tmdb, pid=None: kald.append(pid) or {"on": True})
    for pid in (mit, 0, fremmed, "abc", None):
        c.post("/api/konto/find/buddy", json={"uid": JESPER, "type": "movie", "id": 1, "pid": pid}, headers=H)
    assert kald == [mit, 0, None, None, None]                                                            # en fremmed eller ulæselig profil tæller som ukendt


def test_fangarr_viser_profilerne_og_kan_starte_forfra(c):
    _p(c, hvad="opret", navn="Jesper"), _p(c, hvad="opret", navn="Sigi")
    n = _p(c, NABO, hvad="opret", navn="Nabo")["id"]
    g = c.get("/api/buddy/guide").json()
    assert [p["navn"] for p in g["profiler"][str(JESPER)]] == ["Jesper", "Sigi"] and g["profil_max"] == 5
    assert c.post("/api/buddy/guide/forfra", json={"uid": NABO}).status_code == 400                      # kun konti med testværktøjer
    d = c.post("/api/buddy/guide/forfra", json={"uid": JESPER}).json()
    assert d["slettet"] == 2 and str(JESPER) not in d["profiler"] and d["profiler"][str(NABO)][0]["id"] == n
    assert d["konti"][str(JESPER)]["forfra"] and d["konti"][str(JESPER)]["on"] is True
    assert _p(c)["profiler"] == [] and _p(c)["forfra"] == d["konti"][str(JESPER)]["forfra"] and _p(c, NABO)["forfra"] == ""
    g2 = c.post("/api/buddy/guide", json={"konti": {str(JESPER): {"on": True, "test": False, "navn": "Jesper"}}}).json()
    assert g2["konti"][str(JESPER)]["forfra"] == d["konti"][str(JESPER)]["forfra"]                       # stemplet overlever, at fluebenene ændres


def test_guiden_har_hvem_ser(tmp_path):
    p = pathlib.Path(__file__).resolve().parent.parent / "nyt-login"
    if str(p) not in sys.path:
        sys.path.append(str(p))
    import buddy_js
    import find_js
    s = buddy_js.BUDDY_JS
    for x in ("Hvem ser?", "Hele familien", "Ny profil", "Ret profiler", "kun laves profiler til voksne", "så får du forslag, der passer til dig", '"/api/find/profil"', "localStorage",
              "data-a='slet2'", "Det kan ikke fortrydes"):
        assert x in s, x
    assert "konto-deling" not in s.lower() and "Seerr" not in s and "helt i orden" not in s          # Jesper 5. dec.: vi giver ikke lov – kunden ved det godt
    app = (p / "app.py").read_text(encoding="utf-8")
    assert "from buddy_js import BUDDY_JS" in app and '"profil": 420' in app and '/api/buddy.js?v=%s" defer' in app and '"pid", "navn", "svar", "fravalg", "form", "rolle", "sete", "ikke", "spring", "at", "tekst", "chat", "hele") + ("adm", "kode", "ny", "oensk", "koeb", "loft", "farve")' in app
    assert "buddy_js.py" in (p / "Dockerfile").read_text(encoding="utf-8")                               # ellers mangler filen i guidens container
    assert "pid:bPid()" in find_js.FIND_JS
    for x in ("data-s365-konto", "Du ser som", "Skift profil", "window.S365Profil.widget=widget"):          # 3.25.1: profilen og Min konto er én knap
        assert x in s, x
    assert "data-profil-slot" in app and "S365Profil.widget" in app
    assert 'pf.pid===0?""' in find_js.FIND_JS and 'addEventListener("s365profil",paintGreet)' in find_js.FIND_JS      # hilsenen bruger profilens navn
    js = open("app/static/js/buddy.js", encoding="utf-8").read()
    assert "buGuideForfra" in js and "Start forfra" in js and "Det kan ikke fortrydes" in js
    if shutil.which("node"):
        f = tmp_path / "b.js"
        f.write_text(s)
        assert subprocess.run(["node", "--check", str(f)]).returncode == 0
