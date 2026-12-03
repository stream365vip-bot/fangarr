"""3.5.0: guidens nye forside – Tilpas gemmes på kontoen, hyldenavn til Tilpas, og hylder kan hentes gennem guiden."""
import importlib.util, os, pathlib, subprocess, sys, tempfile


def _nyt():
    os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
    p = pathlib.Path(__file__).resolve().parent.parent / "nyt-login" / "app.py"
    if str(p.parent) not in sys.path:
        sys.path.append(str(p.parent))
    spec = importlib.util.spec_from_file_location("nyt_app_test37", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_tilpas_prefs():
    A = _nyt()
    p = A.prefs_update("77", {"hy_hide": False, "hy_off": ["8", 9, {"x": 1}], "hy_order": [str(i) for i in range(80)]})
    assert p["hy_hide"] is False and p["hy_off"] == ["8", "9"] and len(p["hy_order"]) == 60
    p = A.prefs_update("77", {"hy_off": []})
    assert p["hy_off"] == []
    p = A.prefs_update("77", {"hy_reset": True, "theme": "varm"})
    assert "hy_hide" not in p and "hy_off" not in p and "hy_order" not in p and p["theme"] == "varm"
    # 3.13.0: Lys er fjernet – kan ikke vælges, og et gammelt valg læses som Mørk
    assert A.prefs_update("77", {"theme": "lys"})["theme"] == "varm" and "lys" not in A.TEMA_NAVNE and "tema=lys" not in A.TEMA_CSS
    assert "hylder" in A.FIND_SIZE


def test_gname():
    from app import hylder
    assert hylder._gname({"name": "Fordi du så {titel}"}) == "Fordi du så …"
    assert hylder._gname({"name": "Klassikere i din yndlingsgenre · {titel}"}) == "Klassikere i din yndlingsgenre · …"


def test_js_syntax(tmp_path):
    import shutil
    if not shutil.which("node"):
        return
    p = pathlib.Path(__file__).resolve().parent.parent / "nyt-login"
    if str(p) not in sys.path:
        sys.path.append(str(p))
    import find_js
    f = tmp_path / "f.js"; f.write_text(find_js.FIND_JS)
    assert subprocess.run(["node", "--check", str(f)]).returncode == 0


def test_vejledninger_som_sider(tmp_path):
    """3.6.0: guidens scripts kan læses, og siderne har tilbage-link og Forrige/Næste."""
    import re, shutil
    p = pathlib.Path(__file__).resolve().parent.parent / "nyt-login" / "guide.html"
    s = p.read_text(encoding="utf-8")
    assert "window.S365Go" in s and "pg-nav" in s and "Guidens forside" in s and 'href="#vejledninger"' in s
    if not shutil.which("node"):
        return
    for i, js in enumerate(re.findall(r"<script>(.*?)</script>", s, re.S)):
        f = tmp_path / f"g{i}.js"; f.write_text(js)
        assert subprocess.run(["node", "--check", str(f)]).returncode == 0


def test_nyhed_popup_foerste_gang():
    """3.7.0: nyheder vises som pop-up første gang (markeres læst) – intet kort på forsiden."""
    p = pathlib.Path(__file__).resolve().parent.parent / "app" / "static" / "nyhed-vis.js"
    s = p.read_text(encoding="utf-8")
    assert "firstPops(" in s and "markRead(n.id)" in s and 'host.id = "s365n"' not in s
    import shutil
    if shutil.which("node"):
        assert subprocess.run(["node", "--check", str(p)]).returncode == 0


def test_brede_ikoner():
    """3.10.0: eget ikon vises i sin egen form (op til 4:1) med baggrund bag brede ikoner; Tilpas bruger altid firkant."""
    p = pathlib.Path(__file__).resolve().parent.parent / "nyt-login"
    if str(p) not in sys.path:
        sys.path.append(str(p))
    import find_js
    s = find_js.FIND_JS
    assert "function hyIc(x,big,sq)" in s and ".hi.im.wd{" in s and "max-width:176px" in s and "hyIc(x,false,true)" in s
    # 3.10.1: ingen luft om brede ikoner – billedet fylder feltet i fuld højde (30/44), og feltet følger billedets form
    assert ".hi.big.im.wd{padding" not in s and ";padding:3px 8px}.hi.big.im.wd" not in s and ".hi.im.wd img{height:22px}" not in s
    # 3.13.0: brede ikoner står direkte på baggrunden – ingen baggrund, ramme eller runde hjørner
    assert ".hi.im.wd{height:auto;border-radius:0;overflow:visible}" in s and ".hi.im.wd::after" not in s and "wd{position:relative;height:auto;background" not in s
    # 3.13.1: samme højde for alle brede ikoner (små billeder forstørres)
    assert ".hi.im.wd img{display:block;width:auto;height:30px;max-width:120px;object-fit:contain}" in s and ".hi.big.im.wd img{height:44px;max-width:176px}" in s
    # 3.10.2: med ikon står overskrift og antal på én linje, så teksten er på linje med ikonet
    assert ".hh .ht.il small{display:inline;margin-top:0;white-space:nowrap}" in s and '(r.head==="both"?" il":"")' in s
