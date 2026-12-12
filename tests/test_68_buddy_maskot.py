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
    assert 'data-bf-av' in g and 'data-bf-lev="tale"' in g    # 3.58.0: afsnittet om Buddy viser den levende 'tale'


def test_levende_buddy_findes_og_har_faste_billeder_som_reserve():
    import buddy_figur
    lev = buddy_figur.til_guiden_js()["lev"]
    assert set(lev) == set(buddy_figur.LEVENDE)                # alle animationer ligger i nyt-login/buddy/
    from find_js import FIND_JS
    assert "prefers-reduced-motion: reduce" in FIND_JS and "function bfLev(" in FIND_JS
    assert 'bfTost("hjerte"' in FIND_JS and "BF.lev.tommel" in FIND_JS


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


# 3.53.0: blink, tale og små bevægelser
def test_blink_og_tale_findes_og_har_reserve():
    import buddy_figur
    d = buddy_figur.til_guiden_js()
    for n in ("dag", "morgen", "jul"):
        assert "-blink" in d["blink"][n] and "-tal" in d["tal"][n] and "-blink" in d["storblink"][n]
    for n in ("aften", "nat"):  # ingen blink: 3D-briller / lukkede øjne → grundbilledet
        assert d["blink"][n] == d["av"][n] and d["storblink"][n] == d["stor"][n]


def test_bevaegelser_i_guiden():
    from find_js import FIND_JS as js
    for x in ("@keyframes bfsw", "@keyframes bfhop", "@keyframes bfnik", "prefers-reduced-motion", "document.hidden",
              "bfTal()", "bfStor(120)", "CSS+BC_CSS+BF_CSS", "HY_CSS+BF_CSS"):
        assert x in js, x
    # kun gennemsigtighed og transform animeres
    i = js.index("var BF_CSS"); css = js[i:js.index(";", js.index("prefers-reduced-motion", i))]
    for forbudt in ("width:", "height:", "top:", "left:", "margin"):
        assert forbudt not in css


# 3.53.1: mørk knap "Spørg Buddy" med hovedet over kanten, større ikon ved tre bud
def test_spoerg_buddy_knap():
    import buddy_figur
    from find_js import FIND_JS as js
    d = buddy_figur.til_guiden_js()
    assert set(d["hoved"]) == set(d["av"]) and "-blink" in d["hovedblink"]["dag"] and d["hovedblink"]["nat"] == d["hoved"]["nat"]
    assert "Spørg Buddy</button>" in js and 'bfLag("hoved",' in js and "linear-gradient(#15171B,#15171B) padding-box" in js
    assert "bfAvKort(36)" in js and "bfAv(28)" not in js


# 3.54.0: nyt logo (bølgerne + Stream365) i hele guiden og nyt app-ikon
def test_nyt_logo_og_ikon():
    from PIL import Image
    d = ROD / "nyt-login" / "ikoner"
    assert {"logo-boelger.svg", "favicon.svg", "favicon.ico", "apple-touch-icon.png", "icon-192.png", "icon-512.png", "icon-maskable-512.png"} <= {p.name for p in d.iterdir()}
    assert Image.open(d / "icon-512.png").size == (512, 512) and Image.open(d / "apple-touch-icon.png").size == (180, 180)
    assert "#F2B84B" in (d / "logo-boelger.svg").read_text()
    html = (ROD / "nyt-login" / "guide.html").read_text(encoding="utf-8")
    assert html.count('class="lm" src="/logo-boelger.svg') == 3 and "-guiden</div>" not in html
    from fastapi.testclient import TestClient
    cl = TestClient(_nyt().app, base_url="https://nyt.stream365.vip")
    m = cl.get("/site.webmanifest").json()
    assert any(i["purpose"] == "maskable" for i in m["icons"])
    r = cl.get("/logo-boelger.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg")
    assert cl.get("/icon-maskable-512.png").status_code == 200


# 3.54.1: appen åbner altid på forsiden, og "tilbage" fra et direkte link fører til forsiden
def test_appen_aabner_paa_forsiden():
    html = (ROD / "nyt-login" / "guide.html").read_text(encoding="utf-8")
    assert "display-mode: standalone" in html and "[?&]app=1" in html and "history.pushState(null,'',u)" in html
    assert html.index("display-mode: standalone") < html.index("</head>")      # før siden tegnes
    from fastapi.testclient import TestClient
    m = TestClient(_nyt().app, base_url="https://nyt.stream365.vip").get("/site.webmanifest").json()
    assert m["start_url"] == "/?app=1"


# 3.54.3: tastaturet dækker ikke Buddys skrivefelt
def test_tastatur_daekker_ikke():
    from find_js import FIND_JS as js
    html = (ROD / "nyt-login" / "guide.html").read_text(encoding="utf-8")
    assert "interactive-widget=resizes-content" in html
    assert "function vvFit()" in js and 'visualViewport.addEventListener("resize",vvFit)' in js
