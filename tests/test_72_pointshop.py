"""3.59.0: pointshoppen som egen side i søgevinduet, Stream-point i menuen, og linket "Se alle pakker" (Jesper 12. dec. 2026)."""
import os
import sys

NYT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "nyt-login")


def _js():
    if NYT not in sys.path:
        sys.path.insert(0, NYT)
    import find_js
    return find_js.FIND_JS


def _guide():
    with open(os.path.join(NYT, "guide.html"), encoding="utf-8") as f:
        return f.read()


def test_link_med_hash_skifter_ikke_adressen():
    # "Se alle pakker" er et <a href='#'> – uden preventDefault skiftede guidens adresse, og shoppen åbnede ikke
    js = _js()
    assert "<a href='#' data-a='buyp'" in js
    assert 'if(b.tagName==="A"&&b.getAttribute("href")==="#")e.preventDefault();' in js


def test_shoppen_har_saldo_pakker_bekraeftelse_og_kvittering():
    js = _js()
    buy = js.split("function buyHtml(){")[1].split("function buyView(){")[0]
    for tekst in ("DU HAR", "Rækker til ca. ", "Vælg en pakke", "Bedste pris", "Uden rabat", "Din saldo bagefter",
                  "Beløbet lægges på din næste betaling. Pointene virker med det samme.", "Dine seneste bevægelser"):
        assert tekst in buy, tekst
    assert "class='pcs'" in buy and "data-a='pkgo'" in buy and "data-a='pkno'" in buy
    assert "er lagt på din konto." in js and "PKDONE" in buy
    # købt fra et titelkort: tilbage til titlen som før – ellers bliver man i shoppen og får kvitteringen
    assert 'fra.v==="t"&&T' in js


def test_shoppen_har_egen_overskrift_og_tilbage_lukker():
    js = _js()
    assert "<div class='pth'>Stream-point</div>" in js and ".sh.pm .q{display:none}" in js
    assert 'sh.classList.toggle("pm",VIEW==="buy")' in js
    assert "if(x.luk){close();return;}" in js and "hist=[{luk:1}]" in js
    assert "pt:function(){return PTon()&&!!bMaa().koeb;}" in js      # 3.60.0: kun profiler, der må købe point, ser menupunktet


def test_stream_point_i_menuen_kun_for_konti_med_point():
    g = _guide()
    assert "data-g=\"point\"" in g and "if (harPoint()) h +=" in g
    assert "S365Find.pt && S365Find.pt()" in g
    assert "if (g === 'point') { if (window.S365Find && S365Find.buy) S365Find.buy(); }" in g
    assert 'data-nav-point style="display:none"' in g and "np.style.display = harPoint() ? '' : 'none'" in g
    assert "under <strong>Stream-point</strong> i menuen" in g
