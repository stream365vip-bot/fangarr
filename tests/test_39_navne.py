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
