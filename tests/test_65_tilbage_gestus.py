"""3.48.0: telefonens tilbage-gestus lukker det øverste vindue i guiden i stedet for at forlade siden."""
import pathlib
import subprocess
import sys

ROD = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROD / "nyt-login"))


def test_begge_vinduer_bruger_den_faelles_tilbage_stak(tmp_path):
    import buddy_js
    import find_js
    for navn, js, paa, af in (("find", find_js.FIND_JS, "BK.on(bkFind)", "BK.off(bkFind)"), ("buddy", buddy_js.BUDDY_JS, "BK.on(bkBuddy)", "BK.off(bkBuddy)")):
        assert js.count("window.__s365bk||(window.__s365bk=") == 1 and js.count(paa) == 1 and js.count(af) == 1, navn
        assert 'addEventListener("popstate"' in js and "history.pushState({s365:1}" in js
        f = tmp_path / (navn + ".js")
        f.write_text(js, encoding="utf-8")
        assert subprocess.run(["node", "--check", str(f)], capture_output=True).returncode == 0, navn
    # søgevinduet: tilbage går ét kort tilbage, før vinduet lukkes
    assert 'function bkFind(){if(!ov)return false;if(hist.length){back();if(!ov)return false;return BK.har&&BK.har(bkFind)?true:"bliv";}close();return false;}' in find_js.FIND_JS
    # 3.61.1: trinnet lægges, mens kunden trykker (ét pr. skridt) – aldrig igen under et "tilbage", for det springer browseren over, og så lukker appen
    for js in (find_js.FIND_JS, buddy_js.BUDDY_JS):
        assert 'if(r==="bliv"){st.push(f);trin();}' in js and "if(aaben){st.push(f);trin();}" not in js
        assert "dyb:function(f){st.push(f);trin();},har:antal," in js and "history.go(-n)" in js
    assert "if(BK.dyb)BK.dyb(bkFind);}" in find_js.FIND_JS
    assert 'return host.style.display!=="none"?"bliv":false;}' in buddy_js.BUDDY_JS
