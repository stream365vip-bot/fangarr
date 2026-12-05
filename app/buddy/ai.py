"""Buddys AI (etape 1c, Fangarr 3.18.0): det ENE sted i koden, der taler med en AI-udbyder.

- Udbyder: Anthropic (Jesper 4. dec. 2026). Nøglen læses fra ANTHROPIC_API_KEY i fangarr.env – aldrig fra databasen, og den vises aldrig.
- Til AI'en sendes kun offentlige oplysninger om titler: titel, år, genrer, lande, sprog, nøgleord og TMDB's beskrivelse.
  Aldrig noget om kunder.
- Svaret er JSON, som kontrolleres her (valider). Et svar, der ikke holder skemaet, afvises og prøves igen.
- Hvert kald skrives i b_ai_log med model, tokens, pris, svartid, forsøg og fejl.
"""
import json
import os
import time

from . import katalog, titler

D = {}
PROMPT_VERSION = 1
PR_KALD = 5                      # titler pr. kald
FORSOEG = 3                      # forsøg pr. kald
MAX_TOKENS = 16000               # loft pr. svar; der betales kun for det, der bruges
URL = "https://api.anthropic.com/v1/messages"
KURS = 7.0                       # kr. pr. dollar, hvis intet andet er sat under AI
# Listepriser i dollar pr. 1 mio. tokens (platform.claude.com, set 4. dec. 2026). Rettes her, hvis priserne ændres.
# "ekstra" lægges i forespørgslen. 3.18.1: begge modeller "tænker" som standard, og tænkningen tæller og koster som svar – første modeltest
# brugte 8.000 tokens på 5 titler og blev afbrudt. Mærkning er en opslagsopgave, så tænkningen slås fra, hvor modellen tillader det
# (Haiku 5.5: "disabled"), og sættes ellers til det laveste (Sonnet 5.5 kan ikke slå den fra: "between_tools" = ingen tænkning før svaret).
MODELLER = {
    "claude-haiku-5-5": {"navn": "Claude Haiku 5.5", "ind": 0.10, "ud": 0.50, "ekstra": {"thinking": {"type": "disabled"}}},
    "claude-sonnet-5-5": {"navn": "Claude Sonnet 5.5", "ind": 2.0, "ud": 10.0, "ekstra": {"thinking": {"type": "between_tools"}}},
}
SERIE_GENRE = {"action": "Serien er en actionserie: kampe, jagter og fysisk fare fylder.",
               "eventyr": "Serien er en eventyrserie: rejser, opdagelser og store oplevelser.",
               "scifi": "Serien er science fiction.", "fantasy": "Serien er fantasy.",
               "thriller": "Serien er en thriller.", "gys": "Serien er en gyserserie.",
               "romantik": "Serien er en romantisk serie: kærlighedshistorien er hovedsagen.",
               "historisk": "Serien skildrer historiske begivenheder eller en historisk periode.",
               "krig": "Serien handler om krig. Ren politik uden krig giver 0.",
               "musik": "Musik er hovedsagen i serien: musikere, bands eller musical."}


class AIFejl(Exception):
    """Udbyderen svarer ikke, eller svaret kan ikke bruges. kode = HTTP-status (0 = intet svar)."""

    def __init__(self, tekst, kode=0):
        super().__init__(tekst)
        self.kode = kode


def noegle():
    return (os.environ.get("ANTHROPIC_API_KEY") or "").strip()


def er_nordisk(f):
    return (f.get("sprog") or "") in titler.NORD_SPROG or bool(set(f.get("lande") or []) & titler.NORD_LAND)


def pris_kr(model, ind, ud, kurs=KURS):
    m = MODELLER.get(model) or {"ind": 0, "ud": 0}
    return (ind * m["ind"] + ud * m["ud"]) / 1_000_000 * kurs


# ---------------------------------------------------------------- prompten

def _regel(p, kind):
    if kind == "tv" and p["key"] in SERIE_GENRE:
        return SERIE_GENRE[p["key"]]
    if p["key"] == "sand_historie":
        return "Titlen bygger på virkelige personer eller begivenheder."
    return p["regel"]


def system_tekst(kind):
    """Den faste del af prompten: regler, skala, definitioner og svarformat for film ('movie') eller serier ('tv')."""
    keys = katalog.ai_keys(kind)
    P = {p["key"]: p for p in katalog.PUNKTER}
    hvad = "film" if kind == "movie" else "serier"
    linjer = [f"Du mærker {hvad} til en dansk streamingtjenestes anbefalinger. For hver titel giver du en værdi på hvert punkt nedenfor.",
              "", "SKALA", "0 = ikke til stede · 0.3 = i begrænset omfang · 0.6 = tydeligt til stede · 1 = centralt for titlen · null = ved ikke (for lidt at gå ud fra).",
              "", "REGLER"]
    linjer += [f"{i}. {r}" for i, r in enumerate(katalog.AI_REGLER, 1)]
    linjer += ["", "PUNKTER (nøgle: navn – definition)"]
    linjer += [f"{k}: {P[k]['navn']} – {_regel(P[k], kind)}" for k in keys]
    linjer += ["", "MÆRKER FOR SIG (nøgle: navn – definition)"]
    linjer += [f"{e['key']}: {e['navn']} – {e['regel']}" for e in katalog.EKSTRA]
    linjer += ["kendt_dk skal være null for titler, der ikke er nordiske.",
               "", "INDHOLDSADVARSLER (nøgle: navn – dækker)", katalog.ADVARSEL_NOTE]
    linjer += [f"{a['key']}: {a['navn']} – {a['regel']}" for a in katalog.ADVARSLER]
    linjer += ["", "SVAR", "Svar kun med JSON i præcis denne form, uden tekst før eller efter:",
               '{"titler":[{"id":"<id fra opgaven>","kendskab":0.8,"beskrivelse":"<én linje på dansk, højst 160 tegn, uden spoilere>",'
               '"p":{<alle punkternes nøgler>: værdi},"x":{"kult": værdi,"kendt_dk": værdi},"a":{<alle advarslernes nøgler>: værdi}}]}',
               "Værdier er kun 0, 0.3, 0.6, 1 eller null. kendskab er et tal fra 0 til 1: hvor godt du kender titlen ud over teksten i opgaven.",
               "Alle titler fra opgaven skal med, i samme rækkefølge, og alle nøgler skal med for hver titel."]
    return "\n".join(linjer)


def titel_tekst(t):
    """Det, AI'en får at vide om én titel. t = {kind, tmdb, facts}. Kun offentlige oplysninger fra TMDB."""
    f = t["facts"]
    linjer = [f"id: {t['kind']}:{t['tmdb']}", f"titel: {f.get('titel') or ''}"]
    if f.get("original") and f["original"] != f.get("titel"):
        linjer.append(f"originaltitel: {f['original']}")
    linjer.append(f"år: {(f.get('dato') or '')[:4] or 'ukendt'}")
    if f.get("genre_navne"):
        linjer.append("genrer hos TMDB: " + ", ".join(f["genre_navne"]))
    if f.get("lande"):
        linjer.append("produktionslande: " + ", ".join(f["lande"]))
    if f.get("sprog"):
        linjer.append(f"originalsprog: {f['sprog']}")
    if t["kind"] == "tv" and f.get("saesoner") is not None:
        linjer.append(f"sæsoner: {f['saesoner']} · afsnit: {f.get('afsnit') if f.get('afsnit') is not None else 'ukendt'}")
    if t["kind"] == "movie" and f.get("spilletid"):
        linjer.append(f"spilletid: {f['spilletid']} min")
    if f.get("noegleord"):
        linjer.append("nøgleord: " + ", ".join(f["noegleord"][:20]))
    linjer.append("beskrivelse fra TMDB: " + ((f.get("tekst_da") or f.get("tekst_en") or "ingen")[:900]))
    return "\n".join(linjer)


def bruger_tekst(batch):
    return f"Mærk disse {len(batch)} titler.\n\n" + "\n\n".join(titel_tekst(t) for t in batch)


# ---------------------------------------------------------------- kontrol af svaret

def _skala(v):
    """Værdien som et af skalaens tal eller None. Kaster ValueError ved alt andet."""
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError("ikke et tal")
    for s in katalog.SKALA:
        if abs(v - s) < 1e-6:
            return s
    raise ValueError(f"{v} er ikke på skalaen")


def valider(tekst, batch):
    """AI'ens svar → {(kind, tmdb): {marks, ekstra, advarsler, kendskab, beskrivelse}}. Kaster ValueError med årsagen, hvis svaret ikke holder skemaet."""
    a, b = tekst.find("{"), tekst.rfind("}")
    if a < 0 or b <= a:
        raise ValueError("svaret er ikke JSON")
    try:
        d = json.loads(tekst[a:b + 1])
    except ValueError:
        raise ValueError("svaret er ikke gyldig JSON")
    rows = d.get("titler") if isinstance(d, dict) else None
    if not isinstance(rows, list):
        raise ValueError("feltet titler mangler")
    svar = {str(r.get("id")): r for r in rows if isinstance(r, dict)}
    adv = [x["key"] for x in katalog.ADVARSLER]
    eks = [x["key"] for x in katalog.EKSTRA]
    ud = {}
    for t in batch:
        tid = f"{t['kind']}:{t['tmdb']}"
        r = svar.get(tid)
        if not r:
            raise ValueError(f"titlen {tid} mangler i svaret")
        k = r.get("kendskab")
        if isinstance(k, bool) or not isinstance(k, (int, float)) or not 0 <= k <= 1:
            raise ValueError(f"{tid}: kendskab skal være et tal fra 0 til 1")
        besk = r.get("beskrivelse")
        if not isinstance(besk, str) or not besk.strip():
            raise ValueError(f"{tid}: beskrivelsen mangler")
        dele = {}
        for felt, keys in (("p", katalog.ai_keys(t["kind"])), ("x", eks), ("a", adv)):
            src = r.get(felt)
            if not isinstance(src, dict):
                raise ValueError(f"{tid}: feltet {felt} mangler")
            dele[felt] = {}
            for key in keys:
                if key not in src:
                    raise ValueError(f"{tid}: punktet {key} mangler")
                try:
                    dele[felt][key] = _skala(src[key])
                except ValueError as e:
                    raise ValueError(f"{tid}: {key} – {e}")
        if not er_nordisk(t["facts"]):
            dele["x"]["kendt_dk"] = None                         # gælder kun nordiske titler
        if k < 0.4:
            dele["x"] = {key: None for key in eks}                # ry kan ikke læses af TMDB's tekst
        ud[(t["kind"], t["tmdb"])] = {"marks": dele["p"], "ekstra": dele["x"], "advarsler": dele["a"],
                                      "kendskab": round(float(k), 2), "beskrivelse": " ".join(besk.split())[:200]}
    return ud


# ---------------------------------------------------------------- kaldet

def _post(payload, key):
    import httpx
    r = httpx.post(URL, json=payload, timeout=180,
                   headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        body = r.json()
    except ValueError:
        body = {}
    return r.status_code, body


def _log(formaal, model, n, ind, ud, kr, ms, forsoeg, fejl):
    con = D["db"]()
    try:
        with con:
            con.execute("INSERT INTO b_ai_log (ts, formaal, udbyder, model, prompt_version, titler, tokens_ind, tokens_ud, pris_kr, ms, forsoeg, fejl) "
                        "VALUES (datetime('now','localtime'),?,?,?,?,?,?,?,?,?,?,?)",
                        (formaal, "anthropic", model, PROMPT_VERSION, n, ind, ud, kr, ms, forsoeg, (fejl or "")[:300]))
    finally:
        con.close()


def maerk_batch(batch, model, formaal="maerkning", kurs=KURS):
    """Mærk op til 5 titler af samme type i ét kald. Returnerer (resultat fra valider, pris i kr.).
    Kaster AIFejl, hvis udbyderen ikke svarer, eller svaret afvises tre gange. Hvert forsøg skrives i AI-loggen."""
    key = noegle()
    if not key:
        raise AIFejl("ANTHROPIC_API_KEY mangler i fangarr.env")
    if model not in MODELLER:
        raise AIFejl(f"ukendt model: {model}")
    kind = batch[0]["kind"]
    payload = {"model": model, "max_tokens": MAX_TOKENS, "system": system_tekst(kind),
               "messages": [{"role": "user", "content": bruger_tekst(batch)}], **MODELLER[model].get("ekstra", {})}
    post = D.get("ai_post") or _post
    kr_alt, sidste, kode = 0.0, "", 0
    for forsoeg in range(1, FORSOEG + 1):
        t0 = time.time()
        ind = ud = 0
        try:
            kode, body = post(payload, key)
        except Exception as e:
            kode, body, sidste = 0, {}, f"intet svar ({e.__class__.__name__})"
        else:
            u = body.get("usage") or {}
            ind, ud = int(u.get("input_tokens") or 0), int(u.get("output_tokens") or 0)
            if kode != 200:
                sidste = f"HTTP {kode}: {str((body.get('error') or {}).get('message') or '')[:160]}"
            elif body.get("stop_reason") == "max_tokens":
                sidste = "svaret blev afbrudt (for langt)"
            else:
                tekst = "".join(b.get("text") or "" for b in body.get("content") or [] if isinstance(b, dict) and b.get("type") == "text")
                try:
                    res = valider(tekst, batch)
                    sidste = ""
                except ValueError as e:
                    sidste = f"svar afvist: {e}"
        kr = pris_kr(model, ind, ud, kurs)
        kr_alt += kr
        _log(formaal, model, len(batch), ind, ud, kr, int((time.time() - t0) * 1000), forsoeg, sidste)
        if not sidste:
            return res, kr_alt
        if kode in (400, 401, 403, 404) or sidste.startswith("svaret blev afbrudt"):   # nyt forsøg hjælper ikke (og et afbrudt svar er dyrt)
            break
        if forsoeg < FORSOEG:
            time.sleep(D.get("ai_pause", 2) * forsoeg * (5 if kode in (429, 529) else 1))
    raise AIFejl(sidste, kode)


def spoerg(system, bruger, model, formaal, antal, tjek, kurs=KURS):
    """Ét kald med fri instruks (3.21.0, bruges til at sortere nøgleord). tjek(tekst) giver resultatet eller kaster ValueError.
    Samme forsøg, log og fejlhåndtering som maerk_batch. Returnerer (resultat, pris i kr.)."""
    key = noegle()
    if not key:
        raise AIFejl("ANTHROPIC_API_KEY mangler i fangarr.env")
    if model not in MODELLER:
        raise AIFejl(f"ukendt model: {model}")
    payload = {"model": model, "max_tokens": MAX_TOKENS, "system": system, "messages": [{"role": "user", "content": bruger}], **MODELLER[model].get("ekstra", {})}
    post = D.get("ai_post") or _post
    kr_alt, sidste, kode = 0.0, "", 0
    for forsoeg in range(1, FORSOEG + 1):
        t0 = time.time()
        ind = ud = 0
        try:
            kode, body = post(payload, key)
        except Exception as e:
            kode, body, sidste = 0, {}, f"intet svar ({e.__class__.__name__})"
        else:
            u = body.get("usage") or {}
            ind, ud = int(u.get("input_tokens") or 0), int(u.get("output_tokens") or 0)
            if kode != 200:
                sidste = f"HTTP {kode}: {str((body.get('error') or {}).get('message') or '')[:160]}"
            elif body.get("stop_reason") == "max_tokens":
                sidste = "svaret blev afbrudt (for langt)"
            else:
                tekst = "".join(b.get("text") or "" for b in body.get("content") or [] if isinstance(b, dict) and b.get("type") == "text")
                try:
                    res = tjek(tekst)
                    sidste = ""
                except ValueError as e:
                    sidste = f"svar afvist: {e}"
        kr = pris_kr(model, ind, ud, kurs)
        kr_alt += kr
        _log(formaal, model, antal, ind, ud, kr, int((time.time() - t0) * 1000), forsoeg, sidste)
        if not sidste:
            return res, kr_alt
        if kode in (400, 401, 403, 404) or sidste.startswith("svaret blev afbrudt"):
            break
        if forsoeg < FORSOEG:
            time.sleep(D.get("ai_pause", 2) * forsoeg * (5 if kode in (429, 529) else 1))
    raise AIFejl(sidste, kode)
