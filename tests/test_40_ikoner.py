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


def _sort_logo(kind="png", bg=(9, 9, 10), fg=(238, 4, 12)):
    """Rødt "logo" med bløde kanter på næsten-sort baggrund og bred kant omkring – som fra ChatGPT eller Gemini."""
    from PIL import ImageDraw, ImageFilter
    im = Image.new("RGB", (1200, 400), bg)
    d = ImageDraw.Draw(im)
    for x in range(100, 1050, 190):
        d.rectangle((x, 70, x + 120, 330), fill=fg)
    d.ellipse((130, 150, 190, 250), fill=bg)              # hul i et "bogstav"
    return _url(im.filter(ImageFilter.GaussianBlur(1.2)), kind)


def _rgba(url):
    return Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))).convert("RGBA")


def test_sort_baggrund_bliver_gennemsigtig():
    for kind in ("png", "jpeg", "webp"):
        url = hylder.key_black(_sort_logo(kind))
        assert url.startswith("data:image/webp;base64,") and len(base64.b64decode(url.split(",", 1)[1])) <= hylder.ICON_MAX
        im = _rgba(url)
        assert im.height == hylder.ICON_KEY_H and 3.2 < im.width / im.height < 3.5          # beskåret tæt om motivet (880 × 260) og skaleret ned
        r, g, b, a = im.getpixel((im.width // 22, im.height // 10))                          # midt i første "bogstav"
        assert a == 255 and r > 225 and g < 25 and b < 30                                    # dækkende, og farven er bevaret
        assert im.getpixel((im.width // 22 + 35, im.height // 2))[3] == 0                    # hullet i bogstavet
        assert im.getpixel((im.width * 150 // 960, im.height // 2))[3] == 0                  # mellemrum mellem bogstaver


def test_andre_billeder_roeres_ikke():
    assert hylder.key_black(_url(_logo(800, 600, (100, 250, 700, 400)))) == ""               # allerede gennemsigtigt
    assert hylder.key_black(_sort_logo(bg=(255, 255, 255), fg=(200, 0, 0))) == ""            # hvid baggrund
    assert hylder.key_black(_sort_logo(bg=(36, 60, 120))) == ""                              # farvet baggrund
    assert hylder.key_black(_url(Image.new("RGB", (400, 100), (10, 10, 12)))) == ""          # helt sort billede uden motiv
    assert hylder.key_black(_url(Image.effect_noise((400, 120), 60).convert("RGB"), "jpeg")) == ""   # foto/støj
    assert hylder.key_black("data:image/png;base64,QUJD") == ""                              # kan ikke læses


def test_upload_paa_sort_giver_besked(client):
    a = client.post("/api/hylder", json={"name": "A", "source": "manuel", "param": "film:1"}).json()["id"]
    r = client.post(f"/api/hylder/{a}/icon", json={"data": _sort_logo()}).json()
    assert r["ok"] and r["note"] == "" and "gennemsigtig" in r["info"]
    sh = kunder.one("SELECT icon_img FROM g_shelf WHERE id=?", (a,))
    assert sh["icon_img"].startswith("data:image/webp") and _rgba(sh["icon_img"]).getpixel((0, 0))[3] < 40
    r = client.post(f"/api/hylder/{a}/icon", json={"data": _url(_logo(800, 600, (100, 250, 700, 400)))}).json()
    assert r["info"] == ""
