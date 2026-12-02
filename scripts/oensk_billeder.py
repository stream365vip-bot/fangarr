"""Laver billederne til guiden \"Sådan ønsker du\" (nyt-login/oensk/*.webp) med opdigtede data og egne plakater.
Kræver playwright + Pillow og plakaterne i /tmp/posters (se lav_plakater i historikken). Kør: python3 scripts/oensk_billeder.py"""
import os, sys, subprocess, time, json, base64, re
os.makedirs("/tmp/site", exist_ok=True); os.makedirs("/tmp/dataG", exist_ok=True)
env = dict(os.environ, SITE_DIR="/tmp/site", DATA_DIR="/tmp/dataG", PLEX_MACHINE_ID="x", UPTIME_URL="http://127.0.0.1:9/x", NEWS="0", STAT="0", NYT_TOKEN="t"*40)
os.environ.update(env)
# 3.7.1: testkontoen har set "Første gang her" (start_off), så billedet viser søgefelt, ønsker på vej og hylderne
json.dump({"123": {"start_off": True}}, open("/tmp/dataG/indstillinger.json", "w"))
sys.path.insert(0, "/home/claude/fangarr/nyt-login")
import app as A
cookie = A.make_cookie("123:" + base64.urlsafe_b64encode(b"test").decode(), 3600)
p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--port", "8830"], cwd="/home/claude/fangarr/nyt-login", env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(3)
from playwright.sync_api import sync_playwright
def P(k): return f"https://image.tmdb.org/t/p/w342/{k}.jpg"
LEFT = {"points": 412, "film": 0, "tv": 0}     # 3.0.0: Stream-point
PK = [{"points": 250, "price": 25}, {"points": 500, "price": 45}, {"points": 1000, "price": 85}, {"points": 2000, "price": 150}]
PT = {"balance": 412, "point_kr": 0.1, "single_pct": 10, "season_disc": [[2, 5], [3, 8], [4, 12]], "season_cap": 250, "packages": PK}
INFO = {"on": True, "balance": 412, "packages": PK, "single_pct": 10, "point_kr": 0.1, "typical": {"film": 55, "ep": 6.2},
        "season_disc": [[2, 5], [3, 8], [4, 12]], "season_cap": 250, "history": []}
SEARCH = {"results": [{"type": "movie", "id": 1, "title": "Gamle Gård", "year": "1998", "poster": P("gaard"), "label": ""},
                      {"type": "movie", "id": 2, "title": "Gamle Gård 2", "year": "2001", "poster": P("gaard2"), "label": "På Plex"},
                      {"type": "tv", "id": 3, "title": "Gamle Gård – serien", "year": "2010", "poster": P("serie"), "label": ""}], "people": []}
TITLE = {"type": "movie", "id": 1, "title": "Gamle Gård", "year": "1998", "runtime": 112, "genres": ["Komedie", "Drama"], "rating": 7.4, "poster": P("gaard"), "backdrop": P("back"),
         "overview": "Tre søskende arver en forfalden gård på Fyn og prøver at drive den sammen.", "state": "kan", "trailer": "https://youtube.com/x",
         "cast": [], "avail": {"found": True}, "wish": {"left": LEFT, "eta": 540, "dansk": True, "quality": "1080p", "shop": False, "points": dict(PT, film=64)}, "following": False}
CHECK = {"found": True, "wish": {"left": LEFT, "eta": 540, "dansk": True, "quality": "1080p", "shop": False, "points": dict(PT, film=64)}}
TV = dict(TITLE, type="tv", id=3, title="Gamle Gård – serien", year="2010", poster=P("serie"), runtime=None, state="kan",
  seasons=[{"n":1,"episodes":8,"state":"plex","inplex":8},{"n":2,"episodes":8,"state":"kan","found":True,"eta":900,"inplex":0},{"n":3,"episodes":8,"state":"kan","found":True,"eta":1100,"inplex":0},{"n":4,"episodes":6,"state":"ikke_udkommet","year":"2027"}],
  wish={"left": LEFT, "eta": 900, "dansk": True, "points": dict(PT, seasons={"2": {"points": 50, "per_ep": 6.2, "missing": 8}, "3": {"points": 50, "per_ep": 6.2, "missing": 8}})})
def steps(cur, det):
    ids=[("oensket","Ønsket"),("finder","Vi finder den bedste udgave"),("hentes","Hentes"),("server","Lægges på serveren"),("tekster","Danske tekster"),("plex","Lægges i Plex"),("klar","Klar i Plex")]
    i=[k for k,_ in ids].index(cur)
    return [{"id":k,"label":l,"state":"done" if n<i or cur=="klar" else "active" if n==i else "todo","detail":det.get(k,"")} for n,(k,l) in enumerate(ids)]
RICH = {"title": "Gamle Gård", "year": "1998", "tags": ["1998", "FULL HD", "WEB", "DANSKE TEKSTER"], "found": 4}
W1 = {"id": 901, "type": "movie", "tmdb": 1, "title": "Gamle Gård (1998)", "what": "Film", "phase": "hentes", "percent": 42, "rate": 1.2, "eta": 420, "can_cancel": False,
      "steps": [dict(x, rich=RICH, detail="") if x["id"]=="finder" else x for x in steps("hentes", {"oensket":"kl. 20:02","hentes":"42 %"})]}
W0 = {"id": 902, "type": "movie", "tmdb": 1, "title": "Gamle Gård (1998)", "what": "Film", "phase": "finder", "eta": 540, "can_cancel": True,
      "steps": steps("finder", {"oensket":"kl. 20:02","finder":"Vi leder efter den bedste udgave"})}
WK = dict(W1, id=903, phase="klar", eta=0, total=780, plex={"url":"https://app.plex.tv/x","library":"Film"}, steps=[dict(x, rich=RICH, detail="") if x["id"]=="finder" else x for x in steps("klar", {"oensket":"kl. 20:02","klar":"I biblioteket Film"})])
FORSLAG = {"front":{"title":"Til dig – ud fra det, du har set senest","items":[{"type":"movie","id":900+i,"title":t,"year":"201"+str(i),"poster":P(k),"sub":"Fordi du så Havnen","eta":[1800,3600,2400,5400,3000][i]} for i,(t,k) in enumerate([("Fyrtårnet","fyr"),("Skibsdrengen","skib"),("Kystvejen","kyst"),("Nordlys","nord"),("Isfjorden","is")])]},"rows":[],"genres":[],"ready":True}
KLOKKE = {"items": [{"id":"point:1","kind":"point","title":"Du har fået 100 velkomstpoint 🎁","text":"Ønsker koster nu Stream-point efter spilletid – se prisen på hver titel.","at":"2026-12-01T10:00:00Z","act":{"find":1}},
                    {"id":"klar:903","kind":"klar","title":"Gamle Gård (1998) er klar i Plex","text":"Dit ønske","at":"2026-11-30T19:15:00Z","act":{"wish":903}},
                    {"id":"foelg:movie:5:kan","kind":"foelg","title":"Kystvejen kan ønskes nu","text":"Fra din kalender","at":"2026-11-29T10:00:00Z","act":{"type":"movie","id":5}}]}
HYLDER = {"shelves": [{"id": "1:Havnen", "shelf": 1, "title": "Fordi du så Havnen", "name": "Fordi du så …", "view": "row", "head": "text", "icon": "film",
            "items": [dict(x, badge="KLAR") for x in FORSLAG["front"]["items"]]}]}
STATE = {"mine": [W1]}
def mk(pg):
    def h(route):
        w = route.request.url.rsplit("/", 1)[1]
        b = route.request.post_data or "{}"
        d = {"search": SEARCH, "title": TV if '"tv"' in b else TITLE, "check": CHECK, "wish": {"ok": True, "request_id": 902, "title": "Gamle Gård (1998)", "eta": 540, "left": {"points": 348, "film": 0, "tv": 0}, "points": 64},
             "mine": {"wishes": STATE["mine"], "left": LEFT, "first_name": "Mette"}, "extra": {"facts": ["Instrueret af Instruktør X.", "7,4 på IMDb."], "similar": [], "also": None, "collection": None, "backdrops": []},
             "forslag": FORSLAG, "hylder": HYLDER, "klokke": KLOKKE, "point": INFO, "kalender": {"follows": []}, "ligner": {"items": []}, "season": {"season": 1, "inplex": 8, "episodes": []}}.get(w, {})
        route.fulfill(status=200, content_type="application/json", body=json.dumps(d))
    pg.route("**/api/find/*", h)
    pg.route("**/image.tmdb.org/**", lambda r: r.fulfill(status=200, content_type="image/jpeg", body=open("/tmp/posters/" + r.request.url.rsplit("/",1)[1], "rb").read()))
    pg.route("**/api/status", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "items": [{"name":"Plex","state":"up","uptime":100}]})))
    pg.route("**/api/konto.js", lambda r: r.fulfill(status=200, content_type="application/javascript", body=""))
    pg.route("**/youtube.com/**", lambda r: r.abort())
    pg.route("**/api/prefs", lambda r: r.fulfill(status=200, content_type="application/json", body="{}"))
OUT = "/home/claude/fangarr/nyt-login/oensk"; os.makedirs(OUT, exist_ok=True)
def sr(pg, js): return pg.evaluate("(()=>{var h=document.querySelector('[data-s365-find]');var r=h&&h.shadowRoot;" + js + "})()")
with sync_playwright() as pw:
    b = pw.chromium.launch()
    ctx = b.new_context(viewport={"width": 390, "height": 780}, device_scale_factor=2)
    ctx.add_cookies([{"name": A.COOKIE, "value": cookie, "url": "http://127.0.0.1:8830"}])
    pg = ctx.new_page(); mk(pg); errs=[]; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto("http://127.0.0.1:8830/"); pg.wait_for_timeout(2500)
    pg.evaluate("document.documentElement.style.setProperty('scroll-behavior','auto')")
    pg.evaluate("(()=>{var h=document.querySelectorAll('[data-s365-find-bar]')[1];var r=h.shadowRoot;var p=r.querySelector('.fr');if(p){[].forEach.call(r.querySelectorAll('.prow'),function(x){x.scrollLeft=0;x.style.animation='none';});}})()")
    pg.wait_for_timeout(300)
    pg.screenshot(path=f"{OUT}/_1-soegefelt.png", clip={"x":0,"y":0,"width":390,"height":700})
    pg.evaluate("S365Find.open()"); pg.wait_for_timeout(800)
    pg.screenshot(path=f"{OUT}/_2-vinduet.png", clip={"x":0,"y":0,"width":390,"height":640})
    pg.keyboard.type("Gamle", delay=40); pg.wait_for_timeout(1200)
    pg.screenshot(path=f"{OUT}/_3-resultater.png", clip={"x":0,"y":0,"width":390,"height":560})
    sr(pg, "r.querySelector('[data-a=t][data-id=\"1\"]').click()"); pg.wait_for_timeout(1500)
    sr(pg, "var x=r.querySelector('[data-a=wish]');if(x)x.scrollIntoView({block:'center'});")
    pg.wait_for_timeout(400); pg.screenshot(path=f"{OUT}/_4-oensk.png")
    sr(pg, "r.querySelector('[data-a=back]').click()"); pg.wait_for_timeout(600)
    sr(pg, "r.querySelector('[data-a=t][data-id=\"3\"]').click()"); pg.wait_for_timeout(1500)
    sr(pg, "var c=r.querySelector('[data-sn=\"2\"]');if(c)c.click();")
    pg.wait_for_timeout(500)
    sr(pg, "var x=r.querySelector('[data-sn]');if(x)x.scrollIntoView({block:'center'});")
    pg.wait_for_timeout(400); pg.screenshot(path=f"{OUT}/_5-saesoner.png")
    STATE["mine"] = [W1]
    sr(pg, "r.querySelector('[data-a=close]').click()"); pg.wait_for_timeout(600)
    pg.evaluate("S365Find.open()"); pg.wait_for_timeout(1500)
    sr(pg, "var x=r.querySelector('.wi');if(x)x.scrollIntoView({block:'start'});")
    pg.wait_for_timeout(500); pg.screenshot(path=f"{OUT}/_6-foelg.png")
    STATE["mine"] = [W0]
    sr(pg, "r.querySelector('[data-a=close]').click()"); pg.wait_for_timeout(600)
    pg.evaluate("S365Find.open()"); pg.wait_for_timeout(1500)
    sr(pg, "var x=r.querySelector('[data-a=cx]');if(x)x.scrollIntoView({block:'center'});")
    pg.wait_for_timeout(400); pg.screenshot(path=f"{OUT}/_7-fortryd.png")
    STATE["mine"] = [WK]
    sr(pg, "r.querySelector('[data-a=close]').click()"); pg.wait_for_timeout(600)
    pg.evaluate("S365Find.open()"); pg.wait_for_timeout(1500)
    sr(pg, "var x=r.querySelector('.wi');if(x)x.scrollIntoView({block:'start'});")
    pg.wait_for_timeout(500); pg.screenshot(path=f"{OUT}/_8-klar.png")
    sr(pg, "r.querySelector('[data-a=close]').click()"); pg.wait_for_timeout(600)
    pg.locator("[data-s365-tool=bell]").locator("button.bb").click(); pg.wait_for_timeout(600)
    pg.screenshot(path=f"{OUT}/_9-klokke.png", clip={"x":0,"y":0,"width":390,"height":420})
    print(errs)
    b.close()
p.terminate()

from PIL import Image
for f in sorted(os.listdir(OUT)):
    if f.startswith("_") and f.endswith(".png"):
        im = Image.open(os.path.join(OUT, f)).convert("RGB")
        if f == "_2-vinduet.png":
            im = im.crop((0, 0, im.width, 680))
        im.save(os.path.join(OUT, f[1:-4] + ".webp"), "WEBP", quality=80, method=6)
        os.remove(os.path.join(OUT, f))
