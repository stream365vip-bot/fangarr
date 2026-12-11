"""Fangarr 3.52.0 (3.53.0: blink og tale): laver Buddys figurer (popcorn-maskotten) til guiden ud fra de frie PNG-filer.

Brug:  python3 scripts/lav_buddy_figurer.py <mappe med de frie PNG-filer>
Mappen er "Popcorn-maskot frie PNG" (01-master.png … 26-jul.png, 2048×2048 med gennemsigtig baggrund).
Filerne lægges i nyt-login/buddy/ som WebP. Hvilken figur der bruges hvornår, står i nyt-login/buddy_figur.py.
Kræver opencv-python-headless og numpy (kun når billederne laves – ikke i guiden).
"""
import os
import sys

import cv2
import numpy as np

UD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "nyt-login", "buddy")
BAGGRUND = (47, 53, 36)          # #24352F (BGR) – den mørke mint-cirkel bag avataren (udgave B, valgt 11. dec.)

# avatar (runde): tid på dagen -> figur. "dag" er nærbilledet (udgave B); de andre skæres ud af hele figurer.
# 3.53.0: "dag" bruger masteren (01), så blink (02) og tale (03) passer præcist oven på – nærbilledet (15) har ingen blink/tale.
AVATAR = {"morgen": "24-morgen", "dag": "01-master", "aften": "12-3d-briller", "nat": "25-nat", "jul": "26-jul"}
STOR = {"morgen": "24-morgen", "dag": "01-master", "aften": "19-sidder", "nat": "25-nat", "jul": "26-jul"}
# blink og tale: lagt oven på grundbilledet og skåret med grundbilledets udsnit (de er tegnet ud fra det og flugter præcist)
BLINK = {"dag": "02-blink", "morgen": "27-morgen-blink", "jul": "29-jul-blink"}
TALE = {"dag": "03-taler", "morgen": "28-morgen-taler", "jul": "30-jul-taler"}
UDTRYK = {"leder": "06-leder", "undskyld": "14-undskyld", "nysgerrig": "05-nysgerrig", "jubel": "07-jubel"}
HUE = {"25-nat", "26-jul"}       # figurer med hue: bredere udsnit, så huen kommer med


def laes(mappe, navn):
    im = cv2.imread(os.path.join(mappe, navn + ".png"), cv2.IMREAD_UNCHANGED)
    if im is None or im.shape[2] != 4:
        sys.exit("mangler eller er ikke gennemsigtig: %s.png" % navn)
    return im


def ansigt(im, navn, kilde=None):
    """Øverste del af figuren (popcorn og ansigt) som kvadrat. kilde: grundbilledet, hvis udsnit skal flugte med det."""
    if navn == "15-naerbillede":
        return im
    ys, _ = np.where((kilde if kilde is not None else im)[..., 3] > 30)
    x0, x1 = (430, 1590) if navn in HUE else (540, 1510)
    w, y0 = x1 - x0, max(0, ys.min() - 10)
    ud = np.zeros((w, w, 4), np.uint8)
    y1 = min(y0 + w, im.shape[0])
    ud[: y1 - y0] = im[y0:y1, x0:x1]
    return ud


def hoved(im, navn, kilde=None):
    """3.53.1: hoved og overkrop uden cirkel (4:5) til knappen "Spørg Buddy", hvor popcornene stikker op over kanten.
    Bredden følger figuren (kaffekop og 3D-briller kommer med), og bunden skæres af knappens kant i guiden."""
    k = kilde if kilde is not None else im
    ys, _ = np.where(k[..., 3] > 30)
    x0, x1 = (430, 1590) if navn in HUE else (540, 1510)
    y0 = max(0, ys.min() - 10)
    y1 = min(y0 + int((x1 - x0) * 1.25), im.shape[0])
    _, xs = np.where(k[y0:y1, :, 3] > 30)
    x0, x1 = max(0, xs.min() - 10), min(im.shape[1], xs.max() + 11)
    w = max(x1 - x0, -(-(y1 - y0) * 4 // 5))
    h = max(w * 5 // 4, y1 - y0)
    ud = np.zeros((h, w, 4), np.uint8)
    o = (w - (x1 - x0)) // 2
    ud[h - (y1 - y0):, o:o + x1 - x0] = im[y0:y1, x0:x1]
    return ud


def lille(im, bredde):
    h = round(im.shape[0] * bredde / im.shape[1])
    return cv2.resize(im, (bredde, h), interpolation=cv2.INTER_AREA)


def avatar(f, px):
    s = 1024
    b = np.zeros((s, s, 4), np.uint8)
    cv2.circle(b, (s // 2, s // 2), s // 2 - 6, BAGGRUND + (255,), -1, cv2.LINE_AA)
    inner = cv2.resize(f, (int(s * .86), int(s * .86)), interpolation=cv2.INTER_AREA)
    o, y = (s - inner.shape[1]) // 2, s - inner.shape[0]
    roi = b[y:, o:o + inner.shape[1]]
    a = inner[..., 3:4] / 255.0
    roi[..., :3] = (inner[..., :3] * a + roi[..., :3] * (1 - a)).astype(np.uint8)
    m = np.zeros((s, s), np.uint8)
    cv2.circle(m, (s // 2, s // 2), s // 2 - 6, 255, -1, cv2.LINE_AA)
    b[..., 3] = m
    return mindre(b, px)


def tæt(im, kilde=None):
    """Figuren beskåret tæt (kvadrat med lidt luft). kilde: grundbilledet, hvis udsnit skal flugte med det."""
    ys, xs = np.where((kilde if kilde is not None else im)[..., 3] > 20)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    s = int(max(x1 - x0, y1 - y0) * 1.04)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    ud = np.zeros((s, s, 4), np.uint8)
    X0, Y0 = cx - s // 2, cy - s // 2
    sx0, sy0, sx1, sy1 = max(X0, 0), max(Y0, 0), min(X0 + s, im.shape[1]), min(Y0 + s, im.shape[0])
    ud[sy0 - Y0:sy1 - Y0, sx0 - X0:sx1 - X0] = im[sy0:sy1, sx0:sx1]
    return ud


def mindre(im, px):
    r = cv2.resize(im, (px, px), interpolation=cv2.INTER_AREA)
    if px <= 128:
        bl = cv2.GaussianBlur(r[..., :3], (0, 0), 0.8)
        r[..., :3] = cv2.addWeighted(r[..., :3], 1.4, bl, -0.4, 0)
    return r


def gem(navn, im):
    sti = os.path.join(UD, navn + ".webp")
    cv2.imwrite(sti, im, [cv2.IMWRITE_WEBP_QUALITY, 88])
    print("%-22s %5.1f kB" % (navn + ".webp", os.path.getsize(sti) / 1024))


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    mappe = sys.argv[1]
    os.makedirs(UD, exist_ok=True)
    for f in os.listdir(UD):
        if f.endswith(".webp"):
            os.remove(os.path.join(UD, f))
    for tid, navn in AVATAR.items():
        gem("av-" + tid, avatar(ansigt(laes(mappe, navn), navn), 128))
        gem("hoved-" + tid, lille(hoved(laes(mappe, navn), navn), 128))
    for tid, navn in STOR.items():
        gem("stor-" + tid, mindre(tæt(laes(mappe, navn)), 320))
    for tid in BLINK:
        a0, s0 = laes(mappe, AVATAR[tid]), laes(mappe, STOR[tid])
        b, t = laes(mappe, BLINK[tid]), laes(mappe, TALE[tid])
        gem("av-%s-blink" % tid, avatar(ansigt(b, AVATAR[tid], a0), 128))
        gem("av-%s-tal" % tid, avatar(ansigt(t, AVATAR[tid], a0), 128))
        gem("stor-%s-blink" % tid, mindre(tæt(b, s0), 320))
        gem("hoved-%s-blink" % tid, lille(hoved(b, AVATAR[tid], a0), 128))
        gem("hoved-%s-tal" % tid, lille(hoved(t, AVATAR[tid], a0), 128))
    for u, navn in UDTRYK.items():
        gem("udtryk-" + u, mindre(tæt(laes(mappe, navn)), 192))


if __name__ == "__main__":
    main()
