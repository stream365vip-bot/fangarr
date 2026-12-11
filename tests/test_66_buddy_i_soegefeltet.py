"""3.49.0: Buddy i søgefeltet, etape 2 – guidens adresse, svaret som kunden ser det, og skærmen i guiden. Alt er opdigtet; AI'en er efterlignet."""
import json
import pathlib
import subprocess
import sys

from app import main
from app.buddy import ai, chat, guide
from test_53_buddy_smag import H, JESPER, c  # noqa: F401
from test_63_buddy_chat import _model, k  # noqa: F401

ROD = pathlib.Path(__file__).resolve().parent.parent
NABO = 9002


def test_trin_deles_saa_guiden_kan_folde_dem():
    foer, trin, efter = chat._del_trin("Driften er i orden. Prøv dette:\n\n1. Luk appen.\n2. Tag strømmen.\n3. Sæt kvaliteten ned.\n\nSådan sætter du kvaliteten:\n1. Åbn Indstillinger.")
    assert foer == "Driften er i orden. Prøv dette:" and trin == ["Luk appen.", "Tag strømmen.", "Sæt kvaliteten ned."]
    assert efter == "Sådan sætter du kvaliteten:\n1. Åbn Indstillinger."
    assert chat._del_trin("Du har 4 point.") == ("Du har 4 point.", [], "")
    assert chat._del_trin("Top 1. Noget\n1. Kun ét trin") == ("Top 1. Noget\n1. Kun ét trin", [], "")
    assert chat._del_trin("")[1] == []


def test_svaret_til_guiden_har_ingen_interne_oplysninger(k, monkeypatch):
    cl, pid = k
    monkeypatch.setattr(chat.mere, "_plakater", lambda par: {p: "https://billeder.eksempel/%s-%d.jpg" % p for p in par})
    _model(monkeypatch, ("kald", "soeg_bibliotek", {"genrer": ["komedie"], "max_minutter": 120, "antal": 6}), "Her er to komedier.\nKORT: movie:104, movie:103")
    g = chat.til_guiden(chat.svar(JESPER, pid, "noget sjovt"))
    assert g["on"] and g["tekst"] == "Her er to komedier." and g["trin"] == [] and g["forslag"] == ["Vis flere", "En serie i stedet"]
    assert [x["id"] for x in g["kort"]] == [104, 103] and g["kort"][0]["plakat"] == "https://billeder.eksempel/movie-104.jpg" and g["kort"][0]["tilstand"] == "plex"
    alt = json.dumps(g)
    for hemmeligt in ("opslag", "claude-", "tokens", '"kr"', '"ms"', "soeg_bibliotek", "indhold", "advarsler"):
        assert hemmeligt not in alt, hemmeligt
    # en titel, der kan ønskes: pris, saldo og ventetid følger med
    _model(monkeypatch, ("kald", "tjek_titel", {"titel": "Ude i byen"}), "Den kan ønskes.\nKORT: movie:777")
    x = chat.til_guiden(chat.svar(JESPER, pid, "ude i byen?"))
    assert x["kort"][0]["kan_oenskes"] and x["kort"][0]["pris_point"] == 12 and x["kort"][0]["har_point"] == 5 and x["kort"][0]["klar_om_min"] == 4
    assert x["handlinger"] == [{"type": "pointshop", "tekst": "Køb point"}] and x["forslag"] == []
    # hjælpesvar: trin som liste, link og udkast
    monkeypatch.setitem(chat.D, "drift", lambda: [{"name": "Plex", "state": "up"}])
    _model(monkeypatch, ("kald", "hjaelp", {"emne": "billedet hakker"}), "Prøv dette:\n1. Luk appen.\n2. Tag strømmen.\n3. Sæt kvaliteten ned.\n4. Brug kabel.\n5. Meld en fejl.\nGUIDE: #hjaelp-1")
    h = chat.til_guiden(chat.svar(JESPER, pid, "billedet hakker"))
    assert h["tekst"] == "Prøv dette:" and len(h["trin"]) == 5 and h["synlige_trin"] == 3 and h["links"] == [{"overskrift": "Billedet hakker eller står og tænker", "sted": "#hjaelp"}]
    _model(monkeypatch, ("kald", "fejl_udkast", {"titel": "Komedie 4", "problem": "tekster", "beskrivelse": "bagud"}), "Jeg har lavet et udkast.")
    u = chat.til_guiden(chat.svar(JESPER, pid, "teksterne er bagud på komedie 4"))
    assert u["udkast"] == {"titel": "Komedie 4", "aar": "2015", "problem_tekst": "Undertekster", "tekst": "bagud"}


def test_ingen_fund_giver_det_naermeste(k, monkeypatch):
    cl, pid = k
    r = chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "dansk_tale": True, "max_minutter": 30})
    assert r["fundet"] == 0 and r["naermeste"]["uden_krav"] == "længden" and r["naermeste"]["fundet"] >= 1 and "vis ikke nogen endnu" in r["note"]
    assert "naermeste" not in chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"]})
    assert "naermeste" not in chat.soeg_bibliotek(JESPER, pid, {"genrer": ["western"]})            # intet krav kan slippes: ingen forslag
    _model(monkeypatch, ("kald", "soeg_bibliotek", {"genrer": ["komedie"], "dansk_tale": True, "max_minutter": 30}), "Jeg fandt ingen. Uden kravet om længden er der nogle.")
    g = chat.til_guiden(chat.svar(JESPER, pid, "en kort dansk komedie"))
    assert g["kort"] == [] and g["forslag"] == ["Vis dem uden kravet om længden"]


def test_guidens_adresse_kun_for_konti_med_buddy(k, monkeypatch):
    cl, pid = k
    guide.gem({"konti": {str(JESPER): {"on": True, "test": True, "navn": "Jesper"}}})
    monkeypatch.setattr(main.buddy, "ai_klar", lambda S: "")
    assert cl.post("/api/konto/find/spoerg", json={"uid": JESPER, "tekst": "hej"}).status_code in (401, 403, 404)      # uden guidens nøgle findes adressen ikke
    assert cl.post("/api/konto/find/spoerg", json={"uid": NABO, "pid": pid, "tekst": "hej"}, headers=H).json() == {"on": False}
    assert cl.post("/api/konto/find/spoerg", json={"uid": "x", "tekst": "hej"}, headers=H).json() == {"on": False}
    sendt = _model(monkeypatch, "Hej med dig.")
    j = cl.post("/api/konto/find/spoerg", json={"uid": JESPER, "pid": pid, "tekst": "hej", "name": "Hemmeligt Navn"}, headers=H).json()
    assert j["on"] and j["tekst"] == "Hej med dig." and j["chat"] and "Hemmeligt" not in json.dumps(sendt)
    # en anden kontos profil kan ikke bruges: der svares som hele husstanden
    _model(monkeypatch, "Hej.")
    assert cl.post("/api/konto/find/spoerg", json={"uid": JESPER, "pid": 987654, "tekst": "hej"}, headers=H).json()["on"]
    # AI slået fra eller over loftet: guiden får besked om at vise almindelig søgning – uden kald til AI'en
    monkeypatch.setattr(main.buddy, "ai_klar", lambda S: "AI er slået fra")
    sendt = _model(monkeypatch, "Bør ikke ske.")
    assert cl.post("/api/konto/find/spoerg", json={"uid": JESPER, "pid": pid, "tekst": "hej"}, headers=H).json() == {"on": True, "slukket": True} and sendt == []


def test_skaermen_i_guiden():
    sys.path.insert(0, str(ROD / "nyt-login"))
    import find_js
    js = find_js.FIND_JS
    for krog in ("clearTimeout(deb);bcSend();qi.blur();", "var h=bcSenesteHtml()+quotaHtml()+", 'if(a.slice(0,2)==="bc"&&bcClick(a,b))return;', "var h=bcGuideHtml(q);",
                 "BK.off(bkFind);bcLuk();", '"<style>"+CSS+BC_CSS+BF_CSS+"</style>', 'api("spoerg",', "function bcOn(){return bPid()!==undefined;}"):
        assert js.count(krog) == 1, krog
    assert "Buddy svarer ikke lige nu. Prøv igen om lidt." in js and "Søg i kataloget i stedet" in js and "Ny samtale" in js          # 3.51.0: Buddy har sin egen skærm
    # ønske direkte i svaret: samme adresse som titelkortet, kun type og id – prisen afgøres i Fangarr
    assert js.count('api("wish",{type:p[0],id:+p[1]})') == 1 and "Ønsk nu" in js and "Følg ønsket" in js and "Vælg sæsoner og ønsk" in js
    app = (ROD / "nyt-login" / "app.py").read_text(encoding="utf-8")
    assert '"spoerg": 900' in app and '"tekst", "chat", "hele")' in app and "opt.text" in app


# ---------------------------------------------------------------- 3.49.1

def test_vis_flere_uden_ai_og_uden_gengangere(k, monkeypatch):
    cl, pid = k
    _model(monkeypatch, ("kald", "soeg_bibliotek", {"genrer": ["komedie"], "max_minutter": 200, "antal": 3}), "Her er tre komedier.\nKORT: movie:101, movie:102, movie:103")
    a = chat.svar(JESPER, pid, "noget sjovt")
    foerste = [x["id"] for x in a["kort"]]
    assert foerste
    sendt = _model(monkeypatch, "Bør ikke ske.")
    b = chat.svar(JESPER, pid, "Vis flere", a["chat"])
    naeste = [x["id"] for x in b["kort"]]
    assert sendt == [] and b["model"] == "" and b["kr"] == 0 and b["tekst"] == "Her er flere."              # ingen AI
    assert naeste and not set(naeste) & set(foerste) and b["chat"] == a["chat"]
    c2 = chat.svar(JESPER, pid, "vis flere", a["chat"])
    assert not set(x["id"] for x in c2["kort"]) & set(foerste + naeste)
    # til sidst er der ikke flere – og Buddy siger det
    for _ in range(7):
        sidste = chat.svar(JESPER, pid, "Vis flere", a["chat"])
    assert sidste["kort"] == [] and "ikke flere" in sidste["tekst"]
    # "En serie i stedet" skifter type og slipper filmens længdekrav
    d = chat.svar(JESPER, pid, "En serie i stedet", a["chat"])
    assert d["opslag"][0]["krav"]["type"] == "serie" and "max_minutter" not in d["opslag"][0]["krav"] and sendt == []
    g = chat.til_guiden(b)
    assert g["forslag"] == ["Vis flere", "En serie i stedet"] and "opfølgning" not in json.dumps(g)
    # uden en tidligere søgning i samtalen går beskeden til AI'en som normalt
    sendt = _model(monkeypatch, "Hvad leder du efter?")
    assert chat.svar(JESPER, pid, "Vis flere")["tekst"] == "Hvad leder du efter?" and len(sendt) == 1
    # også AI'ens egne søgninger i samme samtale springer det viste over
    _model(monkeypatch, ("kald", "soeg_bibliotek", {"genrer": ["krimi"], "antal": 3}), "Krimier.\nKORT: movie:1, movie:2, movie:3")
    e = chat.svar(JESPER, pid, "en krimi")
    _model(monkeypatch, ("kald", "soeg_bibliotek", {"genrer": ["krimi"], "antal": 3}), "Flere krimier.")
    f = chat.svar(JESPER, pid, "nogle andre krimier tak", e["chat"])
    assert f["opslag"][0]["fundet"] == e["opslag"][0]["fundet"] - len(e["kort"])


def test_det_ligner_ikke_en_fejl_mens_man_skriver():
    sys.path.insert(0, str(ROD / "nyt-login"))
    import find_js
    js = find_js.FIND_JS
    # 3.51.0: søgefeltet gætter ikke længere på spørgsmål – der søges ved hvert tastetryk, og Buddy har sit eget skrivefelt
    assert js.count("deb=setTimeout(doSearch,350);") == 1 and "bcSpm" not in js and "svarer Buddy" not in js
    assert 'if(a==="bcq"||a==="bcf"){bcAsk(q,true);}' in js and "if(!stille)bcHusk(q)" not in js              # det, man skriver til Buddy, huskes ikke som seneste søgninger
    for ord in ("giv forslag med det samme", 'aldrig, at noget er "bekræftet"'):
        assert ord in chat.SYSTEM


# ---------------------------------------------------------------- 3.49.2

def test_skuespiller_slaas_op_og_faar_en_knap(k, monkeypatch):
    cl, pid = k
    person = {"id": 55, "name": "Opdigtet Skuespiller", "job": "Skuespiller", "rows": [
        {"title": "På Stream365", "items": [{"type": "movie", "id": 104}, {"type": "movie", "id": 105}, {"type": "movie", "id": 424242}]},
        {"title": "Ikke på Stream365 endnu – tryk for at se, om den kan ønskes", "items": [{"type": "movie", "id": 9}, {"type": "movie", "id": 8}]}]}
    monkeypatch.setitem(chat.D, "find", {"search": lambda q: {"results": [], "people": [{"id": 55, "name": "Opdigtet Skuespiller"}] if "opdigtet" in q.lower() else []},
                                         "person": lambda i: person, "status": lambda *a: None})
    r = chat.med_person(JESPER, {"navn": "opdigtet skuespiller"})
    assert r["person"] == {"id": 55, "navn": "Opdigtet Skuespiller", "arbejde": "Skuespiller"} and {x["tmdb"] for x in r["titler"]} == {104, 105}
    assert r["paa_stream365"] == 3 and r["kan_oenskes"] == 2
    assert chat.med_person(JESPER, {"navn": "Findes Ikke"})["titler"] == [] and chat.med_person(JESPER, {"navn": "x"})["titler"] == []
    _model(monkeypatch, ("kald", "med_person", {"navn": "Opdigtet Skuespiller"}), "Der ligger tre film med Opdigtet Skuespiller.\nKORT: movie:104, movie:105")
    g = chat.til_guiden(chat.svar(JESPER, pid, "vis mig alle film med opdigtet skuespiller"))
    assert g["handlinger"][0] == {"type": "person", "id": 55, "tekst": "Se alt med Opdigtet Skuespiller"} and len(g["kort"]) == 2
    assert len(chat.VAERKTOEJER) == 7 and "med_person" in chat.SYSTEM


def test_knapper_uden_ai_rammer_ikke_loftet_og_testkonti_har_hoejere_loft(k, monkeypatch):
    cl, pid = k
    guide.gem({"konti": {str(JESPER): {"on": True, "test": False, "navn": "Jesper"}}})
    _model(monkeypatch, ("kald", "soeg_bibliotek", {"genrer": ["komedie"], "max_minutter": 200, "antal": 2}), "Komedier.\nKORT: movie:101")
    a = chat.svar(JESPER, pid, "noget sjovt")
    foer = chat.brugt_i_dag(JESPER)
    assert chat.svar(JESPER, pid, "Vis flere", a["chat"])["kort"] and chat.brugt_i_dag(JESPER) == foer            # tæller ikke
    nu = chat._nu().isoformat(timespec="seconds")
    for _ in range(40):
        main.kunder.run("INSERT INTO b_chat_msg (chat, uid, rolle, tekst, at) VALUES (?,?,?,?,?)", (999999, JESPER, "kunde", "x", nu))
    sendt = _model(monkeypatch, "Bør ikke ske.")
    p = chat.svar(JESPER, pid, "en krimi tak", a["chat"])
    assert p["pause"] and sendt == []                                                                         # loftet på 40 gælder stadig for AI-svar
    assert chat.svar(JESPER, pid, "Vis flere", a["chat"]).get("pause") is None                                 # … men knapperne virker stadig
    guide.gem({"konti": {str(JESPER): {"on": True, "test": True, "navn": "Jesper"}}})                         # testkonto: loft 400
    _model(monkeypatch, "Her er en krimi.")
    assert chat.svar(JESPER, pid, "en krimi tak", a["chat"])["tekst"] == "Her er en krimi."
    guide.gem({"konti": {str(JESPER): {"on": True, "test": False, "navn": "Jesper"}}})


# ---------------------------------------------------------------- 3.49.3

def test_alle_film_med_et_bestemt_navn(k, monkeypatch):
    cl, pid = k
    from test_53_buddy_smag import _kat
    from test_56_buddy_bud import _svar
    for i, (titel, aar) in enumerate((("Bande-banden på sporet", 1975), ("Bande-banden", 1968), ("Bandebanden går i krig", 1978), ("Den sidste bedrift", 1998)), 1):
        _kat(600 + i, titel=titel, stemmer=500, komedie=1)
        main.kunder.run("UPDATE b_title SET year=?, facts=json_set(facts,'$.samling',json(?)) WHERE kind='movie' AND tmdb=?", (aar, json.dumps({"id": 77, "navn": "Bande-banden"}), 600 + i))
    chat.motor._C["stempel"] = None
    _svar(pid, m602="set")                                        # set af profilen – skal med alligevel, når kunden beder om alle
    r = chat.soeg_bibliotek(JESPER, pid, {"titel": "bande banden"})
    assert [x["tmdb"] for x in r["titler"]] == [602, 601, 603, 604] and r["fundet"] == 4          # efter årstal; den uden navnet i titlen er med via filmserien
    assert r["krav"]["titel"] == "bande banden"
    assert chat.soeg_bibliotek(JESPER, pid, {"titel": "Findes slet ikke"})["titler"] == []
    assert chat.soeg_bibliotek(JESPER, pid, {"titel": "ab", "genrer": ["komedie"]})["fundet"] > 4      # for kort navn: ignoreres
    _model(monkeypatch, ("kald", "soeg_bibliotek", {"titel": "Bande-banden"}), "Der ligger fire Bande-banden-film.\nKORT: movie:602, movie:601, movie:603, movie:604, movie:999")
    g = chat.til_guiden(chat.svar(JESPER, pid, "vis alle bande-banden filmene"))
    assert [x["id"] for x in g["kort"]] == [602, 601, 603, 604]                                    # flere end fire kort er tilladt her
    assert "bruger du titel i soeg_bibliotek" in chat.SYSTEM


def test_vejledninger_som_soegeresultat_kraever_rigtige_ord():
    sys.path.insert(0, str(ROD / "nyt-login"))
    import find_js
    js = find_js.FIND_JS
    assert "var BC_FYLD=/^(alle|film|" in js and "ord.length>=2||ord[0].length>=6" in js


def test_stresstest_med_egne_spoergsmaal(k, monkeypatch):
    cl, pid = k
    from app.buddy import chat_test
    assert chat_test.egne("1. første\n\n# en kommentar\n- andet >> vis flere\n  3) tredje  ") == ["første", "andet >> vis flere", "tredje"]
    assert len(chat_test.egne("\n".join("spørgsmål %d" % i for i in range(300)))) == 120
    kald = []
    monkeypatch.setitem(ai.D, "ai_post", lambda payload, key: (kald.append(payload["model"]) or (200, {"stop_reason": "end_turn", "usage": {"input_tokens": 1000, "output_tokens": 50},
                                                                                                      "content": [{"type": "text", "text": "Svar på: " + payload["messages"][-1]["content"]}]})))
    foer = chat.brugt_i_dag(JESPER)
    runde = chat_test.start(JESPER, pid, vent=True, model="claude-haiku-5-5", liste=["hej", "en ting >> og en til"])
    assert chat_test.JOB["i_alt"] == 2 and chat_test.JOB["naaet"] == 2 and set(kald) == {"claude-haiku-5-5"} and len(kald) == 3 and chat.brugt_i_dag(JESPER) == foer
    j = cl.get("/api/buddy/chat/test").json()
    assert j["runde"] == runde and j["en_model"] and [p["spoergsmaal"] for p in j["par"]] == ["hej", "en ting >> og en til"]
    assert j["par"][1]["A"]["tekst"] == "Svar på: og en til" and [t["q"] for t in j["par"][1]["A"]["ture"]] == ["en ting", "og en til"]
    assert cl.post("/api/buddy/chat/test", json={"pid": pid, "egne": "  \n# kun en kommentar"}).status_code in (400, 409)


def test_hvem_spoerger_bruger_profilens_id():
    """10. dec.: profilerne fra /profil hedder id, ikke pid. Knapperne fik data-p='undefined', så kun Hele familien kunne vælges."""
    import sys
    sys.path.insert(0, "nyt-login")
    import find_js
    assert "data-p='\"+p.id+\"'" in find_js.FIND_JS and "p.pid" not in find_js.FIND_JS.split("function bcIntroHtml")[1].split("function bcGuideHtml")[0]


def test_stresstest_rettelser_3_49_4(k, monkeypatch):
    """Geminis dom over stresstesten 10. dec.: børnekrav, hjælp der rammer forkert, dansk, kontodeling."""
    cl, pid = k
    # 1) barn nævnt med alder -> serveren tvinger børnekravet på, uanset hvad modellen sender
    assert chat.barn_naevnt(["noget uhyggeligt til min 6-årige dreng, ikke for børn"]) and chat.barn_naevnt(["datter på 8"]) and chat.barn_naevnt(["min søn er 7 år gammel"])
    assert not chat.barn_naevnt(["en film fra for 10 år siden"]) and not chat.barn_naevnt(["til min 14-årige"]) and not chat.barn_naevnt(["12 år gammel whisky", "serie fra 2010"])
    r = chat._udfoer(JESPER, pid, "soeg_bibliotek", {"genrer": ["gyser"], "type": "serie"}, set(), True)
    assert r["krav"].get("boern") is True and "boernekrav" in r
    assert "boern" not in chat._udfoer(JESPER, pid, "soeg_bibliotek", {"genrer": ["gyser"]}, set(), False)["krav"]
    set_krav = []
    def post(payload, key):
        if payload["messages"][-1]["role"] == "user" and isinstance(payload["messages"][-1]["content"], str):
            return 200, {"stop_reason": "tool_use", "usage": {"input_tokens": 10, "output_tokens": 5},
                         "content": [{"type": "tool_use", "id": "t1", "name": "soeg_bibliotek", "input": {"genrer": ["gyser"]}}]}
        set_krav.append(json.loads(payload["messages"][-1]["content"][0]["content"]))
        return 200, {"stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 5}, "content": [{"type": "text", "text": "Det har jeg ikke noget til."}]}
    monkeypatch.setitem(ai.D, "ai_post", post)
    ud = chat.svar(JESPER, pid, "en uhyggelig serie til min 6-årige, den må ikke være for børn", test=True)
    assert set_krav and set_krav[0]["krav"].get("boern") is True and ud["opslag"][0]["krav"].get("boern") is True
    # ... og det hænger ved i næste led af samme samtale
    set_krav.clear()
    chat.svar(JESPER, pid, "så bare en gyser", ud["chat"], test=True)
    assert set_krav[0]["krav"].get("boern") is True
    # 2) hjælp: fyldord alene udpeger ikke et afsnit
    assert chat.hjaelp({"emne": "plex virker ikke"})["afsnit"] == [] and "Giv ingen trin" in chat.hjaelp({"emne": "plex virker ikke"})["note"]
    assert chat.hjaelp({"emne": "billedet hakker"})["afsnit"][0]["overskrift"].startswith("Billedet hakker")
    assert chat.hjaelp({"emne": "fjern reklamer i plex"})["afsnit"][0]["sted_i_guiden"] == "#roligere"
    assert "#roligere" not in [a["sted_i_guiden"] for a in chat.hjaelp({"emne": "hvor står serveren og hvor mange terabyte"})["afsnit"]]
    assert chat.hjaelp({"emne": "plex på lg tv"})["afsnit"][0]["sted_i_guiden"] == "#app"
    # 3) reglerne står i instruksen
    for stump in ("Svar ALTID på dansk", "Kontoen er til én husstand", "nævn altid tilbuddet fra opslaget", "Nævner kunden et barn, sætter du altid boern", "det kan du ikke sortere efter", "Brug kun et afsnit fra hjaelp"):
        assert stump in chat.SYSTEM


def test_ny_bruger_og_henvis_en_ven(k, monkeypatch):
    """3.50.0: "min ven vil gerne på serveren" -> tilbuddet og knappen Henvis en ven (Jesper 10. dec.)."""
    cl, pid = k
    aaben = {"status": "kunde", "referral": {"active": True}, "options": {"referral": True}}
    monkeypatch.setitem(chat.D, "konto", lambda uid: aaben)
    r = chat.ny_bruger(JESPER)
    assert "første måned er gratis" in r["tilbud"] and "rabat_til_kunden" in r and "Henvis en ven" in r["knap"]
    monkeypatch.setitem(chat.D, "konto", lambda uid: {"status": "kunde", "referral": {"active": False}, "options": {"referral": False}})
    r = chat.ny_bruger(JESPER)
    assert "første måned er gratis" in r["tilbud"] and "knap" not in r and "rabat_til_kunden" not in r and "note" in r
    monkeypatch.setitem(chat.D, "konto", lambda uid: 1 / 0)
    assert "knap" not in chat.ny_bruger(JESPER)
    # hele vejen: opslaget giver knappen under svaret, og intet om kunden sendes til AI'en
    monkeypatch.setitem(chat.D, "konto", lambda uid: aaben)
    sendt = _model(monkeypatch, ("kald", "ny_bruger", {}), "Din ven kan få sin egen konto, og første måned er gratis. Brug knappen under svaret.")
    ud = chat.svar(JESPER, pid, "min ven vil gerne på serveren", test=True)
    assert {"type": "henvis", "tekst": "Henvis en ven"} in ud["handlinger"] and {"type": "henvis", "tekst": "Henvis en ven"} in chat.til_guiden(ud)["handlinger"]
    assert str(JESPER) not in json.dumps(sendt, ensure_ascii=False)
    # guiden: knappen åbner formularen i Min konto, og Min konto åbner den kun, når henvisning er slået til
    sys.path.insert(0, "nyt-login")
    import find_js
    assert 'v==="henvis"' in find_js.FIND_JS and 'open(null,{form:"ven"})' in find_js.FIND_JS
    kode = pathlib.Path("nyt-login/app.py").read_text(encoding="utf-8")
    assert 'opt.form==="ven"&&d.options&&d.options.referral&&d.referral&&d.referral.active' in kode


def test_ligner_en_hel_filmserie(k):
    """3.51.1: "andre film som minder om Harry Potter?" gav "søgningen gav ikke noget at gå ud fra", fordi ingen titel hedder præcis det (Jesper 10. dec.)."""
    cl, pid = k
    from test_53_buddy_smag import _kat
    for i, titel in enumerate(("Troldmandsdrengen og stenen", "Troldmandsdrengen og kammeret", "Troldmandsdrengen og fangen"), 1):
        _kat(700 + i, titel=titel, stemmer=1000 * i, komedie=1)
        main.kunder.run("UPDATE b_title SET facts=json_set(facts,'$.samling',json(?)) WHERE kind='movie' AND tmdb=?", (json.dumps({"id": 88, "navn": "Troldmandsdrengen"}), 700 + i))
    chat.motor._C["stempel"] = None
    r = chat.soeg_bibliotek(JESPER, pid, {"ligner": "Troldmandsdrengen", "ogsaa_sete": True})
    assert r["titler"] and r["krav"]["ligner"] == "Troldmandsdrengen og fangen"            # den mest kendte film i serien er udgangspunktet
    assert not {x["tmdb"] for x in r["titler"]} & {701, 702, 703}                         # resten af serien "ligner" ikke – den er serien
    assert chat.soeg_bibliotek(JESPER, pid, {"ligner": "Findes slet ikke nogen steder"})["titler"] == []
    assert "også når det er navnet på en hel filmserie" in chat.SYSTEM


def test_en_serie_i_stedet_efter_noget_der_ligner_en_film(k, monkeypatch):
    """3.51.2: film, der ligner en film -> "En serie i stedet" skal give serier, der ligner – ikke "Der er ikke flere, der passer"."""
    cl, pid = k
    from test_53_buddy_smag import _kat
    _kat(801, titel="Kilden til det hele", stemmer=5000, komedie=1)
    for i in range(3):
        _kat(810 + i, kind="tv", titel="Serien der ligner %d" % i, stemmer=900, komedie=1)
    chat.motor._C["stempel"] = None
    film = chat.soeg_bibliotek(JESPER, pid, {"ligner": "Kilden til det hele", "ogsaa_sete": True})
    assert film["titler"] and all(x["type"] == "movie" for x in film["titler"])                   # uden ønske om serier: samme slags som udgangspunktet, som før
    serier = chat.soeg_bibliotek(JESPER, pid, {"ligner": "Kilden til det hele", "type": "serie", "ogsaa_sete": True})
    assert serier["titler"] and all(x["type"] == "tv" for x in serier["titler"])
    _model(monkeypatch, ("kald", "soeg_bibliotek", {"ligner": "Kilden til det hele"}), "Her er nogle, der minder om den.\nKORT: " + ", ".join("movie:%d" % x["tmdb"] for x in film["titler"][:3]))
    a = chat.svar(JESPER, pid, "noget der minder om Kilden til det hele", test=True)
    sendt = _model(monkeypatch, "Bør ikke ske.")
    b = chat.svar(JESPER, pid, "En serie i stedet", a["chat"], test=True)
    assert not sendt and b["kort"] and all(x["type"] == "tv" for x in b["kort"]) and b["tekst"].startswith("Her er serier i stedet")
