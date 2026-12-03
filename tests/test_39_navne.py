"""3.12.0 (Jesper 3. dec.): Fangarr sætter brugernes rigtige navne i Seerr (afløser seerr_navne.py på Mediabox, som ikke kan nå
Seerr bag Authelia), og Ny kunde sætter kundens navn i Tautulli og Seerr. Alt er opdigtet."""
import pytest

from app import main, oensker
from test_28 import setup  # noqa: F401
import efterligning


@pytest.fixture
def seerr(setup, monkeypatch):  # noqa: F811
    main.kunder.run("DELETE FROM k_plex")
    for i in range(1, 26):
        main.kunder.run("INSERT INTO k_plex (user_id, username, friendly_name, email, active, synced) VALUES (?,?,?,?,1,'')",
                        (1000 + i, f"bruger{i}", f"Navn {i}" if i != 3 else "bruger3", ""))
    S = {"users": [{"id": i, "plexId": 1000 + i, "displayName": f"Navn {i}", "permissions": 32} for i in range(1, 26)], "posts": []}

    def sx(method, path, **kw):
        if method == "GET" and path == "/user":
            return {"results": S["users"][kw["params"]["skip"]:kw["params"]["skip"] + 100], "pageInfo": {"results": len(S["users"])}}
        uid = int(path.split("/")[2])
        if method == "GET":
            return {"username": next(u["displayName"] for u in S["users"] if u["id"] == uid), "movieQuotaLimit": 4, "tvQuotaLimit": 2}
        S["posts"].append((uid, kw["json"]))
        return kw["json"]
    monkeypatch.setattr(oensker, "_sx", sx)
    monkeypatch.setattr(oensker, "_log", lambda *a, **k: None)
    return S


def _st():
    return {"errors": [], "problems": []}


def test_navne_rettes_kun_hvor_de_afviger(seerr):
    seerr["users"][0]["displayName"] = "bruger1"            # ny bruger: står med Plex-brugernavnet → rettes
    seerr["users"][2]["displayName"] = "bruger3"            # intet eget navn i Tautulli → røres ikke
    seerr["users"][4].update(displayName="Chef", permissions=2)   # administrator → røres ikke
    seerr["users"][5]["displayName"] = "Fredet"             # "rør ikke" → røres ikke
    seerr["users"].append({"id": 99, "plexId": None, "displayName": "Lokal", "permissions": 32})
    st = _st()
    oensker._names(seerr["users"], {6}, st, "til")
    assert seerr["posts"] == [(1, {"username": "Navn 1", "movieQuotaLimit": 4, "tvQuotaLimit": 2})], "kun navnet ændres – grænserne bevares"
    assert st["names"] == [{"from": "bruger1", "to": "Navn 1"}] and not st["errors"] and not st["problems"]
    assert seerr["users"][0]["displayName"] == "Navn 1"
    # anden gennemgang: intet at rette
    seerr["posts"].clear()
    oensker._names(seerr["users"], {6}, _st(), "til")
    assert seerr["posts"] == []


def test_proeve_og_bremser(seerr):
    seerr["users"][0]["displayName"] = "bruger1"
    st = _st()
    oensker._names(seerr["users"], set(), st, "prove")       # prøve: vis, men ret intet
    assert seerr["posts"] == [] and st["names"] == [{"from": "bruger1", "to": "Navn 1"}]
    for u in seerr["users"][:20]:                            # 19 forkerte navne på én gang → intet rettes
        u["displayName"] = "x" + str(u["id"])
    st = _st()
    oensker._names(seerr["users"], set(), st, "til")
    assert seerr["posts"] == [] and "højst 15" in st["problems"][0]
    main.kunder.run("DELETE FROM k_plex WHERE user_id > 1010")      # Tautulli gav for få brugere → intet rettes
    st = _st()
    oensker._names(seerr["users"], set(), st, "til")
    assert seerr["posts"] == [] and "names" not in st


def test_set_name_ny_kunde(seerr):
    assert oensker.set_name(1002, "Navn 2") is False and seerr["posts"] == []
    assert oensker.set_name(1002, "Bodil Ny") is True and seerr["posts"][0][0] == 2 and seerr["posts"][0][1]["username"] == "Bodil Ny"
    with pytest.raises(RuntimeError):
        oensker.set_name(5555, "Findes Ikke")


def test_tautulli_set_name(setup):  # noqa: F811
    T = efterligning.TAUTULLI
    T["users"][4242] = {"user_id": 4242, "username": "s365xx1203", "friendly_name": "s365xx1203", "keep_history": 1, "allow_guest": 0}
    T["calls"].clear()
    assert main.tautulli_set_name(4242, "Xenia Xylofon") is True
    assert [c for c, _ in T["calls"]] == ["refresh_users_list", "get_user", "edit_user", "get_user"]
    edit = next(q for c, q in T["calls"] if c == "edit_user")
    assert edit == {"user_id": "4242", "friendly_name": "Xenia Xylofon", "keep_history": "1", "allow_guest": "0"}
    assert main.tautulli_set_name(4242, "Xenia Xylofon") is False          # står der allerede
    with pytest.raises(RuntimeError, match="kender ikke brugeren"):
        main.tautulli_set_name(999, "Ukendt")


def test_navne_hentes_fra_tautulli_ved_hver_gennemgang(seerr, monkeypatch):
    """3.12.1: et navn rettet i Tautulli slår igennem uden Synk fra Tautulli – men kun for brugere, Fangarr kender."""
    taut = [{"user_id": 1000 + i, "username": f"bruger{i}", "friendly_name": f"Navn {i}"} for i in range(1, 26)]
    taut[0]["friendly_name"] = "Jesper Jensen"                       # rettet i Tautulli
    taut[3]["friendly_name"] = ""                                    # intet navn → brugernavnet
    taut[2]["friendly_name"] = "bruger3"                             # som i Fangarr i forvejen (fixturen)
    taut.append({"user_id": 7777, "username": "ny", "friendly_name": "Ukendt Bruger"})   # kendes ikke af Fangarr → oprettes ikke her
    monkeypatch.setitem(oensker.D, "tautulli", lambda cmd, **k: taut if cmd == "get_users" else None)
    monkeypatch.setitem(oensker.D, "tautulli_enabled", lambda: True)
    assert oensker._fresh_names() == 2
    get = lambda uid: (main.kunder.one("SELECT friendly_name FROM k_plex WHERE user_id=?", (uid,)) or {}).get("friendly_name")
    assert get(1001) == "Jesper Jensen" and get(1004) == "bruger4" and get(7777) is None
    assert oensker._fresh_names() == 0
    st = _st()
    oensker._names(seerr["users"], set(), st, "til")
    assert st["names"] == [{"from": "Navn 1", "to": "Jesper Jensen"}] and seerr["posts"][0][1]["username"] == "Jesper Jensen"
    # Tautulli nede eller for få brugere: Fangarrs navne bruges uændret
    monkeypatch.setitem(oensker.D, "tautulli", lambda cmd, **k: (_ for _ in ()).throw(RuntimeError("nede")))
    assert oensker._fresh_names() == 0
    monkeypatch.setitem(oensker.D, "tautulli", lambda cmd, **k: taut[:5])
    assert oensker._fresh_names() == 0 and get(1001) == "Jesper Jensen"
