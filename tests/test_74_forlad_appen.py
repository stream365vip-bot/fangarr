"""3.61.0: bekræftelse, før appen lukkes med "tilbage" fra forsiden (Jesper 12. dec. 2026)."""
import pathlib

G = (pathlib.Path(__file__).resolve().parent.parent / "nyt-login" / "guide.html").read_text(encoding="utf-8")


def test_opstarten_maerker_bundtrinnet_og_bevarer_det_ved_genindlaesning():
    assert "var B={s365base:1};" in G and "window.__s365app=!!app;" in G
    assert "history.replaceState(B,'',ren+'#top');}" in G                                # appen åbner på forsiden – som bundtrin
    assert "history.replaceState(nav==='navigate'?B:history.state,'',ren+L.hash)" in G   # en genindlæsning må ikke fjerne mærket
    assert "history.replaceState(B,'',ren+'#top');history.pushState(null,'',u);" in G    # direkte link: forsiden ligger bag, mærket som bundtrin


def test_bekraeftelsen():
    for x in ('id="gud" hidden role="dialog" aria-modal="true"', "Vil du lukke Stream365?", "Tryk tilbage én gang til for at lukke appen.", "Bliv i appen",
              "if (!window.__s365app && !telefon) return;", "history.pushState({s365top: 1}, '', location.href)",
              "if (fra && fra.s365top) vis();", "document.addEventListener('click', tryk, true)", "else vent();"):
        assert x in G, x
    assert "confirm(" not in G.split('id="gud"')[1].split("3.57.0 (valg 3C)")[0]         # ingen browser-dialog – den blokerer guiden


def test_der_spaendes_kun_ved_et_rigtigt_tryk():
    # 3.61.1: pointerdown tæller ikke som et tryk på en berøringsskærm, og et trin lagt uden tryk springes over af browseren
    blok = G.split('id="gud"')[1].split("3.57.0 (valg 3C)")[0]
    assert "pointerdown" not in blok.replace("ikke pointerdown", "")
    assert blok.count("history.pushState") == 1 and "function spaend()" in blok
