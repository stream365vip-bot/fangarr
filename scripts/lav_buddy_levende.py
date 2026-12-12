"""Levende Buddy-ikoner til guiden: animerede WebP med gennemsigtig baggrund ud fra Veo-klippene (12. dec. 2026).
Hvert klip skæres til en firkant om Buddy (samme firkant hele klippet), 10 billeder/s, og looper.
python3 lav_ikoner.py <ud-mappe> [px]"""
import subprocess
import sys

import cv2
import numpy as np
from PIL import Image

KLIP = "/home/claude/buddy-ai/klip/%s.mp4"
FPS = 8


def laes(navn):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", KLIP % navn, "-vf", "fps=%d,scale=960:540" % FPS, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                       capture_output=True, check=True).stdout
    n = len(p) // (960 * 540 * 3)
    return np.frombuffer(p[:n * 960 * 540 * 3], np.uint8).reshape(n, 540, 960, 3)


def noegle(f):
    f = f.astype(np.float32)
    b, g, r = f[..., 0], f[..., 1], f[..., 2]
    a = np.clip(1 - (np.minimum(r, b) - g - 60) / 90, 0, 1)
    a = cv2.GaussianBlur(a, (3, 3), 0)
    spill = np.clip(np.minimum(r, b) - g - 20, 0, None) * (a < .99)
    f[..., 0] -= spill * .6
    f[..., 2] -= spill * .6
    return np.clip(f, 0, 255), a


def lav(navn, ud, px, kun_buddy=True):
    billeder = laes(navn)
    keyed = []
    for f in billeder:
        rgb, a = noegle(f)
        keyed.append((rgb.astype(np.uint8), a.astype(np.float16)))
    # fælles firkant: Buddy (store sammenhængende flader), ikke løse popcorn/snefnug
    x0, y0, x1, y1 = 960, 540, 0, 0
    for _, a in keyed:
        m = (a > .5).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(m)
        for i in range(1, n):
            if st[i, 4] > 5000:
                x, y, w, h = st[i, :4]
                x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x + w), max(y1, y + h)
    side = int(max(x1 - x0, y1 - y0) * 1.06)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    bx, by = cx - side // 2, cy - side // 2
    rammer = []
    for rgb, a in keyed:
        stor = np.zeros((side, side, 4), np.float32)
        sx0, sy0 = max(0, bx), max(0, by)
        sx1, sy1 = min(960, bx + side), min(540, by + side)
        stor[sy0 - by:sy1 - by, sx0 - bx:sx1 - bx, :3] = rgb[sy0:sy1, sx0:sx1]
        stor[sy0 - by:sy1 - by, sx0 - bx:sx1 - bx, 3] = a[sy0:sy1, sx0:sx1].astype(np.float32) * 255
        lille = cv2.resize(stor, (px, px), interpolation=cv2.INTER_AREA)
        rammer.append(Image.fromarray(cv2.cvtColor(np.clip(lille, 0, 255).astype(np.uint8), cv2.COLOR_BGRA2RGBA)))
    sti = "%s/%s.webp" % (ud, navn)
    rammer[0].save(sti, save_all=True, append_images=rammer[1:], duration=1000 // FPS, loop=0, quality=50, method=6, minimize_size=True, allow_mixed=True)
    return sti, rammer[0]


if __name__ == "__main__":
    ud = sys.argv[1]
    px = int(sys.argv[2]) if len(sys.argv) > 2 else 320
    for navn in sys.argv[3:]:
        sti, _ = lav(navn, ud, px)
        print(sti)
