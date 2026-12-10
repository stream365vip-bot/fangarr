"""3.43.0: oprydning i guidens design efter Geminis gennemgang (Jesper 10. dec.) – tjek af det, guiden sender til browseren."""
import pathlib
import sys

NYT = pathlib.Path(__file__).resolve().parents[1] / "nyt-login"


def _js():
    sys.path.insert(0, str(NYT))
    try:
        import find_js
        return find_js.FIND_JS
    finally:
        sys.path.remove(str(NYT))


def test_korte_maerker_og_boelgerne():
    js = _js()
    for s in ('b="KOMMER SELV"', 'b="FÅS IKKE"', "b.slice(9)", "function bolge(", "aria-label='Ligger på Stream365'", "i.bw{"):
        assert s in js, s
    assert "hyMrk(b)" in js and js.count("hyMrk(b)") == 2                      # både plakater og listevisning


def test_titelkortet_naar_titlen_kan_oenskes():
    js = _js()
    for s in ("class='ln1'", "class='prr'", "data-a='ov'>Læs mere", "class='orw'", "Gem i min kalender", "Beløbet lægges på din næste betaling", "Se alle pakker", "class='ci'"):
        assert s in js, s
    assert "Gem til senere i min kalender" not in js and "<i>KVALITET</i>" in js    # de tre bokse findes stadig i den gamle visning uden point
    assert "data-a='pkwish'" in js and "data-a='single'" in js                     # bekræftelsen før et køb er der stadig


def test_linjen_tilfoejet_staar_oeverst_og_point_hedder_pt():
    js = _js()
    assert "tickerSetup(pr);" in js and "tickerSetup(r);" not in js
    assert "ikke at ønske.</p><div class='tk'" in js and "&nbsp;pt</span>" in js
    assert ".va{all:unset;cursor:pointer;flex:none;display:inline-flex;align-items:center;min-height:44px" in js


def test_menuen_og_driftprikken():
    g = (NYT / "guide.html").read_text(encoding="utf-8")
    assert 'id="gq"' not in g and "Søg i guidens tekst" not in g and "<span>Plex' forside</span>" in g and "<span>Forsiden</span>" not in g
    assert "if (q) q.addEventListener('input'" in g and 'id="hits"' in g
    app = (NYT / "app.py").read_text(encoding="utf-8")
    assert "<span class='lb' aria-hidden='true'>Drift</span>" in app
