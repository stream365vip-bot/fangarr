"""Buddys figur – popcorn-maskotten (Fangarr 3.52.0; blink, tale og små bevægelser fra 3.53.0). ÉT sted for billeder og tider, så figuren kan skiftes ved at rette denne fil.

Billederne ligger i nyt-login/buddy/ og laves med scripts/lav_buddy_figurer.py ud fra de frie PNG-filer.
Guiden vælger udseende efter klokken på kundens egen enhed (ingen opslag på serveren).
Kun konti med Buddy slået til ser figuren – den sidder kun i Buddys knap, skærm, bud og afsnit.
"""
import hashlib
import os

MAPPE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "buddy")

# (fra kl., udseende) – gælder til næste starttid; før den første gælder den sidste (natten går over midnat)
TIDER = [(6, "morgen"), (10, "dag"), (17, "aften"), (23, "nat")]
# December: nissehue i stedet for disse tider (morgen, aften og nat beholder deres udseende, så skiftet stadig kan ses)
JUL_MAANEDER = [12]
JUL_ERSTATTER = ["dag"]
UDTRYK = ["leder", "undskyld", "nysgerrig", "jubel"]
# 3.58.0: levende Buddy – animerede WebP (looper) lavet ud fra Veo-klippene med scripts/lav_buddy_levende.py (Jesper 12. dec.)
# hvile/vink/sover/jul: Buddys startskærm · tale: afsnittet om Buddy · taenk/undskyld/jubel/wow: udtrykkene · hjerte: Plex watchlist · tommel: "Buddy anbefaler"
LEVENDE = ["hvile", "vink", "taenk", "tale", "undskyld", "jubel", "wow", "hjerte", "sover", "jul", "tommel"]


def filer():
    return sorted(f for f in os.listdir(MAPPE) if f.endswith(".webp")) if os.path.isdir(MAPPE) else []


def _version():
    h = hashlib.sha1()
    for f in filer():
        h.update(f.encode())
        with open(os.path.join(MAPPE, f), "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()[:10]


def til_guiden_js():
    """Det, guiden skal bruge: tider og adresser (med mærke, så nye billeder bruges med det samme)."""
    v = _version()
    navne = [n for _, n in TIDER] + ["jul"]
    url = lambda n: "/buddy/%s.webp?v=%s" % (n, v)
    fil = set(filer())
    # 3.53.0: blink og tale findes kun for nogle tider (nat har lukkede øjne, aften 3D-briller) – ellers bruges grundbilledet
    ekstra = lambda grund, n, slut: url("%s-%s-%s" % (grund, n, slut)) if "%s-%s-%s.webp" % (grund, n, slut) in fil else url("%s-%s" % (grund, n))
    return {"tider": [[h, n] for h, n in TIDER], "jul": JUL_MAANEDER, "jul_erstatter": JUL_ERSTATTER,
            "av": {n: url("av-" + n) for n in navne}, "stor": {n: url("stor-" + n) for n in navne},
            "blink": {n: ekstra("av", n, "blink") for n in navne}, "tal": {n: ekstra("av", n, "tal") for n in navne},
            "storblink": {n: ekstra("stor", n, "blink") for n in navne},
            "hoved": {n: url("hoved-" + n) for n in navne}, "hovedblink": {n: ekstra("hoved", n, "blink") for n in navne},
            "hovedtal": {n: ekstra("hoved", n, "tal") for n in navne},   # 3.53.1: knappen "Spørg Buddy"
            "udtryk": {n: url("udtryk-" + n) for n in UDTRYK},
            "lev": {n: url("lev-" + n) for n in LEVENDE if "lev-%s.webp" % n in fil}}
