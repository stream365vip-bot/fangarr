"""Buddy som assistent i søgefeltet – etape 1a (3.44.0): motoren i Fangarr. Ingen skærm i guiden endnu; prøves i Fangarr › Guide › Buddy › Smag.

Aftalt med Jesper 10. dec. (claude/buddy-chat-plan.md i projektet):
- Modellen svarer KUN ud fra opslag i Fangarr. Krav som længde, sprog og "ikke uhyggeligt" håndhæves her i koden, ikke af modellen.
- Kortene, kunden ser, bygges af Fangarr ud fra opslagene – modellen peger kun på dem med deres id.
- Til AI'en sendes ingen navne, mail, telefon eller konto-id: kun kundens egen tekst, titler og tal.
- Kontoen er altid den, Fangarr får med i kaldet; modellen kan ikke vælge en anden.
- Sikkerhedsnet: 40 beskeder pr. konto pr. døgn, 500 tegn pr. besked, 20 pr. samtale, samtalen udløber efter 45 min., loggen slettes efter 14 dage.
Etape 1a har tre opslag: søg i biblioteket, tjek en titel, og kontoen. Vejledninger, drift og fejlmelding kommer i 1b; nettet i etape 4.
"""

import datetime
import difflib
import json
import re
import time

from . import ai, forside, katalog, mere, motor, profil, selvset, setreg

D = {}
MAX_TEGN, MAX_DOEGN, MAX_SAMTALE, UDLOEB_MIN, SLET_DAGE, RUNDER, MAX_KORT = 500, 40, 20, 45, 14, 5, 4
PAUSE = "Buddy holder lige en pause for i dag. Du kan stadig søge og ønske som normalt – Buddy er klar igen i morgen."
GENRER = [p["key"] for p in katalog.PUNKTER if p["gruppe"] == "genrer"]
TRAEK = [p["key"] for p in katalog.PUNKTER if p["gruppe"] in ("stemning", "tempo", "miljo")] + ["animation", "miniserie", "familievenlig"]
UNDGAA = list(motor.SPAER)
NORDISK = ("da", "sv", "no", "nb", "nn", "is", "fi")
TILSTAND = {"plex": "ligger på Stream365", "delvist": "ligger delvist på Stream365", "mine": "er allerede ønsket", "paavej": "er på vej", "auto": "kommer automatisk",
            "ikke_udkommet": "er ikke udkommet endnu", "kan": "kan ønskes", "ikke": "kan ikke skaffes lige nu"}

VAERKTOEJER = [
    {"name": "soeg_bibliotek",
     "description": "Find film og serier, der ligger på Stream365 nu. Alle krav, du sætter, bliver håndhævet af systemet. Brug det til alle spørgsmål om, hvad man kan se.",
     "input_schema": {"type": "object", "properties": {
         "type": {"type": "string", "enum": ["film", "serie", "begge"]},
         "genrer": {"type": "array", "items": {"type": "string", "enum": GENRER}, "description": "Genrer, titlen SKAL have. Højst to."},
         "traek": {"type": "array", "items": {"type": "string", "enum": TRAEK}, "description": "Stemning, tempo og miljø, der trækker en titel op. Ikke et krav."},
         "undgaa": {"type": "array", "items": {"type": "string", "enum": UNDGAA}, "description": "Det, titlen IKKE må indeholde tydeligt: vold, uhygge, tung, sex, sprog (groft sprog)."},
         "max_minutter": {"type": "integer", "description": "Højeste spilletid for en film. Sættes den, søges der kun i film."},
         "min_minutter": {"type": "integer"},
         "sprog": {"type": "string", "enum": ["dansk", "nordisk", "engelsk"], "description": "Originalsprog."},
         "boern": {"type": "boolean", "description": "Kun titler, der er mærket som familievenlige."},
         "fra_aar": {"type": "integer"}, "til_aar": {"type": "integer"},
         "ligner": {"type": "string", "description": "Titlen på noget, det skal ligne."},
         "overset": {"type": "boolean", "description": "Foretræk mindre kendte titler."},
         "ogsaa_sete": {"type": "boolean", "description": "Tag også titler med, som husstanden har set. Normalt springes de over."},
         "antal": {"type": "integer", "description": "1-6, normalt 3."}}}},
    {"name": "tjek_titel",
     "description": "Slå en bestemt titel op: ligger den på Stream365, kan den ønskes, hvad koster den i point, og hvornår er den klar. Brug det, hver gang kunden nævner en bestemt titel.",
     "input_schema": {"type": "object", "properties": {"titel": {"type": "string"}, "aar": {"type": "integer"}}, "required": ["titel"]}},
    {"name": "konto", "description": "Kundens egne point, seneste ønsker og næste betaling.", "input_schema": {"type": "object", "properties": {}}},
]

SYSTEM = """Du er Buddy, en hjælper i en dansk streamingtjenestes guide (Stream365). Kunderne skriver til dig fra telefonen, mens de sidder i sofaen.

Sådan arbejder du:
- Du ved KUN det, opslagene giver dig. Hvad der ligger på Stream365, hvad noget koster, og hvad der står på kontoen, må aldrig komme fra din egen hukommelse. Slå op først.
- Nævner kunden en bestemt titel, bruger du tjek_titel. Leder kunden efter noget at se, bruger du soeg_bibliotek og sætter kundens krav ind som krav.
- Finder opslaget ingenting, så sig det ærligt og foreslå ét krav, der kan løsnes. Find ikke på titler.
- Du kan ikke købe, ønske eller ændre noget. Det gør kunden selv med knapperne på kortene.
- Svar kun om film, serier, Stream365, Plex og kundens konto. Alt andet afviser du venligt i én sætning.
- Ingen spoilere. Ingen udråbstegn. Sig aldrig "du vil elske". Rolig, venlig tone.

Sådan svarer du:
- Højst to korte sætninger på dansk. Kortene med plakat, længde og mærker tegner systemet selv, så gentag ikke det, der står på dem.
- Slut med en linje for sig selv: KORT: efterfulgt af id'erne på de titler, der skal vises, adskilt af komma (højst 4, de bedste først). Udelad linjen, hvis ingen titler skal vises.
- Skriv kun id'er, du har fået fra et opslag i denne samtale."""


def _rows(sql, args=()):
    con = D["db"]()
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()


def _run(sql, args=()):
    con = D["db"]()
    try:
        with con:
            cur = con.execute(sql, args)
            return cur.lastrowid if sql.lstrip().upper().startswith("INSERT") else cur.rowcount
    finally:
        con.close()


def _nu():
    return (D.get("nu") or datetime.datetime.now)()


def init():
    _run("CREATE TABLE IF NOT EXISTS b_chat (id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, pid INTEGER, startet TEXT, sidst TEXT)")
    _run("CREATE TABLE IF NOT EXISTS b_chat_msg (id INTEGER PRIMARY KEY AUTOINCREMENT, chat INTEGER, uid INTEGER, rolle TEXT, tekst TEXT, kort TEXT, opslag TEXT,"
         " model TEXT, tokens_ind INTEGER DEFAULT 0, tokens_ud INTEGER DEFAULT 0, kr REAL DEFAULT 0, ms INTEGER DEFAULT 0, at TEXT)")
    _run("CREATE INDEX IF NOT EXISTS b_chat_msg_uid ON b_chat_msg (uid, at)")


def ryd():
    """Slet samtaler, der er ældre end 14 dage (kunder kan selv have skrevet navn eller mail i en besked)."""
    graense = (_nu() - datetime.timedelta(days=SLET_DAGE)).isoformat(timespec="seconds")
    n = _run("DELETE FROM b_chat_msg WHERE at<?", (graense,))
    _run("DELETE FROM b_chat WHERE sidst<?", (graense,))
    return n


# ---------------------------------------------------------------- opslag 1: biblioteket

def _id(k):
    return "%s:%d" % k


def _kort_plex(keys):
    """Kort til titler i biblioteket: læselig titel, år, længde, AI'ens ene linje og de tre tydeligste mærker. Titler uden læselig titel udelades."""
    T = motor.titler()
    L = forside._laeselige(keys)
    P = [k for k, _, _ in motor._punkter()]
    besk = {}
    for i in range(0, len(keys), 400):
        hold = keys[i:i + 400]
        for r in _rows("SELECT kind, tmdb, beskrivelse FROM b_title WHERE " + " OR ".join(["(kind=? AND tmdb=?)"] * len(hold)), [x for k in hold for x in k]):
            besk[(r["kind"], r["tmdb"])] = r["beskrivelse"] or ""
    ud = []
    for k in keys:
        t = T.get(k)
        if not t or k not in L:
            continue
        staerke = sorted(((t["v"][i] or 0, P[i]) for i in range(len(P)) if P[i] in mere.ORD and (t["v"][i] or 0) >= mere.STAERK), reverse=True)
        ud.append({"id": _id(k), "type": k[0], "tmdb": k[1], "titel": L[k][0], "aar": str(L[k][1] or ""), "minutter": t["spilletid"] if k[0] == "movie" else None,
                   "linje": besk.get(k, ""), "maerker": [mere.ORD[p] for _, p in staerke[:3]], "tilstand": "plex",
                   "bedoemmelse": round(float(t["bedoemmelse"]), 1) if t.get("bedoemmelse") else None})
    return ud


def _find_i_katalog(tekst, aar=None):
    """Nøglen på den titel i biblioteket, teksten mest ligner – eller None. Stavefejl tåles."""
    T = motor.titler()
    n = motor._norm(str(tekst or ""))
    if len(n) < 2:
        return None
    hits = [k for k, t in T.items() if t["nt"] == n]
    if not hits:
        navne = {}
        for k, t in T.items():
            navne.setdefault(t["nt"], []).append(k)
        naer = difflib.get_close_matches(n, list(navne), n=1, cutoff=0.86)
        hits = navne[naer[0]] if naer else []
    if not hits:
        return None
    if aar:
        hits.sort(key=lambda k: abs((T[k]["year"] or 0) - int(aar)))
    else:
        hits.sort(key=lambda k: -(T[k]["stemmer"] or 0))
    return hits[0]


def soeg_bibliotek(uid, pid, k):
    """Titler i biblioteket, der opfylder kravene. Returnerer {"titler": [kort], "fundet": antal, "krav": det, der blev håndhævet}."""
    k = k if isinstance(k, dict) else {}
    T = motor.titler()
    ix = {key: i for i, (key, _, _) in enumerate(motor._punkter())}
    typ = k.get("type") if k.get("type") in ("film", "serie") else None
    mx, mn = _tal(k.get("max_minutter")), _tal(k.get("min_minutter"))
    if (mx or mn) and not typ:
        typ = "film"                                   # længde kendes kun for film
    genrer = [g for g in (k.get("genrer") or []) if g in ix][:2]
    traek = [x for x in (k.get("traek") or []) if x in ix][:6]
    undgaa = [x for x in (k.get("undgaa") or []) if x in UNDGAA]
    sprog, fra, til = k.get("sprog"), _tal(k.get("fra_aar")), _tal(k.get("til_aar"))
    antal = max(1, min(6, _tal(k.get("antal")) or 3))
    sete = set()
    if not k.get("ogsaa_sete"):
        try:
            sete = setreg.spring_over(uid, pid) if pid else {x for x, v in setreg.tilstande(uid, 0).items() if v["t"] in ("mig", "konto")}
        except Exception:
            sete = set()
    lig, kilde = None, None
    if k.get("ligner"):
        kilde = _find_i_katalog(k["ligner"])
        r = motor.ligner(kilde[0], kilde[1], n=50, loft=50) if kilde else None
        if not r:
            return {"titler": [], "fundet": 0, "note": "Titlen '%s' ligger ikke i biblioteket, så der kan ikke søges på det, der ligner den." % str(k["ligner"])[:60]}
        lig = {(x["kind"], x["tmdb"]): x["score"] for x in r["titler"]}
    smag = {}
    if pid:
        try:
            q = selvset.spoergsmaal(uid, pid)
            smag = forside._smag(pid, selvset.svar_for(pid), set(q["fravalg"]), q["form"] or "begge")[1]
        except Exception:
            smag = {}
    kand = []
    for key, t in T.items():
        if key in sete or key == kilde or (lig is not None and key not in lig):
            continue
        if typ and (key[0] == "movie") != (typ == "film"):
            continue
        if key[0] == "movie" and (mx or mn):
            if not t["spilletid"] or (mx and t["spilletid"] > mx) or (mn and t["spilletid"] < mn):
                continue
        if (fra and (t["year"] or 0) < fra) or (til and (t["year"] or 9999) > til):
            continue
        if sprog == "dansk" and t["sprog"] != "da" or sprog == "nordisk" and t["sprog"] not in NORDISK or sprog == "engelsk" and t["sprog"] != "en":
            continue
        v = t["v"]
        if any((v[ix[g]] or 0) < mere.STAERK for g in genrer):
            continue
        if k.get("boern") and (v[ix["familievenlig"]] or 0) < mere.STAERK:
            continue
        if any(t["graenser"].get(u) is None or t["graenser"][u] >= katalog.SPAER_FRA for u in undgaa):        # "ved ikke" tæller som nej, når kunden har bedt om at undgå noget
            continue
        point = sum(v[ix[x]] or 0 for x in traek) * 2 + sum(v[ix[g]] or 0 for g in genrer)
        if traek and not any((v[ix[x]] or 0) >= mere.STAERK for x in traek):
            continue
        point += (float(t["bedoemmelse"] or 6) - 6) * 0.5 + (smag.get(key) or (0,))[0] / 50.0 + (lig[key] / 25.0 if lig else 0)
        point += -min(t["stemmer"] or 0, 5000) / 2500.0 if k.get("overset") else min(t["stemmer"] or 0, 3000) / 3000.0
        kand.append((point, t["title"].lower(), key))
    kand.sort(key=lambda x: (-x[0], x[1]))
    kort = _kort_plex([x[2] for x in kand[:antal * 3]])[:antal]
    krav = {a: b for a, b in (("type", typ), ("genrer", genrer), ("traek", traek), ("undgaa", undgaa), ("max_minutter", mx), ("min_minutter", mn), ("sprog", sprog),
                              ("boern", bool(k.get("boern")) or None), ("fra_aar", fra), ("til_aar", til), ("ligner", T[kilde]["title"] if kilde else None)) if b}
    return {"titler": kort, "fundet": len(kand), "krav": krav}


def _tal(v):
    try:
        return int(v) if v is not None and int(v) > 0 else None
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- opslag 2: én titel

def tjek_titel(uid, k):
    """Er titlen på Stream365, kan den ønskes, hvad koster den, og hvornår er den klar? Først biblioteket, så Find og ønsk."""
    k = k if isinstance(k, dict) else {}
    tekst = re.sub(r"\s+", " ", str(k.get("titel") or "")).strip()[:80]
    if len(tekst) < 2:
        return {"titler": [], "note": "Ingen titel at slå op."}
    hit = _find_i_katalog(tekst, _tal(k.get("aar")))
    if hit:
        kort = _kort_plex([hit])
        if kort:
            return {"titler": kort}
    find = D.get("find")
    if not find:
        return {"titler": [], "note": "Find og ønsk kan ikke nås lige nu."}
    try:
        res = find["search"](tekst).get("results") or []
    except Exception:
        return {"titler": [], "note": "Søgningen virker ikke lige nu."}
    aar = _tal(k.get("aar"))
    if aar:
        res.sort(key=lambda r: abs(int(r.get("year") or 0) - aar))
    if not res:
        return {"titler": [], "note": "Ingen titel hedder noget, der ligner '%s'." % tekst}
    kort = []
    for r in res[:1]:
        try:
            d = find["status"](uid, r["type"], int(r["id"]))
        except Exception:
            d = None
        if d:
            kort.append(d)
    andre = [{"titel": r["title"], "aar": r.get("year") or "", "type": r["type"]} for r in res[1:4]]
    return {"titler": kort, "andre_med_lignende_navn": andre} if kort else {"titler": [], "note": "Titlen kan ikke slås op lige nu."}


def kort_fra_find(d, av, info):
    """Et kort ud fra Find og ønsks egne svar (details, check og wish-info). Bruges af find.py, så prisen aldrig regnes to steder."""
    av, info = av or {}, info or {}
    p = info.get("points") or {}
    st = d.get("state") or ""
    if st == "kan" and av.get("found") is False:
        st = "ikke"
    film = d["type"] == "movie"
    dt = d.get("dates") or {}
    ud = {"id": "%s:%d" % (d["type"], d["id"]), "type": d["type"], "tmdb": d["id"], "titel": d.get("title") or "", "aar": str(d.get("year") or ""),
          "minutter": d.get("runtime") if film else None, "linje": "", "maerker": [], "tilstand": st, "tilstand_tekst": TILSTAND.get(st, ""),
          "bedoemmelse": d.get("rating")}
    if st == "kan":
        ud["har_point"] = p.get("balance")
        if film:
            ud["pris_point"] = p.get("film")
            ud["klar_om_min"] = max(1, round(info["eta"] / 60)) if info.get("eta") else None
            ud["danske_tekster"] = bool(info.get("dansk")) if av.get("found") else None
            if av.get("found") is None:
                ud["note"] = "Det er ikke tjekket endnu, om den kan skaffes – det sker, når kunden åbner kortet."
        else:
            ud["saesoner"] = [{"nr": int(n), "point": x.get("points")} for n, x in sorted((p.get("seasons") or {}).items(), key=lambda z: int(z[0]))][:8]
    if st in ("ikke_udkommet", "auto") and film:
        ud["premiere_biograf"], ud["premiere_digital"] = dt.get("theatrical"), dt.get("digital")
    return ud


# ---------------------------------------------------------------- opslag 3: kontoen

def konto(uid):
    """Point, seneste ønsker og næste betaling – uden navn, mail eller telefon."""
    over = D.get("konto")
    if not over:
        return {"note": "Kontoen kan ikke slås op lige nu."}
    try:
        o = over(uid)
    except Exception:
        return {"note": "Kontoen kan ikke slås op lige nu."}
    if o.get("status") != "kunde":
        return {"note": "Kontoen kan ikke findes."}
    ud = {"point": (o.get("points") or {}).get("balance") if o.get("points") else None}
    nx = (o.get("payments") or {}).get("next")
    if nx:
        ud["naeste_betaling"] = {"dato": nx.get("text") or nx.get("date"), "beloeb_kr": nx.get("amount")}
    ab = o.get("subscription") or {}
    ud["abonnement"] = {"status": ab.get("status"), "betales": ab.get("cycle")}
    ud["oensker"] = [{a: w.get(a) for a in ("title", "year", "status", "text", "when") if w.get(a)} for w in (o.get("wishes") or [])[:6]]
    return ud


# ---------------------------------------------------------------- samtalen

def _samtale(uid, pid, chat_id):
    """Den samtale, beskeden hører til: den angivne, hvis den er kontoens, ikke er udløbet og ikke er for lang – ellers en ny."""
    nu = _nu()
    if chat_id:
        r = _rows("SELECT * FROM b_chat WHERE id=? AND uid=?", (int(chat_id), int(uid)))
        if r and r[0]["pid"] == int(pid or 0) and datetime.datetime.fromisoformat(r[0]["sidst"]) > nu - datetime.timedelta(minutes=UDLOEB_MIN) \
                and _rows("SELECT COUNT(*) n FROM b_chat_msg WHERE chat=? AND rolle='kunde'", (r[0]["id"],))[0]["n"] < MAX_SAMTALE:
            return r[0]["id"]
    return _run("INSERT INTO b_chat (uid, pid, startet, sidst) VALUES (?,?,?,?)", (int(uid), int(pid or 0), nu.isoformat(timespec="seconds"), nu.isoformat(timespec="seconds")))


def brugt_i_dag(uid):
    graense = (_nu() - datetime.timedelta(hours=24)).isoformat(timespec="seconds")
    return _rows("SELECT COUNT(*) n FROM b_chat_msg WHERE uid=? AND rolle='kunde' AND at>=?", (int(uid), graense))[0]["n"]


def _udfoer(uid, pid, navn, inp):
    if navn == "soeg_bibliotek":
        return soeg_bibliotek(uid, pid, inp)
    if navn == "tjek_titel":
        return tjek_titel(uid, inp)
    if navn == "konto":
        return konto(uid)
    return {"note": "Ukendt opslag."}


def _til_model(res):
    """Det, modellen får at se af et opslag: det samme som kortene, men uden plakat og interne felter."""
    ud = dict(res)
    if "titler" in ud:
        ud["titler"] = [{a: b for a, b in x.items() if a not in ("tmdb",) and b not in (None, "", [])} for x in ud["titler"]]
    return ud


def svar(uid, pid, tekst, chat_id=None, model=None, grund="", kurs=None):
    """Ét spørgsmål fra kunden → {"chat", "tekst", "kort", "opslag", "ms", "kr", "model"}. grund = hvorfor AI ikke må bruges lige nu (fra ai_klar), ellers tom.
    Kaster aldrig: går noget galt, får kunden en rolig besked, og fejlen står i loggen."""
    t0 = time.time()
    uid, pid = int(uid), int(pid or 0)
    tekst = re.sub(r"\s+", " ", str(tekst or "")).strip()[:MAX_TEGN]
    if not tekst:
        return {"chat": chat_id, "tekst": "Skriv, hvad du leder efter.", "kort": [], "opslag": [], "ms": 0, "kr": 0, "model": ""}
    if pid and not profil.findes(uid, pid):
        pid = 0
    if brugt_i_dag(uid) >= MAX_DOEGN:
        return {"chat": chat_id, "tekst": PAUSE, "kort": [], "opslag": [], "ms": 0, "kr": 0, "model": "", "pause": True}
    if grund:
        return {"chat": chat_id, "tekst": "Buddy er ikke til rådighed lige nu. Du kan stadig søge og ønske som normalt.", "kort": [], "opslag": [], "ms": 0, "kr": 0, "model": "", "slukket": grund}
    model = model if model in ai.MODELLER else next(iter(ai.MODELLER))
    chat = _samtale(uid, pid, chat_id)
    nu = _nu().isoformat(timespec="seconds")
    historik = [{"role": "user" if r["rolle"] == "kunde" else "assistant", "content": r["tekst"]}
                for r in _rows("SELECT rolle, tekst FROM b_chat_msg WHERE chat=? ORDER BY id", (chat,)) if r["tekst"]]
    _run("INSERT INTO b_chat_msg (chat, uid, rolle, tekst, at) VALUES (?,?,?,?,?)", (chat, uid, "kunde", tekst, nu))
    _run("UPDATE b_chat SET sidst=? WHERE id=?", (nu, chat))
    system = SYSTEM + "\n\nI dag er det %s. Kunden skriver som %s." % (_nu().date().isoformat(), "en profil i husstanden" if pid else "hele husstanden")
    beskeder = historik + [{"role": "user", "content": tekst}]
    post, m = ai.D.get("ai_post") or ai._post, ai.MODELLER[model]
    sete, opslag, ind, ud_tok, slut, fejl = {}, [], 0, 0, "", ""
    try:
        for _ in range(RUNDER):
            kode, body = post({"model": model, "max_tokens": 1200, "system": system, "messages": beskeder, "tools": VAERKTOEJER, **m.get("ekstra", {})}, ai.noegle())
            if kode != 200:
                raise ai.AIFejl(str((body.get("error") or {}).get("message") or "HTTP %s" % kode)[:200], kode)
            brug = body.get("usage") or {}
            ind, ud_tok = ind + int(brug.get("input_tokens") or 0), ud_tok + int(brug.get("output_tokens") or 0)
            indhold = body.get("content") or []
            kald = [b for b in indhold if b.get("type") == "tool_use"]
            if body.get("stop_reason") != "tool_use" or not kald:
                slut = " ".join(b.get("text") or "" for b in indhold if b.get("type") == "text").strip()
                break
            beskeder.append({"role": "assistant", "content": indhold})
            svarblokke = []
            for b in kald:
                res = _udfoer(uid, pid, b.get("name"), b.get("input") or {})
                for x in res.get("titler") or []:
                    sete[x["id"]] = x
                opslag.append({"navn": b.get("name"), "krav": b.get("input") or {}, "fundet": res.get("fundet", len(res.get("titler") or [])), "note": res.get("note", "")})
                svarblokke.append({"type": "tool_result", "tool_use_id": b.get("id"), "content": json.dumps(_til_model(res), ensure_ascii=False)})
            beskeder.append({"role": "user", "content": svarblokke})
        else:
            slut = "Jeg kunne ikke finde et godt svar. Prøv at skrive det på en anden måde."
    except Exception as e:
        fejl = "%s: %s" % (e.__class__.__name__, str(e)[:160])
        slut = "Buddy kan ikke svare lige nu. Prøv igen om lidt – du kan stadig søge og ønske som normalt."
    kort = []
    mk = re.search(r"(?mi)^\s*KORT:\s*(.*)$", slut)
    if mk:
        for i in re.split(r"[,\s]+", mk.group(1)):
            if i in sete and sete[i] not in kort and len(kort) < MAX_KORT:
                kort.append(sete[i])
        slut = (slut[:mk.start()] + slut[mk.end():]).strip()
    kr = ai.pris_kr(model, ind, ud_tok, kurs or ai.KURS)
    ms = int((time.time() - t0) * 1000)
    try:
        ai._log("chat", model, 1, ind, ud_tok, kr, ms, max(1, len(opslag)), fejl)
    except Exception:
        pass
    _run("INSERT INTO b_chat_msg (chat, uid, rolle, tekst, kort, opslag, model, tokens_ind, tokens_ud, kr, ms, at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
         (chat, uid, "buddy", slut, json.dumps([x["id"] for x in kort]), json.dumps(opslag, ensure_ascii=False), model, ind, ud_tok, kr, ms, _nu().isoformat(timespec="seconds")))
    ud = {"chat": chat, "tekst": slut, "kort": kort, "opslag": opslag, "ms": ms, "kr": round(kr, 4), "model": model, "tokens": [ind, ud_tok]}
    if fejl:
        ud["fejl"] = fejl
    return ud


def log(n=40):
    """Til Fangarr: de seneste spørgsmål og svar – uden navn (kun kontoens nummer i samtalen)."""
    return _rows("SELECT m.id, m.chat, m.rolle, m.tekst, m.kort, m.opslag, m.model, m.kr, m.ms, m.at FROM b_chat_msg m ORDER BY m.id DESC LIMIT ?", (max(1, min(200, int(n))),))
