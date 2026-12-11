"""Fangarr 3.52.0 – popcorn-maskotten som Buddys figur i guiden: billeder uden login, ét sted for figurer og tider, udseende efter klokken."""
import pathlib
import sys

ROD = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROD / "nyt-login"))


def test_alle_billeder_findes():
    import buddy_figur
    d = buddy_figur.til_guiden_js()
    navne = [n for _, n in buddy_figur.TIDER] + ["jul"]
    assert set(d["av"]) == set(navne) and set(d["stor"]) == set(navne) and set(d["udtryk"]) == set(buddy_figur.UDTRYK)
    for gruppe in ("av", "stor", "udtryk"):
        for url in d[gruppe].values():
            fil = url.split("/buddy/")[1].split("?")[0]
            sti = ROD / "nyt-login" / "buddy" / fil
            assert sti.is_file() and sti.stat().st_size < 40_000, fil
            assert sti.read_bytes()[8:12] == b"WEBP", fil


def test_tiderne_er_sorteret_og_daekker_doegnet():
    import buddy_figur
    t = [h for h, _ in buddy_figur.TIDER]
    assert t == sorted(t) and 0 <= t[0] and t[-1] < 24
    assert set(buddy_figur.JUL_ERSTATTER) <= {n for _, n in buddy_figur.TIDER}


def test_guiden_bruger_figuren_og_ikke_gnisten_for_buddy():
    from find_js import FIND_JS
    assert "__BUDDY_FIG__" not in FIND_JS and "var BF={" in FIND_JS
    assert 'bcIc("gnist"' not in FIND_JS                      # gnisten bruges ikke længere som Buddys tegn
    assert "#58D9AE,#F2B84B" in FIND_JS                       # knappen er mint -> rav
    for u in ("BF.udtryk.leder", "BF.udtryk.undskyld", "BF.udtryk.nysgerrig", "BF.udtryk.jubel"):
        assert u in FIND_JS
    g = (ROD / "nyt-login" / "guide.html").read_text(encoding="utf-8")
    assert 'data-bf-av' in g and 'data-bf-stor' in g


def _nyt():
    import importlib.util, os, tempfile
    os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
    spec = importlib.util.spec_from_file_location("nyt_app_maskot", ROD / "nyt-login" / "app.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_billederne_kan_hentes_uden_login():
    from fastapi.testclient import TestClient
    c = TestClient(_nyt().app, base_url="https://nyt.stream365.vip")
    r = c.get("/buddy/av-dag.webp")
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    assert c.get("/buddy/../app.py").status_code in (401, 404)
    assert c.get("/buddy/findes-ikke.webp").status_code == 404
