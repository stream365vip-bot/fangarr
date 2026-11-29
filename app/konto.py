"""Min konto i guiden (Fangarr 2.6.0).

Kunden ser sit abonnement, næste betaling, betalinger, Seerr-ønsker, sine seneste ønsker, login til Plex og IPTV,
henvisninger og hjælp – i guiden (guide.stream365.vip), knappen "Min konto".

Sådan hænger det sammen (samme som "Få flere ønsker", app/kob.py):
- Guiden (appen nyt) spørger Fangarr inde i Docker-netværket på /api/konto/... med den hemmelige nøgle NYT_TOKEN.
  Uden nøgle findes adresserne ikke (404). Udefra ligger /api/ desuden bag Authelia som resten af Fangarr.
- Guiden sender kun Plex-id og brugernavn på den kunde, der er logget ind. Fangarr finder selv kunden via Plex-kontoen
  på kundekortet og svarer kun med den kundes egne oplysninger.
- Kodeord og IPTV-koder er IKKE med i oversigten. De hentes én ad gangen på /api/konto/kode, når kunden trykker "Vis"
  (højst 10 gange pr. 10 min. pr. konto). Hver visning kommer på kundens tidslinje (aldrig selve koden).
- Telefon, e-mail til kunden selv, noter og betalingslinks sendes aldrig til guiden.
- 2.7.0: "Kunde siden" og IPTV-linjens udløbsdato vises ikke længere (datoerne passede ikke). Henvis en ven, Meld en fejl og
  Ønsker til abonnementet sendes via app/henvend.py, og kundens egne beskeder (inbox) og valgmuligheder (options) er med her.
"""
import datetime
import json

from fastapi import APIRouter, HTTPException, Request

from . import beskeder, henvend, kob, kunder, nykunde, oensker

router = APIRouter(prefix="/api/konto")
D = {}   # udfyldes af main.py: kv_get, log
WISHES = 5          # så mange af kundens seneste ønsker vises
HISTORY = 6         # så mange betalinger vises


def setup(**deps):
    D.update(deps)


def _num(v):
    return kunder.num(v)


def _period_text(p):
    try:
        y, m = int(p[:4]), int(p[5:7])
        return f"{kunder.MONTHS_DA[m - 1]} {y}"
    except (ValueError, IndexError, TypeError):
        return str(p or "")


def _date_text(iso_txt):
    try:
        d = datetime.date.fromisoformat(str(iso_txt)[:10])
    except ValueError:
        return ""
    return kunder._day_text(d, True)


def _service_name(s):
    if s["service"] == "seerr":
        return "Seerr-pakke" + (f" · {s['label'].split(' (')[0]}" if s["label"] else "")
    n = kunder.SERVICE_DA.get(s["service"], s["service"])
    return n


# ---------------------------------------------------------------- dele af oversigten

def _subscription(c, sv):
    act = [s for s in sv if s["active"]]
    n = kunder.FREQ.get(c["freq"], 0)
    return {
        "status": c["status"],
        "services": [{"name": _service_name(s), "price": _num(s["price"])} for s in act],
        "monthly": _num(kunder.monthly(act)),
        "months": n,
        "cycle": {1: "hver måned", 3: "hvert kvartal", 6: "hvert halve år", 12: "en gang om året"}.get(n, ""),
        "method": c.get("method") or "",
    }


def _payments(c):
    """Næste betaling, en opkrævning der venter på betaling, og de seneste betalinger."""
    n = kunder.FREQ.get(c["freq"], 0)
    out = {"next": None, "open": None, "history": []}
    if c["kind"] == "kunde" and c["status"] == "aktiv" and n:
        nxt = oensker.next_payment(c)
        if nxt:
            adj = kunder.rows("SELECT amount, text FROM k_adjust WHERE customer_id=? AND remaining>0 ORDER BY id", (c["id"],))
            out["next"] = {"date": nxt["date"].isoformat(), "text": kunder._day_text(nxt["date"], True),
                           "amount": _num(kunder.next_amount(c, n)), "months": n,
                           "adjust": [{"text": a["text"] or ("Fradrag" if float(a["amount"] or 0) < 0 else "Tillæg"), "amount": _num(a["amount"])}
                                      for a in adj]}
    for ch in kunder.rows("SELECT * FROM k_charges WHERE customer_id=? AND skipped=0 ORDER BY period DESC LIMIT 24", (c["id"],)):
        if ch["paid_at"]:
            if len(out["history"]) < HISTORY:
                out["history"].append({"period": _period_text(ch["period"]), "amount": _num(ch["amount"]), "paid": _date_text(ch["paid_at"])})
        elif ch["requested_at"] and not out["open"]:
            out["open"] = {"period": _period_text(ch["period"]), "amount": _num(ch["amount"]), "requested": _date_text(ch["requested_at"])}
    return out


def _wish_status(r):
    if r.get("status") == 3:
        return "Afvist", "no"
    if beskeder._ready(r):
        return "Klar i Plex", "ok"
    ms = (r.get("media") or {}).get("status")
    if ms in (3, 4) or r.get("status") == 2:
        return "Hentes", "busy"
    return "Venter", "wait"


def _wishes(pid):
    """Kundens seneste ønsker i Seerr med status. Fejler Seerr, vises ingen liste (men resten af siden virker)."""
    st = D["kv_get"]("oensker_state", {}) or {}
    sid = next((x.get("seerr_id") for x in st.get("can") or [] if x.get("plex_user_id") == pid), None)
    if not sid or not oensker.SEERR_URL:
        return None
    try:
        res = (oensker._sx("GET", f"/user/{sid}/requests", params={"take": 20, "skip": 0}) or {}).get("results") or []
    except Exception:
        return None
    res.sort(key=lambda r: r.get("createdAt") or "", reverse=True)
    out = []
    for r in res[:WISHES]:
        m = r.get("media") or {}
        title = beskeder._title(r.get("type"), m.get("tmdbId")) or "Ukendt titel"
        tv = r.get("type") == "tv"
        label, kind = _wish_status(r)
        out.append({"title": title, "what": ("Serie" + beskeder._season_text(r)) if tv else "Film",
                    "date": _date_text(r.get("createdAt")), "status": label, "kind": kind})
    return out


def _seerr(c, pid):
    pk = oensker.packages()
    row = oensker.one("SELECT * FROM s_pkg WHERE plex_user_id=?", (pid,))
    p = pk.get(row["package"]) if row else None
    cr = oensker.credits(pid)
    st = D["kv_get"]("oensker_state", {}) or {}
    use = (st.get("usage") or {}).get(str(pid)) or {}
    out = {"package": None, "credits": {"film": cr["film"]["unused"], "tv": cr["tv"]["unused"]}, "shop": kob.is_open(),
           "url": "https://seerr.stream365.vip", "pending": None}
    if p:
        f, t = int(p["film"]), int(p["tv"])
        out["package"] = {"name": p["name"], "film": f, "tv": t,
                          "film_left": max(0, f - int(use.get("film") or 0)), "tv_left": max(0, t - int(use.get("tv") or 0))}
    if row and row["pending"] is not None:
        out["pending"] = {"name": pk[row["pending"]]["name"] if row["pending"] in pk else "", "date": _date_text(row["pending_date"])}
    return out


def _logins(c):
    plex = [{"id": s["id"], "username": s["username"] or "", "email": s["email"] or "", "has_password": bool(s["password"])}
            for s in kunder.rows("SELECT * FROM k_services WHERE customer_id=? AND service='plex' AND active=1 ORDER BY id", (c["id"],))
            if s["username"] or s["email"] or s["password"]]
    iptv = [{"id": l["id"], "label": l["label"] or "", "username": l["username"] or "", "has_password": bool(l["password"])}
            for l in kunder.rows("SELECT * FROM k_iptv WHERE customer_id=? ORDER BY id", (c["id"],))
            if l["username"] or l["password"]]
    return {"plex": plex, "iptv": iptv}


def _referral(c):
    s = nykunde.settings()
    r = kunder.rows("SELECT f.*, a.amount FROM fl_ref f LEFT JOIN k_adjust a ON a.id=f.adjust_id WHERE f.referrer_cid=?", (c["id"],))
    return {"active": nykunde.referral_active(s), "count": len(r),
            "earned": _num(sum(-float(x["amount"] or 0) for x in r if x["rewarded_at"] and x["amount"]))}


def overview(uid):
    c, acc = kob._who(uid)
    if not c or not acc:
        return {"status": "ukendt"}
    pid = acc["plex_user_id"]
    sv = kunder.rows("SELECT * FROM k_services WHERE customer_id=? ORDER BY id", (c["id"],))
    return {"status": "kunde", "first_name": beskeder.first_name(c["name"]), "customer_status": c["status"], "kind": c["kind"],
            "subscription": _subscription(c, sv), "payments": _payments(c), "seerr": _seerr(c, pid), "wishes": _wishes(pid),
            "logins": _logins(c), "referral": _referral(c), "inbox": henvend.mine(c["id"]), "options": henvend.options(c)}


# ---------------------------------------------------------------- adresser (kun for guiden med nøglen)

@router.post("/mig")
async def mig(req: Request):
    kob._check(req)
    b = await req.json()
    return overview(b.get("uid"))


@router.post("/kode")
async def kode(req: Request):
    """Ét kodeord eller én IPTV-kode – kun kundens egen, og kun når kunden trykker Vis."""
    kob._check(req)
    b = await req.json()
    c, acc = kob._who(b.get("uid"))
    if not c or not acc:
        raise HTTPException(404, "Vi kan ikke finde din konto.")
    if not kob._rate_ok(f"kode:{acc['plex_user_id']}", n=10, secs=600):
        raise HTTPException(429, "Du har set koderne mange gange. Prøv igen om lidt.")
    kind = b.get("kind")
    try:
        sid = int(b.get("id"))
    except (TypeError, ValueError):
        raise HTTPException(400, "Ugyldig forespørgsel.") from None
    if kind == "plex":
        r = kunder.one("SELECT password FROM k_services WHERE id=? AND customer_id=? AND service='plex' AND active=1", (sid, c["id"]))
        what = "Plex-kodeord"
    elif kind == "iptv":
        r = kunder.one("SELECT password, label FROM k_iptv WHERE id=? AND customer_id=?", (sid, c["id"]))
        what = "IPTV-kode" + (f" ({r['label']})" if r and r["label"] else "")
    else:
        raise HTTPException(400, "Ugyldig forespørgsel.")
    if not r or not r["password"]:
        raise HTTPException(404, "Koden findes ikke. Skriv til os, så hjælper vi.")
    beskeder.event(c["id"], "guide", f"Så sit {what} i guiden (Min konto)")
    if D.get("log"):
        D["log"].info("Min konto: %s så sit %s i guiden", acc["name"], what)
    return {"password": r["password"]}
