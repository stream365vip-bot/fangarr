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
    assert calls[-1]==("PUT","https://metadata.provider.plex.tv/actions/addToWatchlist",{"ratingKey":"bbb"},"TOKEN123"), calls[-1]
    assert calls[1][1].endswith("/bbb")  # right year tried first
    r=c.post("/api/watchlist", json=body, headers={"origin":"https://evil.example"}); assert r.status_code==400
    r=c.post("/api/watchlist", json={**body,"id":999}); assert r.status_code==404
    monkeypatch.setattr(A.httpx, "get", lambda url, **k: R(401, {}))
    r=c.post("/api/watchlist", json=body); assert r.status_code==401 and "s365_wl" in r.headers.get("set-cookie","")
    assert c.get("/wl-ok").status_code==200

