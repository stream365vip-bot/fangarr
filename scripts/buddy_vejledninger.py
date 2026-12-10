"""Laver app/buddy/vejledninger.json ud fra guidens tekst (nyt-login/guide.html), så Buddy kan slå op i vejledningerne.
Fangarrs container har ikke guidens fil, derfor ligger udtrækket i repoet. Kør igen, når guidens tekst ændres:
    python3 scripts/buddy_vejledninger.py
Testen test_64 fejler, hvis udtrækket ikke passer til guiden."""
import html
import json
import pathlib
import re

ROD = pathlib.Path(__file__).resolve().parent.parent
MAX = 1400
MAX_BUDDY = 2600        # afsnittet om Buddy skal med i sin helhed, også "Det kan Buddy ikke" og "Godt at vide"


def _ren(s):
    s = re.sub(r"(?is)<(script|style|svg|table|button)\b.*?</\1>", " ", s)
    s = re.sub(r"(?i)</(li|p|h3|h4|summary|div)>", ". ", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    s = re.sub(r"\s+", " ", s)
    return re.sub(r"(\s*\.){2,}", ".", s).replace(" .", ".").strip(" .")


def udtraek(tekst):
    ud = []
    for m in re.finditer(r'(?is)<section id="([a-z0-9-]+)"[^>]*>(.*?)</section>', tekst):
        sid, krop = m.group(1), m.group(2)
        h2 = re.search(r"(?is)<h2[^>]*>(.*?)</h2>", krop)
        if not h2 or sid in ("oevrigt", "anbefalet"):
            continue
        faq = list(re.finditer(r"(?is)<details><summary>(.*?)</summary>(.*?)</details>", krop))
        if sid == "hjaelp" and faq:
            for i, f in enumerate(faq):
                ud.append({"id": "hjaelp-%d" % (i + 1), "sted": "#hjaelp", "overskrift": _ren(f.group(1)), "tekst": _ren(f.group(2))[:MAX]})
            continue
        t = _ren(krop.replace(h2.group(0), " "))
        ud.append({"id": sid, "sted": "#" + sid, "overskrift": _ren(h2.group(1)), "tekst": t[:MAX_BUDDY if sid == "buddy" else MAX]})
    return ud


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROD / "nyt-login"))
    import buddy_kan                                    # 3.51.0: afsnittet "Spørg Buddy" skrives ud fra listen i nyt-login/buddy_kan.py
    gf = ROD / "nyt-login" / "guide.html"
    gf.write_text(buddy_kan.saet_i_guiden(gf.read_text(encoding="utf-8")), encoding="utf-8")
    data = udtraek(gf.read_text(encoding="utf-8"))
    (ROD / "app" / "buddy" / "vejledninger.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(data), "afsnit ·", sum(len(x["tekst"]) for x in data), "tegn")
