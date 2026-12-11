"""3.53.2: Buddy gentager sig ikke, stand-up kun på forespørgsel, og svaret gentager ikke kortene som punktliste. Alt er opdigtet."""
from app import main
from app.buddy import chat, motor
from test_53_buddy_smag import JESPER, c  # noqa: F401
from test_63_buddy_chat import k  # noqa: F401


def test_standup_kun_naar_der_spoerges(k):
    cl, pid = k
    main.kunder.run("UPDATE b_title SET beskrivelse='Et soloshow med stand-up og parodier.' WHERE kind='movie' AND tmdb=105")
    motor._SU["at"] = 0
    alm = {x["tmdb"] for x in chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "max_minutter": 120, "antal": 6})["titler"]}
    assert 105 not in alm and alm
    su = chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "standup": True, "antal": 6})
    assert [x["tmdb"] for x in su["titler"]] == [105]
    assert any(t["name"] == "soeg_bibliotek" and "standup" in t["input_schema"]["properties"] for t in chat.VAERKTOEJER)


def test_standup_genkendes():
    for tekst in ("Amin Jensens soloshow med stand-up", "A stand up special", "One-man show live", "Dansk comedyshow"):
        assert motor.STANDUP_TEKST.search(tekst), tekst
    for tekst in ("En dansk krimikomedie om en diamant", "Drama om en brandchef og hans sønner"):
        assert not motor.STANDUP_TEKST.search(tekst), tekst


def test_samme_spoergsmaal_giver_ikke_altid_de_samme():
    kand = [(10 - i * 0.05, "t%02d" % i, ("movie", i), False) for i in range(30)]
    set_ = {tuple(chat._bland(kand, 3)[:3]) for _ in range(40)}
    assert len(set_) > 5                                          # varierer
    alle = [x for _ in range(200) for x in chat._bland(kand, 3)[:3]]
    assert alle.count(("movie", 0)) > alle.count(("movie", 14))   # de bedste vejer stadig mest
    assert all(x[1] < 15 for x in alle)                           # kun blandt de 5×3 bedste
    langt = [(10, "a", ("movie", 1), False), (9.9, "b", ("movie", 2), False), (9.8, "c", ("movie", 3), False), (6, "d", ("movie", 4), False)]
    assert all(("movie", 4) not in chat._bland(langt, 3)[:3] for _ in range(50))   # en meget dårligere titel trækkes ikke op
    assert chat._bland(kand, 3, fast=True)[:3] == [("movie", 0), ("movie", 1), ("movie", 2)]
    # tilbageholdte dokumentarer blandes ikke op foran resten
    dok = [(9, "a", ("movie", 1), False), (8, "b", ("movie", 2), False), (7, "c", ("movie", 3), False), (6, "d", ("movie", 4), False), (99, "z", ("tv", 9), True)]
    assert ("tv", 9) not in chat._bland(dok, 3)[:3]


def test_svaret_renses():
    kort = [{"titel": "Charlie Butterfly"}, {"titel": "Casanova"}]
    t = chat._rens("Her er to gode film:\n\n- **Charlie Butterfly** (2002) – drama.\n- **Casanova** (1990) – komedie.", kort)
    assert t == "Her er to gode film." and "**" not in t
    assert chat._rens("Den **bedste** er nok denne.", []) == "Den bedste er nok denne."
    hj = "1. Åbn Plex\n2. Vælg Casanova-indstillingen"
    assert chat._rens(hj, []) == hj                               # hjælpetrin uden kort røres ikke


# 3.53.3: "danske film" = dansk originalsprog
def test_danske_film_er_dansk_originalsprog(k):
    cl, pid = k
    for t in ("Find en god dansk film", "danske serier", "Har I nogle danske komedier?"):
        assert chat.dansk_original(t), t
    for t in ("film med dansk tale til ungerne", "en tegnefilm på dansk", "film med danske tekster", "Find en god film", "en dubbet dansk version"):
        assert not chat.dansk_original(t), t
    inp = {"genrer": ["komedie"], "dansk_tale": True, "antal": 6}
    r = chat._udfoer(JESPER, pid, "soeg_bibliotek", inp, dansk=True)
    assert inp.get("sprog") == "dansk" and "dansk_tale" not in inp and [x["tmdb"] for x in r["titler"]] == [103]
    inp = {"genrer": ["komedie"], "dansk_tale": True}
    chat._udfoer(JESPER, pid, "soeg_bibliotek", inp, dansk=False)
    assert inp.get("dansk_tale") and "sprog" not in inp


# 3.54.2: "Hvad kan jeg se?" er et ønske om forslag – ikke "hvad kan du?"
def test_hvad_kan_jeg_se():
    f = lambda t: bool(chat.SE_NU.search(t)) and not chat.SE_NU_IKKE.search(t)
    for t in ("Hvad kan jeg se", "hvad skal vi se i aften?", "Noget godt at se"):
        assert f(t), t
    for t in ("Hvad kan du?", "Hvad kan du se på min konto", "hvor mange point har jeg", "billedet hakker"):
        assert not f(t), t
    assert "Hvad kan jeg se?" in chat.SYSTEM and "hjælpe med hjælp" in chat.SYSTEM


# 3.54.4: en film OM en komiker er ikke stand-up, og "gerne stand-up" blander
def test_standup_praecis_og_gerne(k):
    import json
    cl, pid = k
    main.kunder.run("UPDATE b_title SET beskrivelse='Et soloshow med stand-up og parodier.' WHERE kind='movie' AND tmdb=105")
    main.kunder.run("UPDATE b_title SET beskrivelse='Romantisk drama om en stand-up comedian.', facts=json_set(facts,'$.genrer',json('[35,18,10749]')) WHERE kind='movie' AND tmdb=104")
    motor._SU["at"] = 0
    su = motor.standup()
    assert ("movie", 105) in su and ("movie", 104) not in su
    blandet = {x["tmdb"] for x in chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "max_minutter": 120, "standup_ok": True, "antal": 6})["titler"]}
    assert 105 in blandet and len(blandet) > 1


def test_sjovt_og_kendte_i_instruksen():
    props = next(t for t in chat.VAERKTOEJER if t["name"] == "soeg_bibliotek")["input_schema"]["properties"]
    assert "kendte" in props and "standup_ok" in props
    assert "Noget sjovt" in chat.SYSTEM and "sæt kendte" in chat.SYSTEM and chat.DRAMA_TRAEK > 0


# 3.54.5: "gerne stand-up" giver mindst ét show; åbne spørgsmål blander film og serier
def test_sikr_og_blanding(k):
    kand = [(9 - i, "t", ("tv", i), False) for i in range(5)] + [(1, "f", ("movie", 99), False)]
    n = chat._sikr([("tv", 0), ("tv", 1), ("tv", 2), ("tv", 3)], kand, 3, lambda key: key[0] == "movie")
    assert n[:3] == [("tv", 0), ("tv", 1), ("movie", 99)]
    assert chat._sikr([("movie", 99), ("tv", 1)], kand, 3, lambda key: key[0] == "movie") == [("movie", 99), ("tv", 1)]
    cl, pid = k
    main.kunder.run("UPDATE b_title SET beskrivelse='Et soloshow med stand-up og parodier.' WHERE kind='movie' AND tmdb=110")
    motor._SU["at"] = 0
    r = chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "standup_ok": True, "antal": 3})
    assert 110 in [x["tmdb"] for x in r["titler"]]


# 3.54.6: "noget sjovt" – komedier, der også er krimi/thriller/action, kommer bagerst
def test_sjovt_uden_krimi(k):
    cl, pid = k
    main.kunder.run("UPDATE b_title SET facts=json_set(facts,'$.genrer',json('[35,80]')) WHERE kind='movie' AND tmdb IN (101,102,103,104)")
    chat._TUNG["at"] = 0
    r = chat.soeg_bibliotek(JESPER, pid, {"genrer": ["komedie"], "max_minutter": 120, "antal": 5})
    assert [x["tmdb"] for x in r["titler"]][0] == 105
    chat._TUNG["at"] = 0
