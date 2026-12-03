"""3.13.1: Fangarr skærer gennemsigtig luft om et uploadet ikon væk og advarer om for lave brede ikoner."""
import base64
import io

from PIL import Image

from app import hylder, kunder


def _url(im, kind="png"):
    out = io.BytesIO()
    im.save(out, {"png": "PNG", "webp": "WEBP", "jpeg": "JPEG"}[kind], **({"lossless": True} if kind == "webp" else {}))
    return f"data:image/{kind};base64," + base64.b64encode(out.getvalue()).decode()


def _size(url):
    return Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))).size


def _logo(w, h, box):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    im.paste((255, 255, 255, 255), box)
    return im


def test_trim():
    for kind in ("png", "webp"):
        assert _size(hylder.trim_icon(_url(_logo(800, 600, (100, 250, 700, 400)), kind))) == (600, 150)
    tight = _url(_logo(600, 150, (0, 0, 600, 150)))
    assert hylder.trim_icon(tight) == tight                       # intet at skære væk – uændret
    jpg = _url(Image.new("RGB", (400, 100), "white"), "jpeg")
    assert hylder.trim_icon(jpg) == jpg                           # ingen gennemsigtighed – uændret
    empty = _url(Image.new("RGBA", (40, 40), (0, 0, 0, 0)))
    assert hylder.trim_icon(empty) == empty                       # helt tomt billede – uændret
    assert hylder.trim_icon("data:image/png;base64,QUJD") == "data:image/png;base64,QUJD"   # kan ikke læses – uændret


def test_upload_beskaerer_og_advarer(client):
    a = client.post("/api/hylder", json={"name": "A", "source": "manuel", "param": "film:1"}).json()["id"]
    r = client.post(f"/api/hylder/{a}/icon", json={"data": _url(_logo(800, 600, (100, 250, 700, 400)))}).json()
    assert r["ok"] and r["note"] == ""
    sh = kunder.one("SELECT icon_img, icon_trim FROM g_shelf WHERE id=?", (a,))
    assert _size(sh["icon_img"]) == (600, 150) and sh["icon_trim"] == 1
    r = client.post(f"/api/hylder/{a}/icon", json={"data": _url(_logo(400, 300, (50, 130, 350, 190)))}).json()
    assert "kun 60 px" in r["note"]
    r = client.post(f"/api/hylder/{a}/icon", json={"data": _url(_logo(100, 100, (0, 0, 100, 100)))}).json()
    assert r["note"] == ""                                        # firkantet ikon – ingen advarsel


def test_gamle_ikoner_beskaeres_en_gang(client):
    a = client.post("/api/hylder", json={"name": "A", "source": "manuel", "param": "film:1"}).json()["id"]
    kunder.run("UPDATE g_shelf SET icon_img=?, icon='upload', icon_trim=0 WHERE id=?", (_url(_logo(800, 600, (100, 250, 700, 400))), a))
    hylder.init()
    sh = kunder.one("SELECT icon_img, icon_trim FROM g_shelf WHERE id=?", (a,))
    assert _size(sh["icon_img"]) == (600, 150) and sh["icon_trim"] == 1
