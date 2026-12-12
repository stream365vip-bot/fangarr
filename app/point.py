"""Stream-point (Fangarr 3.0.0) – ønsker koster point i stedet for pakker med et antal ønsker pr. 30 dage.

Jespers beslutninger 1. dec. 2026 (se claude/pointmodel.md i projektet):
- 1 point = 10 øre. Film 0,565 point pr. minut, serier 0,141 point pr. minut (fra 3.1.0 – før 0,282) (kun manglende afsnit), rundet op til helt point.
- Højst 250 point pr. sæson. Flere sæsoner i samme ønske: 2 sæsoner 5 %, 3 sæsoner 8 %, 4 eller flere 12 %.
- Pakker: 250 point 25 kr., 500 point 45 kr., 1.000 point 85 kr., 2.000 point 150 kr. Pointene udløber aldrig og kan ikke
  veksles til penge.
- Enkeltkøb af én film/sæson(er): pointprisen i kr. + 10 %.
- Køb lægges oven i kundens næste betaling (én linje pr. køb). Intet maksimum.
- Familie ("Egen") ønsker fortsat ubegrænset uden point.
- Skiftet: de gamle pakker stoppes fra næste betaling, ubrugte ønsker omregnes til point + 25 % (film 55, sæson 199),
  og alle aktive kunder får velkomstpoint. Kunden får besked i guidens klokke.

Alle tal kan rettes i Fangarr › Kunder › Seerr-ønsker › Stream-point. Pointkontoen er tabellen p_ledger: hver række er én
bevægelse (køb, brug, fortryd, gave, velkomst, omregning, ret). Saldo = summen af delta for rækker, der ikke er fortrudt.
"""
import datetime
import json
import math
import os
import sqlite3
import threading

from fastapi import APIRouter, HTTPException, Request

from . import kunder

router = APIRouter(prefix="/api/konto/find")   # til guiden (med nøglen, se kob._check)
admin = APIRouter(prefix="/api/point")         # til Fangarr (bag Authelia)
D = {}   # udfyldes af main.py: db, telegram, now, kv_get, kv_set, log, data_dir

DEFAULTS = {
    "on": False,                 # Stream-point i guiden (slås til af skiftet)
    "point_kr": 0.10,            # 1 point = 10 øre
    "film_ppm": 0.565,           # point pr. minut film (1,41 øre × faktor 4 ÷ 10 øre)
    "tv_ppm": 0.141,             # point pr. minut serie (1,41 øre × faktor 1 ÷ 10 øre – Jesper 1. dec. kl. 10:44: "sæt ned med en faktor")
    "season_cap": 250,           # højst så mange point pr. sæson
    "season_disc": [[2, 5], [3, 8], [4, 12]],   # [antal sæsoner, rabat %] – den højeste, der passer, gælder
    "packages": [{"points": 250, "price": 25}, {"points": 500, "price": 45}, {"points": 1000, "price": 85}, {"points": 2000, "price": 150}],
    "single_pct": 10,            # enkeltkøb: pointprisen i kr. + 10 %
    "welcome": 100,              # velkomstpoint ved skiftet
    "convert_film": 55,          # et ubrugt filmønske er så mange point …
    "convert_tv": 199,           # … og et sæsonønske så mange
    "convert_pct": 25,           # + 25 % oveni ved skiftet
    "film_default": 100,         # minutter, når TMDB ikke kender spilletiden
    "ep_default": 45,
    "switched_at": None,
    "bell_hide": [],             # 3.3.1: beskeder i guidens klokke, Jesper har fjernet (velkomst, omregning, gave, koeb)
}
KINDS = {"koeb": "Køb", "enkeltkoeb": "Enkeltkøb", "brug": "Ønske", "fortryd": "Fortrudt ønske", "gave": "Gave",
         "velkomst": "Velkomstpoint", "omregning": "Ønsker omregnet", "ret": "Rettelse"}
_lock = threading.Lock()


def setup(**deps):
    D.update(deps)


def now():
    return D["now"]() if D.get("now") else datetime.datetime.now()


def iso(dt=None):
    return (dt or now()).isoformat(timespec="seconds")


def init():
    kunder.run("CREATE TABLE IF NOT EXISTS p_ledger (id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER, plex_user_id INTEGER,"
               " delta INTEGER DEFAULT 0, kind TEXT, text TEXT DEFAULT '', request_id INTEGER, amount REAL DEFAULT 0,"
               " adjust_id INTEGER, charge_id INTEGER, created TEXT, undone INTEGER DEFAULT 0, points INTEGER DEFAULT 0)")
    kunder.run("CREATE INDEX IF NOT EXISTS p_ledger_c ON p_ledger (customer_id)")
    kunder.run("CREATE INDEX IF NOT EXISTS p_ledger_r ON p_ledger (request_id)")
    try:     # 3.1.0: serier fra faktor 2 til faktor 1 (Jesper 1. dec.) – også hvis prisen er gemt i Fangarr
        cur = D["kv_get"]("point_settings", {}) or {}
        if not cur.get("v310"):
            if abs(float(cur.get("tv_ppm", 0.141)) - 0.282) < 1e-9:
                cur["tv_ppm"] = 0.141
            cur["v310"] = True
            D["kv_set"]("point_settings", cur)
    except Exception:
        pass


def settings():
    s = json.loads(json.dumps(DEFAULTS))
    s.update(D["kv_get"]("point_settings", {}) or {}) if D.get("kv_get") else None
    return s


def on():
    try:
        return bool(settings()["on"])
    except Exception:
        return False


# ---------------------------------------------------------------- priser

def pts(v):
    """Point rundet op til helt point (mindst 1)."""
    return max(1, int(math.ceil(round(float(v), 6))))


def kr(points, s=None):
    s = s or settings()
    return round(points * float(s["point_kr"]), 2)


def single_kr(points, s=None):
    s = s or settings()
    return round(points * float(s["point_kr"]) * (1 + float(s["single_pct"]) / 100), 2)


def film_points(runtime, s=None):
    s = s or settings()
    return pts((runtime or s["film_default"]) * float(s["film_ppm"]))


def ep_runtime(d, s=None):
    s = s or settings()
    try:
        return int(d.get("ep_runtime") or 0) or int(s["ep_default"])
    except (TypeError, ValueError):
        return int(s["ep_default"])


def season_points(season, rt, s=None):
    """Én sæson: kun de afsnit, der mangler i Plex, tæller. Returnerer (point, point pr. afsnit, manglende afsnit)."""
    s = s or settings()
    total = int(season.get("episodes") or 0)
    missing = max(1, total - int(season.get("inplex") or 0)) if total else 1
    raw = missing * rt * float(s["tv_ppm"])
    p = min(int(s["season_cap"]), pts(raw))
    return p, round(p / missing, 1), missing


def disc_pct(n, s=None):
    s = s or settings()
    best = 0
    for k, v in s["season_disc"]:
        if n >= int(k):
            best = max(best, float(v))
    return best


def price(d, seasons=None, s=None):
    """Pris for et ønske: {'points', 'before', 'disc', 'single_kr', 'kr'}."""
    s = s or settings()
    if d["type"] == "movie":
        p = film_points(d.get("runtime"), s)
        return {"points": p, "before": p, "disc": 0, "kr": kr(p, s), "single_kr": single_kr(p, s)}
    rt = ep_runtime(d, s)
    by = {x["n"]: x for x in d.get("seasons") or []}
    before = sum(season_points(by[n], rt, s)[0] for n in seasons or [] if n in by)
    dp = disc_pct(len(seasons or []), s)
    p = pts(before * (1 - dp / 100)) if before else 0
    return {"points": p, "before": before, "disc": dp, "kr": kr(p, s), "single_kr": single_kr(p, s)}


def card_info(c, d):
    """Det, guiden skal bruge på titelkortet i pointtilstand."""
    s = settings()
    out = {"balance": balance(c["id"]), "point_kr": s["point_kr"], "single_pct": s["single_pct"],
           "season_disc": s["season_disc"], "season_cap": s["season_cap"], "packages": s["packages"]}
    if d["type"] == "movie":
        out["film"] = film_points(d.get("runtime"), s)
    else:
        rt = ep_runtime(d, s)
        out["seasons"] = {str(x["n"]): dict(zip(("points", "per_ep", "missing"), season_points(x, rt, s)))
                          for x in d.get("seasons") or [] if x.get("state") == "kan"}
    return out


def typical(s=None):
    """Prisoversigten: en typisk film (96 min) og et typisk afsnit (44 min)."""
    s = s or settings()
    return {"film": film_points(96, s), "ep": round(44 * float(s["tv_ppm"]), 1)}


# ---------------------------------------------------------------- pointkontoen

def balance(cid):
    r = kunder.one("SELECT COALESCE(SUM(delta),0) n FROM p_ledger WHERE customer_id=? AND undone=0", (cid,))
    return int(r["n"] if r else 0)


def history(cid, n=30):
    out = []
    for r in kunder.rows("SELECT * FROM p_ledger WHERE customer_id=? ORDER BY id DESC LIMIT ?", (cid, n)):
        out.append({"id": r["id"], "kind": r["kind"], "label": KINDS.get(r["kind"], r["kind"]), "text": r["text"], "delta": r["delta"],
                    "points": r["points"], "amount": r["amount"], "created": r["created"], "undone": bool(r["undone"]),
                    "request_id": r["request_id"]})
    return out


def _add(con, cid, pid, delta, kind, text, rid=None, amount=0.0, aid=None, chid=None, points=None):
    return con.execute("INSERT INTO p_ledger (customer_id, plex_user_id, delta, kind, text, request_id, amount, adjust_id, charge_id, created, points)"
                       " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (cid, pid, int(delta), kind, str(text)[:300], rid, float(amount or 0), aid, chid, iso(), int(points if points is not None else abs(delta)))).lastrowid


def _tg(text):
    try:
        if D.get("telegram"):
            D["telegram"](text)
    except Exception:
        pass


def _event(cid, text):
    try:
        from . import beskeder
        beskeder.event(cid, "guide", text)
    except Exception:
        pass


def _n(v):
    return f"{int(v):,}".replace(",", ".")


def buy_package(c, acc, idx, source="guiden"):
    """Kunden køber en pointpakke – beløbet lægges på næste betaling, pointene virker med det samme."""
    from . import oensker
    s = settings()
    try:
        p = s["packages"][int(idx)]
    except (TypeError, ValueError, IndexError):
        raise HTTPException(400, "Vælg en pakke.") from None
    if c["kind"] == "egen":
        raise HTTPException(400, "Du kan allerede ønske ubegrænset.")
    nxt = oensker.next_payment(c)
    if not nxt:
        raise HTTPException(409, "Vi kan ikke se din næste betaling. Skriv til os, så hjælper vi.")
    text = f"Stream-point {_n(p['points'])} point"
    with oensker._lock:
        con = D["db"]()
        try:
            with con:
                aid, chid = oensker._add_adjust(con, c["id"], text, p["price"], nxt)
                lid = _add(con, c["id"], acc["plex_user_id"], int(p["points"]), "koeb", text, amount=float(p["price"]), aid=aid, chid=chid)
        finally:
            con.close()
    _event(c["id"], f"Købte {_n(p['points'])} Stream-point for {kunder._amount(p['price'])} kr. ({source})")
    _tg(f"🪙 Stream-point: {c['name']} købte {_n(p['points'])} point for {kunder._amount(p['price'])} kr. – lagt på næste betaling {kunder._day_text(nxt['date'])}.")
    if D.get("log"):
        D["log"].info("Stream-point: %s købte %s point (%s)", acc.get("name"), p["points"], source)
    return {"ok": True, "id": lid, "balance": balance(c["id"]), "points": int(p["points"]), "price": p["price"],
            "next_date": nxt["date"].isoformat()}


def can_pay(c, q, single):
    """Kan ønsket betales? Kaster 402 med detaljer, hvis der mangler point (guiden tilbyder så køb)."""
    from . import oensker
    if single:
        if not oensker.next_payment(c):
            raise HTTPException(409, "Vi kan ikke se din næste betaling, så enkeltkøb er ikke muligt. Skriv til os.")
        return
    bal = balance(c["id"])
    if bal < q["points"]:
        raise HTTPException(402, {"points": q["points"], "balance": bal, "need": q["points"] - bal, "single_kr": q["single_kr"]})


def charge(c, acc, q, rid, what, single):
    """Efter Seerr har modtaget ønsket: træk point – eller læg enkeltkøbet på næste betaling."""
    from . import oensker
    pid = acc["plex_user_id"]
    with oensker._lock:
        con = D["db"]()
        try:
            with con:
                if single:
                    nxt = oensker.next_payment(c)
                    text = f"Enkeltkøb: {what}"
                    aid, chid = oensker._add_adjust(con, c["id"], text, q["single_kr"], nxt)
                    _add(con, c["id"], pid, 0, "enkeltkoeb", text, rid=rid, amount=q["single_kr"], aid=aid, chid=chid, points=q["points"])
                else:
                    _add(con, c["id"], pid, -int(q["points"]), "brug", what, rid=rid)
        finally:
            con.close()
    if single:
        _tg(f"🪙 Stream-point: {c['name']} købte {what} for {kunder._amount(q['single_kr'])} kr. (enkeltkøb) – lagt på næste betaling.")


def _drop_adjust(con, row):
    """Fjern et tillæg fra næste betaling, hvis det ikke er anmodet eller betalt. True, hvis det lykkedes."""
    from . import oensker
    if row["charge_id"]:
        if not oensker._open_charge(con, row["charge_id"]):
            return False
        ch = con.execute("SELECT detail FROM k_charges WHERE id=?", (row["charge_id"],)).fetchone()
        det = json.loads(ch["detail"] or "{}")
        adj = det.get("adjust", [])
        i = next((k for k, a in enumerate(adj) if a.get("text") == row["text"] and abs(float(a.get("amount") or 0) - float(row["amount"])) < 0.01), None)
        if i is not None:
            adj.pop(i)
        con.execute("UPDATE k_charges SET detail=? WHERE id=?", (json.dumps(det, ensure_ascii=False), row["charge_id"]))
        oensker._recalc(con, row["charge_id"])
        con.execute("DELETE FROM k_adjust WHERE id=?", (row["adjust_id"],))
        return True
    a = con.execute("SELECT remaining FROM k_adjust WHERE id=?", (row["adjust_id"],)).fetchone()
    if a is not None and not a["remaining"]:
        return False
    con.execute("DELETE FROM k_adjust WHERE id=?", (row["adjust_id"],))
    return True


def refund(rid, what=""):
    """Kunden har fortrudt ønsket: pointene kommer tilbage. Et enkeltkøb fjernes fra næste betaling – er det allerede
    opkrævet, får kunden pointene i stedet. Returnerer en kort tekst eller ''."""
    from . import oensker
    row = kunder.one("SELECT * FROM p_ledger WHERE request_id=? AND kind IN ('brug','enkeltkoeb') AND undone=0 ORDER BY id DESC LIMIT 1", (rid,))
    if not row:
        return ""
    with oensker._lock:
        con = D["db"]()
        try:
            with con:
                con.execute("UPDATE p_ledger SET undone=1 WHERE id=?", (row["id"],))
                if row["kind"] == "brug":     # brug-rækken tæller ikke længere; fortryd-rækken er kun til historikken
                    _add(con, row["customer_id"], row["plex_user_id"], 0, "fortryd", what or row["text"], rid=rid, points=-int(row["delta"]))
                    return f"{_n(-int(row['delta']))} point givet tilbage"
                if _drop_adjust(con, row):
                    return f"enkeltkøbet ({kunder._amount(row['amount'])} kr.) er fjernet fra næste betaling"
                _add(con, row["customer_id"], row["plex_user_id"], int(row["points"]), "fortryd", (what or row["text"]) + " (enkeltkøb allerede opkrævet)", rid=rid)
                return f"{_n(row['points'])} point givet i stedet for enkeltkøbet"
        finally:
            con.close()


def give(cid, pid, points, text="", kind=None, sync_note=True):
    """Fangarr: giv (eller træk) point. Kunden får besked i guidens klokke, når der gives."""
    c = kunder.one("SELECT * FROM k_customers WHERE id=?", (cid,))
    if not c:
        raise HTTPException(404, "kunden findes ikke")
    try:
        points = int(points)
    except (TypeError, ValueError):
        raise HTTPException(400, "antal point skal være et helt tal") from None
    if not points or abs(points) > 100000:
        raise HTTPException(400, "skriv et antal point (ikke 0)")
    if points < 0 and balance(cid) + points < 0:
        raise HTTPException(400, f"kunden har kun {balance(cid)} point")
    kind = kind or ("gave" if points > 0 else "ret")
    text = (text or "").strip()[:200] or ("Gave fra Stream365" if points > 0 else "Rettelse")
    con = D["db"]()
    try:
        with con:
            lid = _add(con, cid, pid, points, kind, text)
    finally:
        con.close()
    _event(cid, f"{'Fik' if points > 0 else 'Fratrukket'} {_n(abs(points))} Stream-point – {text}")
    return lid


def undo(lid):
    """Fangarr: fortryd en bevægelse (køb, gave, rettelse). Køb kun, så længe beløbet ikke er anmodet/betalt."""
    from . import oensker
    r = kunder.one("SELECT * FROM p_ledger WHERE id=?", (lid,))
    if not r or r["undone"]:
        raise HTTPException(404, "findes ikke eller er allerede fortrudt")
    if r["kind"] in ("brug", "enkeltkoeb", "fortryd"):
        raise HTTPException(400, "ønsker fortrydes ved at fjerne ønsket (Min konto eller Fortryd i guiden)")
    if r["delta"] > 0 and balance(r["customer_id"]) - r["delta"] < 0:
        raise HTTPException(400, "pointene er allerede brugt – kan ikke fortrydes")
    with oensker._lock:
        con = D["db"]()
        try:
            with con:
                if r["kind"] == "koeb" and r["adjust_id"] and not _drop_adjust(con, r):
                    raise HTTPException(400, "beløbet er allerede anmodet eller betalt – lav i stedet et fradrag på kundekortet")
                con.execute("UPDATE p_ledger SET undone=1 WHERE id=?", (lid,))
        finally:
            con.close()
    _event(r["customer_id"], f"Fortrudt: {KINDS.get(r['kind'], r['kind'])} {r['delta']:+d} point")
    return "Fortrudt."


# ---------------------------------------------------------------- skiftet fra pakker til point

def _active_customers():
    return [c for c in kunder.rows("SELECT * FROM k_customers WHERE status='aktiv' ORDER BY name") if c["kind"] != "egen"]


def preview():
    """Hvad skiftet vil gøre – ændrer intet. Ubrugte ønsker regnes som i guiden (find._left)."""
    from . import find, oensker
    s = settings()
    done = {r["customer_id"] for r in kunder.rows("SELECT DISTINCT customer_id FROM p_ledger WHERE kind IN ('omregning','velkomst')")}
    pk = oensker.packages()
    pkg_rows = {r["plex_user_id"]: r for r in kunder.rows("SELECT * FROM s_pkg")}
    buyers = {r["plex_user_id"] for r in kunder.rows("SELECT DISTINCT plex_user_id FROM s_buy")}
    out, errors = [], []
    for c in _active_customers():
        row = {"customer_id": c["id"], "name": c["name"], "accounts": [], "film": 0, "tv": 0, "convert": 0,
               "welcome": int(s["welcome"]), "stop": [], "done": c["id"] in done}
        for acc in oensker._accounts(c["id"]):
            pid = acc["plex_user_id"]
            pr = pkg_rows.get(pid)
            has_pkg = bool(pr and pr["package"])
            if not has_pkg and pid not in buyers:
                continue
            try:
                left = find._left(c, acc)
            except Exception as e:      # Seerr svarer ikke – så omregnes kun de købte ønsker
                errors.append(f"{c['name']} / {acc['name']}: kunne ikke læse ønsker tilbage ({str(e)[:80]}) – kun købte ønsker regnes med")
                cr = oensker.credits(pid)
                left = {"film": cr["film"]["unused"], "tv": cr["tv"]["unused"]}
            row["film"] += int(left.get("film") or 0)
            row["tv"] += int(left.get("tv") or 0)
            row["accounts"].append(acc["name"])
            if has_pkg and pr["pending"] != "":
                row["stop"].append({"plex_user_id": pid, "account": acc["name"], "package": (pk.get(pr["package"]) or {}).get("name") or pr["package"]})
        base = row["film"] * int(s["convert_film"]) + row["tv"] * int(s["convert_tv"])
        row["convert"] = pts(base * (1 + float(s["convert_pct"]) / 100)) if base else 0
        out.append(row)
    return {"rows": out, "errors": errors, "settings": s,
            "total": {"customers": len(out), "convert": sum(r["convert"] for r in out if not r["done"]),
                      "welcome": sum(r["welcome"] for r in out if not r["done"]),
                      "stop": sum(len(r["stop"]) for r in out if not r["done"])}}


def _backup():
    """Kopi af databasen før skiftet (kan lægges tilbage, hvis noget går galt)."""
    from . import main
    path = os.path.join(main.DATA_DIR, "backup")
    os.makedirs(path, exist_ok=True)
    dst = os.path.join(path, f"foer-stream-point-{now():%Y%m%d-%H%M%S}.db")
    src = sqlite3.connect(main.DB_PATH)
    try:
        out = sqlite3.connect(dst)
        with out:
            src.backup(out)
        out.close()
    finally:
        src.close()
    return dst


def switch(confirm_seerr_closed):
    """Skiftet: backup, stop de gamle pakker, omregn ubrugte ønsker + 25 %, velkomstpoint, slå point til.
    Kan køres igen: kunder, der allerede har fået omregning/velkomst, springes over."""
    from . import oensker
    if not confirm_seerr_closed:
        raise HTTPException(400, "Bekræft først, at Seerr er lukket for kunderne (bag Authelia). Ellers kan pointene omgås.")
    pv = preview()
    s = pv["settings"]
    backup = _backup()
    done, stopped, problems = 0, 0, list(pv["errors"])
    for r in pv["rows"]:
        if r["done"]:
            continue
        cid = r["customer_id"]
        con = D["db"]()
        try:
            with con:
                if r["convert"]:
                    parts = [f"{r['film']} film"] * bool(r["film"]) + [f"{r['tv']} sæson{'er' if r['tv'] != 1 else ''}"] * bool(r["tv"])
                    _add(con, cid, None, r["convert"], "omregning",
                         f"Dine ønsker ({' og '.join(parts)}) er lavet om til point + {int(s['convert_pct'])} % ekstra")
                if r["welcome"]:
                    _add(con, cid, None, r["welcome"], "velkomst", "Velkomstpoint – tak, fordi du er kunde")
        finally:
            con.close()
        for x in r["stop"]:
            try:
                oensker.set_package(cid, x["plex_user_id"], "", source="Stream-point")
                stopped += 1
            except HTTPException as e:
                problems.append(f"{r['name']} / {x['account']}: pakken {x['package']} kunne ikke stoppes ({e.detail}) – stop den på kundekortet")
            except Exception as e:
                problems.append(f"{r['name']} / {x['account']}: pakken {x['package']} kunne ikke stoppes ({str(e)[:80]})")
        _event(cid, f"Skiftet til Stream-point: {r['convert']} point for ubrugte ønsker + {r['welcome']} velkomstpoint")
        done += 1
    cur = D["kv_get"]("point_settings", {}) or {}
    cur.update({"on": True, "switched_at": iso()})
    D["kv_set"]("point_settings", cur)
    try:
        oensker.kick()
    except Exception:
        pass
    _tg(f"🪙 Stream-point er slået til: {done} kunder fik point (omregning {_n(pv['total']['convert'])} + velkomst {_n(pv['total']['welcome'])}), "
        f"{stopped} pakker stoppes fra næste betaling." + (f"\n\n⚠️ {len(problems)} ting skal tjekkes i Fangarr › Seerr-ønsker." if problems else ""))
    if D.get("log"):
        D["log"].info("Stream-point: skiftet er lavet – %s kunder, %s pakker stoppet, backup %s", done, stopped, backup)
    return {"ok": True, "customers": done, "stopped": stopped, "problems": problems, "backup": backup}


# ---------------------------------------------------------------- klokken i guiden

def bell(cid, cut):
    out = []
    hide = set(settings().get("bell_hide") or [])
    for r in kunder.rows("SELECT * FROM p_ledger WHERE customer_id=? AND undone=0 AND kind IN ('omregning','velkomst','gave','koeb')"
                         " ORDER BY id DESC LIMIT 10", (cid,)):
        try:
            at = datetime.datetime.fromisoformat(r["created"])
            at = (at if at.tzinfo else at.astimezone()).astimezone(datetime.timezone.utc)
        except (TypeError, ValueError):
            continue
        if at < cut or r["kind"] in hide:
            continue
        if r["kind"] == "omregning":
            title, text = f"Din ønskepakke er lavet om til {_n(r['delta'])} Stream-point", r["text"] + ". Pointene udløber aldrig."
        elif r["kind"] == "velkomst":
            title, text = f"Du har fået {_n(r['delta'])} velkomstpoint 🎁", "Ønsker koster nu Stream-point efter spilletid – se prisen på hver titel."
        elif r["kind"] == "gave":
            title, text = f"Du har fået {_n(r['delta'])} Stream-point 🎁", r["text"]
        else:
            title, text = f"{_n(r['delta'])} Stream-point er lagt på din konto", f"{kunder._amount(r['amount'])} kr. kommer med på din næste betaling"
        out.append({"id": f"point:{r['id']}", "kind": "point", "title": title, "text": text, "at": at.isoformat(timespec="seconds"), "act": {"find": 1}})
    return out


# ---------------------------------------------------------------- guiden (med nøglen)

def guide_info(c):
    s = settings()
    return {"on": on(), "balance": balance(c["id"]), "packages": s["packages"], "single_pct": s["single_pct"], "point_kr": s["point_kr"],
            "typical": typical(s), "season_disc": s["season_disc"], "season_cap": s["season_cap"],
            "history": [h for h in history(c["id"], 15) if not h["undone"]]}


@router.post("/point")
async def r_point(req: Request):
    from . import kob
    kob._check(req)
    b = await req.json()
    c, acc = kob._who(b.get("uid"))
    if not c or not acc:
        raise HTTPException(404, "Vi kan ikke finde din konto.")
    if c["kind"] == "egen":
        return {"on": on(), "family": True}
    return guide_info(c)


@router.post("/pointkoeb")
async def r_pointkoeb(req: Request):
    from . import kob
    kob._check(req)
    b = await req.json()
    c, acc = kob._who(b.get("uid"))
    if not c or not acc:
        raise HTTPException(404, "Vi kan ikke finde din konto.")
    if not on():
        raise HTTPException(409, "Stream-point er ikke slået til endnu.")
    if c["status"] != "aktiv":
        raise HTTPException(409, "Dit abonnement er ikke aktivt. Skriv til os.")
    if not kob._rate_ok(f"pk:{acc['plex_user_id']}", n=6, secs=3600):
        raise HTTPException(429, "Du har købt mange gange på kort tid. Skriv til os, hvis du vil købe mere.")
    from .buddy import ret as bret      # 3.60.0: må profilen købe point?
    m = bret.maa(acc["plex_user_id"], b.get("pid"), b.get("adm"))
    if m["laast"]:
        raise HTTPException(409, "Det kræver profilens kode. Tryk på Skift profil, og vælg din profil igen." if m.get("pkode") else "Det kræver admin-koden. Tryk på Skift profil, og vælg admin-profilen.")
    if not m["koeb"]:
        raise HTTPException(409, "Din profil må ikke købe point. Spørg den, der har admin-profilen.")
    out = buy_package(c, acc, b.get("n"), source="guiden")
    bret.maerk_koeb(c["id"], m["pid"])
    out["info"] = guide_info(c)
    return out


# ---------------------------------------------------------------- Fangarr (bag Authelia)

@admin.get("/state")
def a_state():
    s = settings()
    tot = kunder.one("SELECT COALESCE(SUM(delta),0) n FROM p_ledger WHERE undone=0")
    sold = kunder.one("SELECT COUNT(*) n, COALESCE(SUM(amount),0) kr FROM p_ledger WHERE undone=0 AND kind IN ('koeb','enkeltkoeb')")
    return {"settings": s, "typical": typical(s), "outstanding": int(tot["n"]), "sold": {"n": sold["n"], "kr": round(sold["kr"], 2)},
            "log": [dict(r, customer=(kunder.one("SELECT name FROM k_customers WHERE id=?", (r["customer_id"],)) or {}).get("name", ""))
                    for r in kunder.rows("SELECT * FROM p_ledger ORDER BY id DESC LIMIT 60")]}


@admin.put("/settings")
async def a_settings(req: Request):
    b = await req.json()
    cur = D["kv_get"]("point_settings", {}) or {}
    for k in ("point_kr", "film_ppm", "tv_ppm"):
        if k in b:
            try:
                v = float(str(b[k]).replace(",", "."))
            except ValueError:
                raise HTTPException(400, f"{k} skal være et tal") from None
            if v <= 0:
                raise HTTPException(400, f"{k} skal være større end 0")
            cur[k] = v
    for k in ("season_cap", "single_pct", "welcome", "convert_film", "convert_tv", "convert_pct"):
        if k in b:
            try:
                cur[k] = max(0, int(b[k]))
            except (TypeError, ValueError):
                raise HTTPException(400, f"{k} skal være et helt tal") from None
    if "bell_hide" in b:
        cur["bell_hide"] = [k for k in b["bell_hide"] or [] if k in ("velkomst", "omregning", "gave", "koeb")]
    if "season_disc" in b:
        try:
            cur["season_disc"] = sorted([[int(x[0]), float(str(x[1]).replace(",", "."))] for x in b["season_disc"] if int(x[0]) >= 2])
        except (TypeError, ValueError, IndexError):
            raise HTTPException(400, "rabatterne skal være tal") from None
    if "packages" in b:
        try:
            pk = [{"points": int(x["points"]), "price": float(str(x["price"]).replace(",", "."))} for x in b["packages"] if int(x["points"]) > 0]
        except (TypeError, ValueError, KeyError):
            raise HTTPException(400, "pakkerne skal være tal") from None
        if not pk:
            raise HTTPException(400, "mindst én pakke")
        cur["packages"] = pk
    if "on" in b:
        cur["on"] = bool(b["on"])
    D["kv_set"]("point_settings", cur)
    try:
        from . import oensker
        oensker.kick()
    except Exception:
        pass
    return a_state()


@admin.get("/customer/{cid}")
def a_customer(cid: int):
    return {"balance": balance(cid), "history": history(cid, 40), "on": on()}


@admin.post("/give")
async def a_give(req: Request):
    b = await req.json()
    try:
        cid = int(b.get("customer_id"))
    except (TypeError, ValueError):
        raise HTTPException(400, "vælg en kunde") from None
    give(cid, b.get("plex_user_id"), b.get("points"), b.get("text") or "")
    return {"message": "Gemt – kunden får besked i guidens klokke." if int(b.get("points")) > 0 else "Gemt.", "balance": balance(cid)}


@admin.get("/give_list")
def a_give_list():
    return [{"customer_id": c["id"], "customer": c["name"], "balance": balance(c["id"])} for c in _active_customers()]


@admin.post("/give_all")
async def a_give_all(req: Request):
    b = await req.json()
    ids = [int(x) for x in b.get("customers") or []]
    if not ids:
        raise HTTPException(400, "vælg mindst én kunde")
    for cid in ids:
        give(cid, None, b.get("points"), b.get("text") or "")
    return {"message": f"{_n(int(b.get('points')))} point givet til {len(ids)} kunder – de får besked i guidens klokke."}


@admin.get("/take_list")
def a_take_list():
    """3.3.0: alle kunder med point (også inaktive) – til "Træk point fra alle"."""
    out = []
    for c in kunder.rows("SELECT * FROM k_customers ORDER BY name"):
        b = balance(c["id"])
        if b > 0:
            out.append({"customer_id": c["id"], "customer": c["name"], "balance": b, "status": c["status"]})
    return out


def take_all(ids, points=None, everything=False, text=""):
    """3.3.0: træk point fra flere kunder. Har en kunde færre point end antallet, trækkes kun saldoen (aldrig under 0).
    Hver kunde får sin egen bevægelse ("ret"), som kan fortrydes på kundekortet. Ingen besked til kunden."""
    if not ids:
        raise HTTPException(400, "vælg mindst én kunde")
    if not everything:
        try:
            points = int(points)
        except (TypeError, ValueError):
            raise HTTPException(400, "antal point skal være et helt tal") from None
        if points <= 0 or points > 100000:
            raise HTTPException(400, "skriv et antal point over 0")
    text = (text or "").strip()[:200] or "Rettelse fra Stream365"
    n, total = 0, 0
    for cid in ids:
        b = balance(cid)
        t = b if everything else min(points, b)
        if t <= 0:
            continue
        give(cid, None, -t, text, kind="ret")
        n += 1
        total += t
    return {"message": f"{_n(total)} point trukket fra {n} kunde{'' if n == 1 else 'r'}. Kan fortrydes pr. kunde på kundekortet.",
            "customers": n, "points": total}


@admin.post("/take_all")
async def a_take_all(req: Request):
    b = await req.json()
    return take_all([int(x) for x in b.get("customers") or []], b.get("points"), bool(b.get("all")), b.get("text") or "")


@admin.delete("/ledger/{lid}")
def a_undo(lid: int):
    return {"message": undo(lid)}


@admin.get("/preview")
def a_preview():
    return preview()


@admin.post("/switch")
async def a_switch(req: Request):
    b = await req.json()
    return switch(bool(b.get("seerr_closed")))
