"""Fangarr 3.51.0 – Buddy har sin egen skærm i guiden, en fast knap og et afsnit i guiden, der følger med funktionerne."""
import json
import pathlib
import subprocess
import sys

ROD = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROD / "nyt-login"))
sys.path.insert(0, str(ROD / "scripts"))

from app.buddy import chat  # noqa: E402


def test_alt_buddy_kan_staar_i_listen():
    """Får Buddy et nyt opslag, skal det skrives i nyt-login/buddy_kan.py – ellers kan guiden ikke forklare det."""
    import buddy_kan
    i_listen = {v for k in buddy_kan.BUDDY_KAN for v in k["vaerktoejer"]}
    i_buddy = {v["name"] for v in chat.VAERKTOEJER}
    assert i_buddy - i_listen == set(), "skriv funktionen ind i nyt-login/buddy_kan.py og kør: python3 scripts/buddy_vejledninger.py"
    assert i_listen - i_buddy == set(), "listen nævner opslag, Buddy ikke har"
    for k in buddy_kan.BUDDY_KAN:
        assert k["titel"] and k["tekst"] and 5 <= len(k["eksempel"]) <= 80 and k["ikon"]
    assert str(chat.MAX_DOEGN) in " ".join(buddy_kan.GODT_AT_VIDE) and str(chat.SLET_DAGE) in " ".join(buddy_kan.GODT_AT_VIDE)      # tallene i guiden passer til lofterne


def test_afsnittet_i_guiden_er_lavet_af_listen():
    import buddy_kan
    import buddy_vejledninger
    doc = (ROD / "nyt-login" / "guide.html").read_text(encoding="utf-8")
    assert buddy_kan.saet_i_guiden(doc) == doc, "kør: python3 scripts/buddy_vejledninger.py"
    assert doc.count('<section id="buddy">') == 1 and 'data-nav="buddy"' in doc and "window.S365Find.buddy" in doc
    # kun konti med Buddy ser afsnittet og menupunktet
    assert 'html:not(.s365-buddy) #buddy, html:not(.s365-buddy) [data-nav="buddy"] { display: none !important; }' in doc
    afsnit = [a for a in buddy_vejledninger.udtraek(doc) if a["id"] == "buddy"]
    assert len(afsnit) == 1 and "Det kan Buddy ikke" in afsnit[0]["tekst"] and "AI-tjeneste" in afsnit[0]["tekst"] and afsnit[0]["tekst"].rstrip(".").endswith("beskeder i døgnet")
    # Buddy kan selv slå op i afsnittet
    fund = chat.hjaelp({"emne": "hvad kan buddy"})["afsnit"]
    assert fund and fund[0]["sted_i_guiden"] == "#buddy"
    assert "Spørger kunden, hvad DU kan" in chat.SYSTEM


def test_skaermen_soegning_og_knap():
    import buddy_kan
    import find_js
    js = find_js.FIND_JS
    open("/tmp/find_67.js", "w", encoding="utf-8").write(js)
    assert subprocess.run(["node", "--check", "/tmp/find_67.js"]).returncode == 0
    assert "__BUDDY_KAN__" not in js and json.dumps(buddy_kan.til_guiden_js(), ensure_ascii=False) in js and "vaerktoejer" not in js and "soeg_bibliotek" not in js
    # egen skærm: hoved, skrivefelt nederst, og de vises kun i samtalen
    for krog in ("class='bch'", "class='bci'", "class='bcin'", 'sh.classList.toggle("bm",m)', ".sh.bm .q{display:none}", "function openBuddy(q){if(!bcOn()){open(q);return;}", "buddy:openBuddy"):
        assert js.count(krog) == 1, krog
    # søgefeltet er kun søgning: Enter søger, og broen til Buddy står ved ingen fund og ved tre ord eller flere
    assert "function bcSend(){var q=qi.value.trim();if(q.length>=2&&bcOn())bcHusk(q);doSearch();}" in js
    assert js.count("bcBro(q,true)") == 1 and js.count('bcNorm(q).split(" ").length>=3?bcBro(q,false):""') == 1 and "function bcBro(q,tom){if(!bcOn())return \"\";" in js
    assert "Søg en titel – eller spørg Buddy" not in js and "HURTIGE BUD" not in js
    # den faste knap: kun for konti med Buddy, og under alle vinduer
    assert "function bcFab(){var on=bcOn()" in js and "z-index:15" in js and 'classList.toggle("s365-buddy",on)' in js and "bcFab();setInterval(bcFab,2000);" in js
    assert 'var skjul=!!ov||document.documentElement.style.overflow==="hidden";' in js and "new MutationObserver(bcFab)" in js      # 3.51.1: væk, mens et vindue er åbent
    assert "buddy_kan.py" in (ROD / "nyt-login" / "Dockerfile").read_text(encoding="utf-8")


def test_ny_udgave_af_guidens_script_bruges_med_det_samme():
    app = (ROD / "nyt-login" / "app.py").read_text(encoding="utf-8")
    assert 'src="/api/find.js?v=%s" defer' in app and 'JS_V = {"find": hashlib.sha1(FIND_JS.encode("utf-8")).hexdigest()[:10]' in app
