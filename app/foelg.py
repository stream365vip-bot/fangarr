"""Find og ønsk – "Giv mig besked" og kalenderen (Fangarr 2.14.0).

- Kunden kan følge en titel, der ikke kan ønskes endnu (ikke udkommet, kommer af sig selv, på vej, eller ikke fundet hos
  kilderne). Status vises i guidens kalender og i Min konto – der sendes ingen beskeder uden om Jesper (ingen Telegram).
- Status regnes ud, når kunden kigger (details + Prowlarr-hukommelsen), husket 1 time pr. titel. Titler, der kan ønskes,
  lægges i Prowlarr-køen (kunde 0, rækken "foelg"), så baggrundsjobbet holder øje med dem.
- En titel, der har ligget i Plex i 14 dage, fjernes af sig selv fra listen.
"""
import datetime
import time

from . import find, kunder

MAX_PER_CUSTOMER = 50
_ST = {}


def init():
    kunder.run("CREATE TABLE IF NOT EXISTS f_follow (uid INTEGER, kind TEXT, tmdb INTEGER, title TEXT, created TEXT, plex_since TEXT,"
               " PRIMARY KEY (uid, kind, tmdb))")
    try:   # 2.20.0: hvornår titlen kunne ønskes – til klokken i guiden
        kunder.run("ALTER TABLE f_follow ADD COLUMN ready_since TEXT")
    except Exception:
        pass


def following(uid, kind, tmdb):
    return bool(kunder.one("SELECT 1 FROM f_follow WHERE uid=? AND kind=? AND tmdb=?", (int(uid), kind, int(tmdb))))


def toggle(uid, kind, tmdb, title, on):
    if kind not in ("movie", "tv"):
        raise ValueError
    if on:
        n = kunder.one("SELECT COUNT(*) n FROM f_follow WHERE uid=?", (int(uid),))["n"]
        if n >= MAX_PER_CUSTOMER and not following(uid, kind, tmdb):
            return False
        kunder.run("INSERT OR IGNORE INTO f_follow (uid, kind, tmdb, title, created) VALUES (?,?,?,?,?)",
                   (int(uid), kind, int(tmdb), str(title or "")[:120], find._iso(find._now())))
    else:
        kunder.run("DELETE FROM f_follow WHERE uid=? AND kind=? AND tmdb=?", (int(uid), kind, int(tmdb)))
    return True


def _dk(d):
    m = ["jan.", "feb.", "mar.", "apr.", "maj", "jun.", "jul.", "aug.", "sep.", "okt.", "nov.", "dec."]
    return f"{d.day}. {m[d.month - 1]}" + (f" {d.year}" if d.year != datetime.date.today().year else "")


def status(kind, tmdb):
    """{'text', 'date', 'ready', 'plex', 'title', 'poster', 'year'} – husket 1 time."""
    key = (kind, int(tmdb))
    hit = _ST.get(key)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    d = find.details(kind, int(tmdb))
    st, today = d.get("state"), datetime.date.today()
    date = None
    if kind == "movie":
        dd = d.get("dates") or {}
        date = find._date(dd.get("digital")) or find._date(dd.get("theatrical"))
    elif d.get("next"):
        date = find._date(d["next"].get("date"))
    out = {"title": d.get("title") or "", "year": d.get("year") or "", "poster": (d.get("poster") or "").replace("/w342/", "/w185/"),
           "ready": False, "plex": False, "date": date.isoformat() if date and date >= today else None}
    if st == "plex":
        out.update(text="Ligger i Plex", plex=True)
    elif st == "delvist":
        out.update(text="Delvist i Plex", plex=True)
    elif st in ("mine", "paavej"):
        out["text"] = "På vej til Stream365"
    elif st == "auto":
        out["text"] = ("Kommer af sig selv " + _dk(date)) if date and date >= today else "Kommer af sig selv"
    elif st == "ikke_udkommet":
        out["text"] = ("Udkommer " + _dk(date)) if date else "Ikke udkommet endnu"
    else:   # kan
        row = kunder.one("SELECT found FROM f_avail WHERE key=?", (f"{kind}:{int(tmdb)}",))
        if row and row["found"]:
            out.update(text="Kan ønskes nu", ready=True)
        else:
            out["text"] = "Kan ikke skaffes endnu – vi leder" if row else "Vi tjekker, om den kan skaffes"
            kunder.run("INSERT OR IGNORE INTO f_sugg (uid, row, kind, tmdb, title, year, poster, genres, seed, score, sub)"
                       " VALUES (0,'foelg',?,?,?,?,?,'[]','',4,'')", (kind, int(tmdb), out["title"], out["year"], out["poster"]))
    _ST[key] = (time.time(), out)
    return out


def items(uid):
    """Kundens fulgte titler med status, sorteret: klar først, så efter dato."""
    out = []
    now = find._now()
    for r in kunder.rows("SELECT * FROM f_follow WHERE uid=? ORDER BY created DESC", (int(uid),)):
        try:
            s = status(r["kind"], r["tmdb"])
        except Exception:
            s = {"title": r["title"], "year": "", "poster": "", "text": "Kan ikke hentes lige nu", "ready": False, "plex": False, "date": None}
        if s["ready"] and not r["ready_since"]:
            kunder.run("UPDATE f_follow SET ready_since=? WHERE uid=? AND kind=? AND tmdb=?", (find._iso(now), int(uid), r["kind"], r["tmdb"]))
        if s["plex"]:
            since = find._parse(r["plex_since"])
            if not since:
                kunder.run("UPDATE f_follow SET plex_since=? WHERE uid=? AND kind=? AND tmdb=?", (find._iso(now), int(uid), r["kind"], r["tmdb"]))
            elif (now - since).days >= 14:
                kunder.run("DELETE FROM f_follow WHERE uid=? AND kind=? AND tmdb=?", (int(uid), r["kind"], r["tmdb"]))
                continue
        out.append({"type": r["kind"], "id": r["tmdb"], **s})
    out.sort(key=lambda x: (0 if x["ready"] or x["plex"] else 1, x["date"] or "9999"))
    return out


def events(uid, days=14):
    """2.20.0: til klokken – fulgte titler, der er blevet til at ønske eller er kommet i Plex (seneste 14 dage)."""
    items(uid)   # opdaterer ready_since/plex_since
    cut = find._now() - datetime.timedelta(days=days)
    out = []
    for r in kunder.rows("SELECT * FROM f_follow WHERE uid=?", (int(uid),)):
        t = r["title"] or "En titel, du følger"
        p, rd = find._parse(r["plex_since"]), find._parse(r["ready_since"])
        if p and p > cut:
            out.append({"id": f"foelg:{r['kind']}:{r['tmdb']}:plex", "kind": "foelg", "title": f"{t} ligger nu i Plex", "text": "Fra din kalender", "at": find._iso(p),
                        "act": {"type": r["kind"], "id": r["tmdb"]}})
        elif rd and rd > cut:
            out.append({"id": f"foelg:{r['kind']}:{r['tmdb']}:kan", "kind": "foelg", "title": f"{t} kan ønskes nu", "text": "Fra din kalender", "at": find._iso(rd),
                        "act": {"type": r["kind"], "id": r["tmdb"]}})
    return out
