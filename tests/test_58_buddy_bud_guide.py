"""3.39.0: Buddy trin S2 – dine tre bud i guiden: buddene gemmes pr. profil og dag, "Har set den" lader et nyt glide ind, og det seneste tryk kan fortrydes.
Alle titler og profiler er opdigtede."""
import pathlib
import sys

from app import main
from app.buddy import bud, forside, selvset, setreg, smag
from test_53_buddy_smag import H, JESPER, KRIMI, _kat, c  # noqa: F401
from test_56_buddy_bud import DAG, _bedoem, _svar, p  # noqa: F401

ANDEN = 424242


def _kort(j, rolle):
    return next((x for x in j["bud"] if x["rolle"] == rolle), None)


def test_buddene_gemmes_og_ligger_fast(p):  # noqa: F811
    cl, pid = p
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    j = bud.for_guiden(JESPER, pid, dag=DAG)
    assert j["on"] and [x["rolle"] for x in j["bud"]] == ["se", "oensk", "joker"] and [x["navn"] for x in j["bud"]] == ["Se nu", "Kan ønskes", "Jokeren"]
    se, oe, jo = j["bud"]
    assert se["type"] == "movie" and se["title"] and se["linje"].startswith("Minder om") and se["kan_set"] and se["liste"]
    assert oe["title"] == "Ønske fælles" and oe["pris"] == 2 and jo["title"] in ("Den gode western", "Gyserwestern") and jo["linje"].startswith("Noget andet, end du plejer (")
    assert not any(k in x for x in j["bud"] for k in ("point", "bedoemmelse", "stemmer", "via"))                 # kunden ser aldrig tal
    # samme bud igen – også efter at profilen har bedømt noget nyt midt på dagen
    _svar(pid, m4="elsker")
    assert bud.for_guiden(JESPER, pid, dag=DAG)["bud"] == j["bud"]
    rk = main.kunder.rows("SELECT rolle, nr, status FROM b_bud WHERE uid=? AND pid=? ORDER BY rolle", (JESPER, pid))
    assert [(r["rolle"], r["nr"], r["status"]) for r in rk] == [("joker", 1, "vist"), ("oensk", 1, "vist"), ("se", 1, "vist")]
    # målingen: hvert bud er sin egen liste med sit eget sted
    assert {r["sted"] for r in main.kunder.rows("SELECT sted FROM b_liste WHERE uid=? AND sted LIKE 'bud_%'", (JESPER,))} == {"bud_se", "bud_oensk", "bud_joker"}
    # gennem guidens vej
    g = cl.post("/api/konto/find/bud", json={"uid": JESPER, "pid": pid}, headers=H).json()
    assert g["on"] and len(g["bud"]) >= 1
    assert cl.post("/api/konto/find/bud", json={"uid": JESPER, "pid": pid}).status_code in (401, 403, 404)          # uden guidens nøgle findes adressen ikke


def test_har_set_den_giver_et_nyt_bud_og_ingen_smag(p):  # noqa: F811
    cl, pid = p
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    j = bud.for_guiden(JESPER, pid, dag=DAG)
    se = _kort(j, "se")
    foer_smag = selvset.smag(pid)
    j2 = bud.for_guiden(JESPER, pid, "set", "se", se["type"], se["id"], dag=DAG)
    ny = _kort(j2, "se")
    assert ny and ny["id"] != se["id"] and _kort(j2, "oensk") == _kort(j, "oensk") and _kort(j2, "joker") == _kort(j, "joker")      # kun den ene rolle skifter
    assert j2["sidst"] == {"rolle": "se", "type": se["type"], "id": se["id"], "title": se["title"], "kan_bedoemmes": True}
    # set-registeret: Set af mig med kilden "har set den" – og smagen er urørt
    T = setreg.tilstande(JESPER, pid)
    assert T[(se["type"], se["id"])]["t"] == "mig" and T[(se["type"], se["id"])]["kilde"] == "har set den"
    assert selvset.smag(pid) == foer_smag and selvset.svar_for(pid)[(se["type"], se["id"])] == "set"
    a = smag.regn(selvset.svar_for(pid), med_alle=True)
    assert (se["type"], se["id"]) not in a["alle"] and a["ankre"]["elsker"] == ["Krimi 1", "Krimi 2"]                                # foreslås ikke – og er ikke et anker
    # bedømmelsen bagefter er frivillig og går gennem den vej, der findes i forvejen
    r = cl.post("/api/konto/find/selvset", json={"uid": JESPER, "pid": pid, "hvad": "svar", "type": se["type"], "id": se["id"], "svar": "kan_lide"}, headers=H).json()
    assert r["ok"] and selvset.svar_for(pid)[(se["type"], se["id"])] == "kan_lide"
    # et ønske, profilen har set, kan ikke bedømmes (det ligger ikke i Plex) – men det forsvinder
    oe = _kort(j2, "oensk")
    j3 = bud.for_guiden(JESPER, pid, "set", "oensk", oe["type"], oe["id"], dag=DAG)
    assert j3["sidst"]["kan_bedoemmes"] is False and (_kort(j3, "oensk") or {}).get("id") != oe["id"]
    assert (oe["type"], oe["id"]) in setreg.spring_over(JESPER, pid)
    # et tryk på et bud, der ikke står der (længere), ændrer intet
    foer = main.kunder.rows("SELECT * FROM b_bud ORDER BY id")
    bud.for_guiden(JESPER, pid, "set", "se", "movie", 999999, dag=DAG)
    bud.for_guiden(JESPER, pid, "set", "findes_ikke", se["type"], se["id"], dag=DAG)
    assert main.kunder.rows("SELECT * FROM b_bud ORDER BY id") == foer


def test_fortryd_laegger_det_hele_tilbage(p):  # noqa: F811
    cl, pid = p
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    j = bud.for_guiden(JESPER, pid, dag=DAG)
    jo = _kort(j, "joker")
    main.kunder.run("INSERT INTO b_set (pid, uid, kind, tmdb, svar, at) VALUES (?,?,?,?,?,?)", (pid, JESPER, "movie", jo["id"], "ikke_set", "2026-12-06T07:00:00"))    # profilen havde sagt Ikke set
    j2 = bud.for_guiden(JESPER, pid, "set", "joker", jo["type"], jo["id"], dag=DAG)
    assert (_kort(j2, "joker") or {}).get("id") != jo["id"] and selvset.svar_for(pid)[("movie", jo["id"])] == "set"
    j3 = bud.for_guiden(JESPER, pid, "fortryd", "joker", jo["type"], jo["id"], dag=DAG)
    assert j3["bud"] == j["bud"] and "sidst" not in j3
    assert selvset.svar_for(pid)[("movie", jo["id"])] == "ikke_set"                                                # det gamle svar står der igen
    assert [(r["nr"], r["status"]) for r in main.kunder.rows("SELECT nr, status FROM b_bud WHERE rolle='joker' AND pid=?", (pid,))] == [(1, "vist")]
    # uden et gammelt svar forsvinder svaret helt – også hvis profilen nåede at bedømme
    se = _kort(j, "se")
    bud.for_guiden(JESPER, pid, "set", "se", se["type"], se["id"], dag=DAG)
    main.kunder.run("UPDATE b_set SET svar='elsker' WHERE pid=? AND tmdb=?", (pid, se["id"]))
    bud.for_guiden(JESPER, pid, "fortryd", "se", se["type"], se["id"], dag=DAG)
    assert ("movie", se["id"]) not in selvset.svar_for(pid) and _kort(bud.for_guiden(JESPER, pid, dag=DAG), "se") == se


def test_loftet_og_tom_plads(p, monkeypatch):  # noqa: F811
    cl, pid = p
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    monkeypatch.setattr(bud, "BUD_SKIFT", 2)
    j = bud.for_guiden(JESPER, pid, dag=DAG)
    joker0 = _kort(j, "joker")
    viste = []
    for _ in range(6):
        se = _kort(j, "se")
        if not se or se.get("tom"):
            break
        viste.append(se["id"])
        j = bud.for_guiden(JESPER, pid, "set", "se", se["type"], se["id"], dag=DAG)
    assert len(viste) == len(set(viste)) and 1 <= len(viste) <= 3                      # det første bud + højst to nye
    tom = _kort(j, "se")
    assert tom and tom["tom"].startswith("Jeg har ikke flere bud her i dag") and "id" not in tom
    assert _kort(j, "joker") == joker0                                                 # de andre roller står urørt
    g = bud.gemt_tal(JESPER, pid)
    assert g["roller"]["se"] == {"vist": len(viste), "set": len(viste)} and g["roller"]["joker"] == {"vist": 1, "set": 0}
    # i morgen: nye bud, og ingen af dem, der blev vist i dag
    import datetime
    j2 = bud.for_guiden(JESPER, pid, dag=DAG + datetime.timedelta(days=1))
    assert all(x.get("id") not in viste and x.get("id") != joker0["id"] for x in j2["bud"])


def test_hele_familien_og_andre_konti(p):  # noqa: F811
    cl, pid = p
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    f = bud.for_guiden(JESPER, 0, dag=DAG)
    assert f["on"] and f["bud"] and all(x["kan_set"] is False for x in f["bud"]) and not _kort(f, "oensk")
    se = _kort(f, "se")
    assert bud.for_guiden(JESPER, 0, "set", "se", se["type"], se["id"], dag=DAG)["bud"] == f["bud"]                # ingen profil at gemme det på
    # en anden konto kan hverken se eller ændre profilens bud
    assert bud.for_guiden(ANDEN, pid, dag=DAG) == {"on": False}
    main.kunder.run("UPDATE settings SET value=json_set(value, '$.konti.%d', json('{\"on\": true}')) WHERE key='buddy_guide'" % ANDEN) if False else None
    j = bud.for_guiden(JESPER, pid, dag=DAG)
    assert bud.for_guiden(JESPER, pid + 999, dag=DAG) == {"on": True, "bud": []}
    assert bud.for_guiden(JESPER, pid, dag=DAG) == j


def test_har_set_den_paa_titelkortet(p):  # noqa: F811
    cl, pid = p
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    b = cl.post("/api/konto/find/buddy", json={"uid": JESPER, "pid": pid, "type": "movie", "id": 5}, headers=H).json()
    assert b["on"] and b["kan_set"] is True and b["set"] == ""
    r = cl.post("/api/konto/find/bud", json={"uid": JESPER, "pid": pid, "hvad": "titel", "type": "movie", "id": 5}, headers=H).json()
    assert r == {"on": True, "ok": True, "set": "mig", "foer": ""}
    assert cl.post("/api/konto/find/buddy", json={"uid": JESPER, "pid": pid, "type": "movie", "id": 5}, headers=H).json()["set"] == "mig"
    # hylderne: titlen er væk, uden at den tæller som smag
    assert ("movie", 5) not in {(x["kind"], x["tmdb"]) for x in smag.regn(selvset.svar_for(pid))["metoder"]["blandet"]}
    r = cl.post("/api/konto/find/bud", json={"uid": JESPER, "pid": pid, "hvad": "titel_fortryd", "type": "movie", "id": 5}, headers=H).json()
    assert r["ok"] and r["set"] == "" and ("movie", 5) not in selvset.svar_for(pid)
    # en bedømt titel ændres ikke af knappen, og fortryd rører den ikke
    r = cl.post("/api/konto/find/bud", json={"uid": JESPER, "pid": pid, "hvad": "titel", "type": "movie", "id": 1}, headers=H).json()
    assert r["ok"] and r["foer"] == "elsker" and selvset.svar_for(pid)[("movie", 1)] == "elsker"
    assert cl.post("/api/konto/find/bud", json={"uid": JESPER, "pid": pid, "hvad": "titel_fortryd", "type": "movie", "id": 1}, headers=H).json()["ok"] is False
    assert selvset.svar_for(pid)[("movie", 1)] == "elsker"
    # kun titler i Plex, og aldrig for "Hele familien"
    assert cl.post("/api/konto/find/bud", json={"uid": JESPER, "pid": pid, "hvad": "titel", "type": "movie", "id": 987654}, headers=H).json()["ok"] is False
    assert cl.post("/api/konto/find/bud", json={"uid": JESPER, "pid": 0, "hvad": "titel", "type": "movie", "id": 5}, headers=H).json()["ok"] is False
    assert "kan_set" not in cl.post("/api/konto/find/buddy", json={"uid": JESPER, "pid": 0, "type": "movie", "id": 5}, headers=H).json()


def test_jokerens_gulv_og_linje(p):  # noqa: F811
    assert bud._gulv({"kind": "movie"}) == 7.3 and bud._gulv({"kind": "tv"}) == 7.8 and (bud.JOKER_KENDTE, bud.BUD_SKIFT) == (1500, 8)
    assert bud._og_traek(["fokus på dialogen", "fokus på personerne"]) == "fokus på dialogen og personerne"
    assert bud._og_traek(["alvor", "fokus på dialogen"]) == "alvor og fokus på dialogen" and bud._og_traek(["alvor"]) == "alvor"
    assert bud._og(["Krimi 1", "Krimi 2"]) == "Krimi 1 og Krimi 2"                      # titler slås aldrig sammen


def test_guiden_viser_buddene():
    nyt = pathlib.Path(__file__).resolve().parents[1] / "nyt-login"
    sys.path.insert(0, str(nyt))
    try:
        import find_js
        s = find_js.FIND_JS
    finally:
        sys.path.remove(str(nyt))
    for x in ("Buddy anbefaler", "Har set den", "Markeret som set", "Hvad syntes du?", "Fortryd", 'api("bud"', "data-a='bs'", "data-a='ts'", "budLoad()"):
        assert x in s, x
    app = (nyt / "app.py").read_text(encoding="utf-8")
    assert '"bud": 300' in app and '"form", "rolle", "sete", "ikke", "spring", "at", "tekst", "chat", "hele")' in app
    assert forside is not None


def test_har_set_den_paa_et_gammelt_bud_gemmes_alligevel(p):  # noqa: F811
    """3.56.0: en side, der har stået åben, viser et bud, der ikke længere er dagens – trykket må ikke være dødt."""
    cl, pid = p
    _svar(pid, m1="elsker", m2="elsker", m3="kan_lide")
    j = bud.for_guiden(JESPER, pid, dag=DAG)
    se = _kort(j, "se")
    ider = {x["id"] for x in j["bud"] if x.get("id")}
    anden = main.kunder.one("SELECT kind, tmdb, title FROM b_title WHERE i_plex=1 AND kind='movie' AND tmdb NOT IN (%s) ORDER BY tmdb LIMIT 1" % ",".join(str(i) for i in ider))
    # titlen var et bud i går – i dag står der et andet
    main.kunder.run("INSERT INTO b_bud (uid, pid, dag, rolle, nr, kind, tmdb, title, status) VALUES (?,?,?,?,?,?,?,?,'vist')",
                    (JESPER, pid, "2000-01-01", "se", 1, anden["kind"], anden["tmdb"], anden["title"]))
    foer = main.kunder.rows("SELECT * FROM b_bud ORDER BY id")
    assert bud.for_guiden(JESPER, pid, "set", "se", "movie", 987654, dag=DAG).get("sidst") is None      # aldrig vist for profilen: intet sker
    j2 = bud.for_guiden(JESPER, pid, "set", "se", anden["kind"], anden["tmdb"], dag=DAG)
    assert j2["sidst"]["uden_fortryd"] and setreg.tilstande(JESPER, pid)[(anden["kind"], anden["tmdb"])]["t"] == "mig"
    assert main.kunder.rows("SELECT * FROM b_bud ORDER BY id") == foer and _kort(j2, "se")["id"] == se["id"]
