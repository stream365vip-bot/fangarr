"""2.9.7: watchlist-knappen i guiden (nyt-login) – krypteret cookie og kald til plex.tv (alt efterlignet)."""
import importlib.util, os, pathlib, tempfile


def _nyt():
    os.environ.setdefault("DATA_DIR", tempfile.mkdtemp())
    p = pathlib.Path(__file__).resolve().parent.parent / "nyt-login" / "app.py"
    import sys
    if str(p.parent) not in sys.path:
        sys.path.append(str(p.parent))   # find_js.py ligger ved siden af
    spec = importlib.util.spec_from_file_location("nyt_app_test", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_watchlist(monkeypatch):
    from fastapi.testclient import TestClient
    from fastapi.responses import JSONResponse
    A = _nyt()
    c = TestClient(A.app, base_url="https://nyt.stream365.vip")
    # 1 encryption roundtrip
    r = JSONResponse({}); A.set_wl_cookie(r, "42", "TOKEN123")
    raw = r.headers["set-cookie"].split(";")[0].split("=",1)[1]
    assert "TOKEN123" not in raw and "HttpOnly" in r.headers["set-cookie"] and "Secure" in r.headers["set-cookie"]
    class Q: cookies={A.WL_COOKIE: raw}
    assert A.wl_token(Q, "42") == "TOKEN123" and A.wl_token(Q, "43") == ""
    Q.cookies={A.WL_COOKIE: raw[:-3]+"abc"}; assert A.wl_token(Q,"42")==""
    # 2 endpoint
    monkeypatch.setattr(A, "konto_allowed", lambda req: ("42", "jesper"))
    calls=[]
    class R:
        def __init__(s,code,j): s.status_code=code; s._j=j; s.content=b"x"
        def json(s): return s._j
    def get(url, **k):
        calls.append(("GET",url,k.get("params")))
        if "search" in url:
            return R(200, {"MediaContainer":{"SearchResults":[{"SearchResult":[{"Metadata":{"guid":"plex://movie/aaa","type":"movie","year":2014}},{"Metadata":{"guid":"plex://movie/bbb","type":"movie","year":2015}}]}]}})
        hexid=url.rsplit("/",1)[-1]
        return R(200, {"MediaContainer":{"Metadata":[{"Guid":[{"id":"tmdb://550" if hexid=="bbb" else "tmdb://1"}]}]}})
    def put(url, **k): calls.append(("PUT",url,k.get("params"),k["headers"].get("X-Plex-Token"))); return R(200,{})
    monkeypatch.setattr(A.httpx, "get", get); monkeypatch.setattr(A.httpx, "put", put)
    body={"type":"movie","id":550,"title":"Fight","year":"2015"}
    r=c.post("/api/watchlist", json=body); assert r.status_code==401 and r.json()["detail"]["need"]=="plex", r.text
    c.cookies.set(A.WL_COOKIE, raw)
    r=c.post("/api/watchlist", json=body); assert r.status_code==200, r.text
    assert calls[-1]==("PUT","https://discover.provider.plex.tv/actions/addToWatchlist",{"ratingKey":"bbb"},"TOKEN123"), calls[-1]
    assert calls[1][1].endswith("/bbb")  # right year tried first
    r=c.post("/api/watchlist", json=body, headers={"origin":"https://evil.example"}); assert r.status_code==400
    r=c.post("/api/watchlist", json={**body,"id":999}); assert r.status_code==404
    monkeypatch.setattr(A.httpx, "get", lambda url, **k: R(401, {}))
    r=c.post("/api/watchlist", json=body); assert r.status_code==401 and "s365_wl" in r.headers.get("set-cookie","")
    assert c.get("/wl-ok").status_code==200



def test_watchlist_guid_fra_fangarr(monkeypatch):
    """Danske titler (fx "Alvin og de frække jordegern") findes ikke i Plex' søgning – plex://-id'et hentes i vores eget Plex."""
    A = _nyt()
    calls = []

    class R:
        def __init__(s, code, j): s.status_code = code; s._j = j; s.content = b"x"
        def json(s): return s._j
    monkeypatch.setattr(A, "kob_token", lambda: "t" * 40)
    monkeypatch.setattr(A.httpx, "post", lambda url, **k: (calls.append(("POST", url, k["json"])), R(200, {"guid": "plex://movie/5d776" }))[1])
    monkeypatch.setattr(A.httpx, "get", lambda url, **k: (_ for _ in ()).throw(AssertionError("ingen søgning")))
    monkeypatch.setattr(A.httpx, "put", lambda url, **k: (calls.append(("PUT", k["params"]["ratingKey"], k["headers"]["X-Plex-Token"])), R(200, {}))[1])
    assert A.plex_watchlist("TOK", "movie", 6477, "Alvin og de frække jordegern", "2007") == 200
    assert calls[0][1].endswith("/find/plexguid") and calls[0][2] == {"type": "movie", "id": 6477}
    assert calls[1] == ("PUT", "5d776", "TOK")


def test_plex_guid_fangarr(monkeypatch):
    from app import find, find_spor
    monkeypatch.setattr(find, "_sx", lambda path, **k: {"title": "Alvin og de frække jordegern", "originalTitle": "Alvin and the Chipmunks"})
    seen = []

    def pf(kind, tmdb, title):
        seen.append(title)
        return {"key": "77", "library": "Film", "guid": "plex://movie/abc"} if title == "Alvin and the Chipmunks" else None
    monkeypatch.setattr(find_spor, "plex_find", pf)
    assert find.plex_guid("movie", 6477) == "plex://movie/abc"
    assert seen == ["Alvin og de frække jordegern", "Alvin and the Chipmunks"]
    monkeypatch.setattr(find_spor, "plex_find", lambda *a: {"key": "77", "guid": ""})
    monkeypatch.setattr(find_spor, "_plex_get", lambda path, **k: {"Metadata": [{"guid": "plex://movie/def"}]})
    assert find.plex_guid("movie", 6477) == "plex://movie/def"


def test_watchlist_gammel_adresse_404(monkeypatch):
    """Svarer begge Plex-adresser nej, er det ikke 'ukendt titel' (404), men 502."""
    A = _nyt()
    hosts = []

    class R:
        def __init__(s, code): s.status_code = code; s.content = b""
        def json(s): return {}
    monkeypatch.setattr(A, "kob_token", lambda: "t" * 40)
    class P:
        status_code = 200; content = b"x"
        def json(s): return {"guid": "plex://movie/5d776"}
    monkeypatch.setattr(A.httpx, "post", lambda url, **k: P())
    monkeypatch.setattr(A.httpx, "put", lambda url, **k: (hosts.append(url), R(404))[1])
    assert A.plex_watchlist("TOK", "movie", 6477, "x", "2007") == 502
    assert hosts[0].startswith("https://discover.provider.plex.tv") and hosts[1].startswith("https://metadata.provider.plex.tv")
    monkeypatch.setattr(A.httpx, "put", lambda url, **k: R(204 if "discover" in url else 404))
    assert A.plex_watchlist("TOK", "movie", 6477, "x", "2007") == 200
