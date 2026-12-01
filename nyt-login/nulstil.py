"""Nulstil én Plex-kontos spor i guiden (3.3.7). Uden --udfoer vises kun, hvad der findes.

    docker exec nyt python nulstil.py <Plex-id>
    docker exec nyt python nulstil.py <Plex-id> --udfoer

Sletter kontoen fra: accepteret.json (reglerne skal accepteres igen ved næste besøg), indstillinger.json
(udseende, "Ny bruger" skjult, læste nyheder, klokken, fjernede beskeder/ønsker) og guidens statistik (statistik/*.jsonl).
Kopi af filerne lægges først i /config/backup-nulstil-<tid>/ (på feeder: /opt/nyt/data/backup-nulstil-<tid>/).
"""
import datetime
import json
import os
import shutil
import sys

DATA_DIR = os.environ.get("DATA_DIR", "/config")
STAT_DIR = os.environ.get("STAT_DIR") or os.path.join(DATA_DIR, "statistik")
FILES = [os.path.join(DATA_DIR, "accepteret.json"), os.path.join(DATA_DIR, "indstillinger.json"), os.path.join(STAT_DIR, "accepteret.json")]


def _load(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 1
    uid, go = str(args[0]), "--udfoer" in argv
    found = []
    for p in FILES:
        d = _load(p)
        if isinstance(d, dict) and uid in d:
            found.append(p)
            print(f"{p}: {json.dumps(d[uid], ensure_ascii=False)[:160]}")
    stat = []
    if os.path.isdir(STAT_DIR):
        for fn in sorted(os.listdir(STAT_DIR)):
            if fn.endswith(".jsonl"):
                with open(os.path.join(STAT_DIR, fn), encoding="utf-8") as f:
                    n = sum(1 for line in f if f'"uid": "{uid}"' in line)
                if n:
                    stat.append((fn, n))
    print(f"Statistik: {sum(n for _, n in stat)} hændelser i {len(stat)} dage")
    if not found and not stat:
        print("Guiden har intet gemt om den Plex-konto.")
        return 0
    if not go:
        print("\nIntet er ændret. Kør igen med --udfoer for at nulstille.")
        return 0
    bak = os.path.join(DATA_DIR, "backup-nulstil-" + datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S"))
    os.makedirs(bak, exist_ok=True)
    for p in found + [os.path.join(STAT_DIR, fn) for fn, _ in stat]:
        shutil.copy2(p, os.path.join(bak, os.path.basename(os.path.dirname(p)) + "-" + os.path.basename(p)))
    for p in found:
        d = _load(p)
        d.pop(uid, None)
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(p + ".tmp", p)
    for fn, _ in stat:
        p = os.path.join(STAT_DIR, fn)
        with open(p, encoding="utf-8") as f:
            keep = [line for line in f if f'"uid": "{uid}"' not in line]
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            f.writelines(keep)
        os.replace(p + ".tmp", p)
    print(f"Nulstillet. Kopi af filerne: {bak}")
    print("Husk at logge ud af guiden på de enheder, hvor kontoen er logget ind.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
