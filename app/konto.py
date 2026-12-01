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
- 2.7.0: Fjern et ønske (/api/konto/fjern): kunden kan fjerne sit eget Seerr-ønske, så længe intet er hentet eller ved at
  blive hentet (ingen fil og intet i køen i Radarr/Sonarr). Fangarr sletter ønsket i Seerr, fjerner titlen fra Radarr/Sonarr,
  hvis den kun var der på grund af ønsket (tag "seerr", ingen filer, ingen andre har ønsket den) – ellers stopper den bare
  overvågningen af de ønskede sæsoner uden filer – og giver et købt ønske tilbage. Sletter aldrig filer. Højst 10 pr. døgn.
- 2.7.0: "Kunde siden" og IPTV-linjens udløbsdato vises ikke længere (datoerne passede ikke). Henvis en ven, Meld en fejl og
  Ønsker til abonnementet sendes via app/henvend.py, og kundens egne beskeder (inbox) og valgmuligheder (options) er med her.
"""
import datetime
import json

import httpx

from fastapi import APIRouter, HTTPException, Request

from . import beskeder, henvend, kob, kunder, nykunde, oensker

router = APIRouter(prefix="/api/konto")
D = {}   # udfyldes af main.py: kv_get, log, instances (Sonarr/Radarr)
REMOVE_PER_DAY = 10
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
        return "Ønskepakke" + (f" · {s['label'].split(' (')[0]}" if s["label"] else "")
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


def _seerr_id(pid):
    st = D["kv_get"]("oensker_state", {}) or {}
    return next((x.get("seerr_id") for x in st.get("can") or [] if x.get("plex_user_id") == pid), None)


# ---------------------------------------------------------------- fjern et ønske (2.7.0)

def _inst(kind):
    """Den Sonarr/Radarr, Seerr sender ønsker til (ikke ekstra udgaver som radarr4k)."""
    typ = "sonarr" if kind == "tv" else "radarr"
    return next((i for i in (D.get("instances") or {}).values() if i["type"] == typ and not i.get("extra")), None)


def _arr(inst, method, path, **kw):
    """Eget kald uden alarmer – en fejl betyder bare, at ønsket ikke kan fjernes lige nu."""
    r = httpx.request(method, inst["url"] + "/api/v3" + path, headers={"X-Api-Key": inst["apikey"]}, timeout=20, **kw)
    r.raise_for_status()
    return r.json() if r.content else None


def _seasons(r):
    return sorted({int(x.get("seasonNumber")) for x in r.get("seasons") or [] if x.get("seasonNumber") is not None})


class _Cache(dict):
    def queue(self, inst):
        if inst["name"] not in self:
            q = _arr(inst, "GET", "/queue", params={"pageSize": 500, "includeUnknownMovieItems": "true"}) or {}
            self[inst["name"]] = q.get("records") if isinstance(q, dict) else q or []
        return self[inst["name"]]


def _busy(r, cache=None):
    """None = kan fjernes. Ellers en tekst om, hvorfor ikke. Fejler Radarr/Sonarr, kan ønsket ikke fjernes."""
    if r.get("status") == 3:
        return "Ønsket er afvist."
    m = r.get("media") or {}
    if m.get("status") in (4, 5) or beskeder._ready(r):
        return "Det er allerede i Plex."
    ext = m.get("externalServiceId") or m.get("externalServiceId4k")
    if not ext:
        return None                                   # ikke sendt videre til Radarr/Sonarr endnu
    tv = r.get("type") == "tv"
    inst = _inst("tv" if tv else "film")
    if not inst:
        return "Det kan ikke lade sig gøre lige nu."
    cache = cache if cache is not None else _Cache()
    try:
        q = cache.queue(inst)
        if tv:
            want = set(_seasons(r))
            if any(x.get("seriesId") == ext and (not want or (x.get("seasonNumber") in want or
                   (x.get("episode") or {}).get("seasonNumber") in want)) for x in q):
                return "Det er ved at blive hentet."
            eps = _arr(inst, "GET", "/episode", params={"seriesId": ext}) or []
            if any(e.get("hasFile") and (not want or e.get("seasonNumber") in want) for e in eps):
                return "Noget af det er allerede hentet."
        else:
            if any(x.get("movieId") == ext for x in q):
                return "Det er ved at blive hentet."
            mv = _arr(inst, "GET", f"/movie/{ext}") or {}
            if mv.get("hasFile"):
                return "Det er allerede hentet."
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return None                               # titlen findes ikke længere i Radarr/Sonarr
        return "Det kan ikke lade sig gøre lige nu."
    except Exception:
        return "Det kan ikke lade sig gøre lige nu."
    return None


def _wishes(pid):
    """Kundens seneste ønsker i Seerr med status. Fejler Seerr, vises ingen liste (men resten af siden virker)."""
    sid = _seerr_id(pid)
    if not sid or not oensker.SEERR_URL:
        return None
    try:
        res = (oensker._sx("GET", f"/user/{sid}/requests", params={"take": 20, "skip": 0}) or {}).get("results") or []
    except Exception:
        return None
    res.sort(key=lambda r: r.get("createdAt") or "", reverse=True)
    out, cache = [], _Cache()
    for r in res[:WISHES]:
        m = r.get("media") or {}
        title = beskeder._title(r.get("type"), m.get("tmdbId")) or "Ukendt titel"
        tv = r.get("type") == "tv"
        label, kind = _wish_status(r)
        can = kind in ("busy", "wait") and _busy(r, cache) is None
        if can and kind == "busy":
            label, kind = "Venter", "wait"            # intet er fundet endnu – "Hentes" ville være forkert
        out.append({"id": r.get("id"), "title": title, "what": ("Serie" + beskeder._season_text(r)) if tv else "Film",
                    "date": _date_text(r.get("createdAt")), "status": label, "kind": kind, "can_remove": can})
    return out


def _tag_id(inst, label):
    for t in _arr(inst, "GET", "/tag") or []:
        if str(t.get("label", "")).lower() == label:
            return t.get("id")
    return None


def _cleanup(r, others):
    """Fjern titlen fra Radarr/Sonarr, hvis den kun var der på grund af ønsket – ellers stop overvågningen af de ønskede
    sæsoner uden filer. Sletter aldrig filer. Returnerer en kort tekst til loggen."""
    m = r.get("media") or {}
    ext = m.get("externalServiceId")
    tv = r.get("type") == "tv"
    inst = _inst("tv" if tv else "film")
    if not ext or not inst:
        return "ikke i Radarr/Sonarr"
    try:
        tag = _tag_id(inst, "seerr")
        if not tv:
            mv = _arr(inst, "GET", f"/movie/{ext}") or {}
            if others or mv.get("hasFile") or tag not in (mv.get("tags") or []):
                return "beholdt i Radarr (" + ("andre har ønsket den" if others else "ikke tilføjet af Seerr") + ")"
            _arr(inst, "DELETE", f"/movie/{ext}", params={"deleteFiles": "false", "addImportExclusion": "false"})
            return f"fjernet fra {inst['name']}"
        sr = _arr(inst, "GET", f"/series/{ext}") or {}
        eps = _arr(inst, "GET", "/episode", params={"seriesId": ext}) or []
        if not others and tag in (sr.get("tags") or []) and not any(e.get("hasFile") for e in eps):
            _arr(inst, "DELETE", f"/series/{ext}", params={"deleteFiles": "false", "addImportListExclusion": "false"})
            return f"fjernet fra {inst['name']}"
        keep = {s for o in others for s in _seasons(o)}
        want = set(_seasons(r)) - keep
        with_files = {e.get("seasonNumber") for e in eps if e.get("hasFile")}
        stop = sorted(s for s in want if s not in with_files)
        if not stop:
            return f"beholdt i {inst['name']}"
        for se in sr.get("seasons") or []:
            if se.get("seasonNumber") in stop:
                se["monitored"] = False
        _arr(inst, "PUT", f"/series/{ext}", json=sr)
        ids = [e["id"] for e in eps if e.get("seasonNumber") in stop and not e.get("hasFile") and e.get("id")]
        if ids:
            _arr(inst, "PUT", "/episode/monitor", json={"episodeIds": ids, "monitored": False})
        return f"sæson {', '.join(map(str, stop))} overvåges ikke længere i {inst['name']}"
    except Exception as e:
        if D.get("log"):
            D["log"].warning("Fjern ønske: Radarr/Sonarr kunne ikke ryddes op (%s)", e.__class__.__name__)
        return "Radarr/Sonarr kunne ikke ryddes op – se selv efter"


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
            "logins": _logins(c), "referral": _referral(c), "inbox": henvend.mine(c["id"]), "options": henvend.options(c),
            "follows": _follows(pid), "points": _points(c)}


def _points(c):
    """3.0.0: Stream-point i Min konto (saldo og seneste bevægelser)."""
    from . import point
    if not point.on() or c["kind"] == "egen":
        return None
    try:
        return point.guide_info(c)
    except Exception:
        return None


def _follows(pid):
    """2.14.0: titler, kunden følger (Giv mig besked) – med status."""
    from . import foelg
    try:
        return foelg.items(pid)
    except Exception:
        return []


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


@router.post("/fjern")
async def fjern(req: Request):
    """Kunden fjerner sit eget Seerr-ønske, så længe intet er hentet eller ved at blive hentet."""
    kob._check(req)
    b = await req.json()
    c, acc = kob._who(b.get("uid"))
    if not c or not acc:
        raise HTTPException(404, "Vi kan ikke finde din konto.")
    pid = acc["plex_user_id"]
    try:
        rid = int(b.get("id"))
    except (TypeError, ValueError):
        raise HTTPException(400, "Ugyldig forespørgsel.") from None
    sid = _seerr_id(pid)
    try:
        r = oensker._sx("GET", f"/request/{rid}") if sid else None
    except Exception:
        r = None
    if not r or (r.get("requestedBy") or {}).get("id") != sid:
        raise HTTPException(404, "Ønsket findes ikke.")
    why = _busy(r)
    if why == "Det er ved at blive hentet.":
        try:   # 2.22.0: står den i køen med 0 B hentet (fx ingen seedere), må kunden godt fortryde
            from . import find_spor
            if find_spor.drop_unstarted(r):
                why = None
        except Exception:
            pass
    if why:
        raise HTTPException(409, why + " Så kan ønsket ikke fjernes.")
    if not kob._rate_ok(f"fjern:{pid}", n=REMOVE_PER_DAY, secs=86400):
        raise HTTPException(429, "Du har fjernet mange ønsker i dag. Skriv til os, hvis du vil fjerne flere.")
    m = r.get("media") or {}
    tv = r.get("type") == "tv"
    others = []
    try:
        info = oensker._sx("GET", f"/{'tv' if tv else 'movie'}/{m.get('tmdbId')}") or {}
        others = [o for o in ((info.get("mediaInfo") or {}).get("requests") or []) if o.get("id") != rid and o.get("status") != 3]
    except Exception:
        others = [{"id": 0}]                          # usikkert – ryd ikke op i Radarr/Sonarr
    try:
        oensker._sx("DELETE", f"/request/{rid}")
    except Exception:
        raise HTTPException(502, "Det kan ikke lade sig gøre lige nu. Prøv igen om lidt.") from None
    done = _cleanup(r, others)
    back = kunder.one("SELECT units, kind FROM s_used WHERE request_id=?", (rid,))
    kunder.run("DELETE FROM s_used WHERE request_id=?", (rid,))
    title = beskeder._title(r.get("type"), m.get("tmdbId")) or "Ukendt titel"
    what = title + (beskeder._season_text(r) if tv else "")
    pback = ""
    try:      # 3.0.0: Stream-point gives tilbage (enkeltkøb fjernes fra næste betaling)
        from . import point
        pback = point.refund(rid, what)
    except Exception as e:
        if D.get("log"):
            D["log"].error("Stream-point: kunne ikke give point tilbage for ønsket %s (%s)", rid, e)
    try:
        from . import find_spor
        find_spor.cancelled(rid, what)
    except Exception:
        if D.get("log"):
            D["log"].warning("Min konto: kunne ikke rydde op efter ønsket %s", rid)
    beskeder.event(c["id"], "guide", f"Fjernede sit ønske {what} i guiden" + (f" – {pback}" if pback else f" – {back['units']} købt ønske givet tilbage" if back else ""))
    if D.get("log"):
        D["log"].info("Min konto: %s fjernede ønsket %s (%s)%s", acc["name"], what, done, " – købt ønske givet tilbage" if back else "")
    try:
        oensker.kick()
    except Exception:
        pass
    return {"ok": True, "refunded": bool(back or pback), "points_back": pback, "wishes": _wishes(pid), "seerr": _seerr(c, pid)}
