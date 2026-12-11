"""Fangarr 3.54.0: Stream365's logo (B1, valgt af Jesper 11. dec. 2026) – tre bølger, der er tykke på midten og spidse i enderne:
mint, mint og rav. Laver bølgerne alene (logo-boelger.svg, bruges foran "Stream365" i guiden) og app-ikonet i alle størrelser.
Kør igen, hvis formen eller farverne ændres:  python3 scripts/lav_logo.py   (kræver rsvg-convert og Pillow)"""
import io
import math
import os
import subprocess

from PIL import Image

UD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "nyt-login", "ikoner")
FARVER = ("#58D9AE", "#46BE98", "#F2B84B")       # mint, mint, rav
BG_TOP, BG_BUND = "#161A1F", "#0B0C0E"


def boelge(x0, y0, w, amp, tyk, n=96, kraft=0.75):
    op, ned = [], []
    for i in range(n + 1):
        u = i / n
        x = x0 + u * w
        y = y0 - amp * math.cos(2 * math.pi * (u - 0.28))
        dy = amp * 2 * math.pi * math.sin(2 * math.pi * (u - 0.28)) / w
        L = math.hypot(1, dy)
        nx, ny = -dy / L, 1 / L
        t = tyk / 2 * max(0.06, math.sin(math.pi * u)) ** kraft
        op.append((x - nx * t, y - ny * t))
        ned.append((x + nx * t, y + ny * t))
    return "M" + " L".join("%.1f %.1f" % p for p in op + ned[::-1]) + "Z"


STIER = [boelge(4, 18 + i * 24, 92, 6.5, 11.5) for i in range(3)]          # i en 100×80-boks
BOELGER = "".join('<path d="%s" fill="%s"/>' % (p, f) for p, f in zip(STIER, FARVER))


def ikon_svg(rund=True, skala=1.04, ind=(8, 14)):
    """App-ikonet: mørk flade med bølgerne. rund=False giver en fuld firkant (Apple og Android runder selv hjørnerne)."""
    rx = 27 if rund else 0
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120"><defs><linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">'
            '<stop offset="0" stop-color="%s"/><stop offset="1" stop-color="%s"/></linearGradient></defs>'
            '<rect width="120" height="120" rx="%d" fill="url(#bg)"/><g transform="translate(%g %g) scale(%g)">%s</g></svg>') % (
        BG_TOP, BG_BUND, rx, ind[0], ind[1], skala, BOELGER)


def png(svg, px):
    r = subprocess.run(["rsvg-convert", "-w", str(px), "-h", str(px)], input=svg.encode(), capture_output=True, check=True)
    return Image.open(io.BytesIO(r.stdout)).convert("RGBA")


def main():
    os.makedirs(UD, exist_ok=True)
    gem = lambda navn, data: open(os.path.join(UD, navn), "w" if isinstance(data, str) else "wb").write(data)
    gem("logo-boelger.svg", '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 80">%s</svg>' % BOELGER)
    gem("favicon.svg", ikon_svg())
    png(ikon_svg(), 512).save(os.path.join(UD, "icon-512.png"))
    png(ikon_svg(), 192).save(os.path.join(UD, "icon-192.png"))
    fuld = ikon_svg(rund=False)
    png(fuld, 180).convert("RGB").save(os.path.join(UD, "apple-touch-icon.png"))
    maske = ikon_svg(rund=False, skala=.72, ind=(24, 31))                  # Android: bølgerne inden for den sikre cirkel
    png(maske, 512).convert("RGB").save(os.path.join(UD, "icon-maskable-512.png"))
    png(ikon_svg(), 32).save(os.path.join(UD, "favicon-32.png"))
    png(ikon_svg(), 48).save(os.path.join(UD, "favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)])
    print("Lavet i", os.path.normpath(UD))


if __name__ == "__main__":
    main()
