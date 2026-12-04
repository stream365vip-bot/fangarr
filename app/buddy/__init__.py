"""Buddy – personlige anbefalinger i guiden (planlagt 4. dec. 2026). Etape 1a (Fangarr 3.16.0): fundamentet.

Plan: claude/buddy-teknisk-plan.md (version 2.1), claude/buddy-etape-1-byggeplan.md og claude/buddy-katalog.md i projektet.

Etape 1a laver kun tabellerne og lægger de 60 punkter ind. Der er INGEN AI, ingen kald til Plex eller TMDB,
intet baggrundsjob og intet i guiden. Kunderne ser ingenting.
- 1b: titelkatalog fra Plex og TMDB + jobstyring.   - 1c: AI-mærkning, AI-log, lofter og modeltest.

Tabeller (alle begynder med b_):
  b_param    de 60 punkter – skrives fra katalog.py ved hver start (koden er sandheden)
  b_title    én række pr. film/serie: fakta fra TMDB, mærker, advarsler, kendskab, model og versioner (fyldes i 1b/1c)
  b_ai_log   hvert AI-kald: formål, model, tokens, pris, svartid, forsøg, fejl (fyldes i 1c)
  b_job_run  hver kørsel af et natjob: type, start, slut, status, antal, fejl (fyldes i 1b)
  b_profile  profiler pr. konto (fyldes i etape 2 – med fra starten, så datamodellen ikke skal laves om)
"""
from fastapi import APIRouter

from . import katalog

admin = APIRouter(prefix="/api/buddy")      # Fangarr (bag Authelia)
D = {}
ETAPE = "1a"


def setup(**deps):
    D.update(deps)


def _run(sql, args=()):
    con = D["db"]()
    try:
        with con:
            return con.execute(sql, args).lastrowid
    finally:
        con.close()


def _rows(sql, args=()):
    con = D["db"]()
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()


def init():
    _run("CREATE TABLE IF NOT EXISTS b_param (key TEXT PRIMARY KEY, nr INTEGER, gruppe TEXT, navn TEXT, kilde TEXT, serie_ai INTEGER DEFAULT 0,"
         " rolle TEXT, regel TEXT, katalog_version INTEGER)")
    _run("CREATE TABLE IF NOT EXISTS b_title (kind TEXT NOT NULL, tmdb INTEGER NOT NULL, title TEXT, year INTEGER, plex_key TEXT,"
         " facts TEXT, facts_at TEXT, tmdb_marks TEXT, ai_marks TEXT, advarsler TEXT, kendskab REAL, beskrivelse TEXT,"
         " model TEXT, prompt_version INTEGER, katalog_version INTEGER, marked_at TEXT,"
         " status TEXT DEFAULT 'ny', fejl INTEGER DEFAULT 0, fejl_tekst TEXT, created TEXT, PRIMARY KEY (kind, tmdb))")
    _run("CREATE TABLE IF NOT EXISTS b_ai_log (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, formaal TEXT, udbyder TEXT, model TEXT,"
         " prompt_version INTEGER, titler INTEGER DEFAULT 0, tokens_ind INTEGER DEFAULT 0, tokens_ud INTEGER DEFAULT 0, pris_kr REAL DEFAULT 0,"
         " ms INTEGER DEFAULT 0, forsoeg INTEGER DEFAULT 1, fejl TEXT)")
    _run("CREATE INDEX IF NOT EXISTS b_ai_log_ts ON b_ai_log (ts)")
    _run("CREATE TABLE IF NOT EXISTS b_job_run (id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT, start TEXT, slut TEXT, puls TEXT,"
         " status TEXT, titler INTEGER DEFAULT 0, profiler INTEGER DEFAULT 0, fejl TEXT)")
    _run("CREATE TABLE IF NOT EXISTS b_profile (id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER, plex_user_id INTEGER, navn TEXT,"
         " type TEXT DEFAULT 'voksen', master INTEGER DEFAULT 0, maa_bruge INTEGER DEFAULT 0, maa_koebe INTEGER DEFAULT 0, loft INTEGER,"
         " status TEXT DEFAULT 'aktiv', created TEXT)")
    sync_katalog()


def sync_katalog():
    """Læg kataloget fra koden i b_param: nye punkter kommer til, ændrede rettes, og punkter, der ikke findes mere, fjernes."""
    con = D["db"]()
    try:
        with con:
            keys = [p["key"] for p in katalog.PUNKTER]
            for p in katalog.PUNKTER:
                con.execute("INSERT OR REPLACE INTO b_param (key, nr, gruppe, navn, kilde, serie_ai, rolle, regel, katalog_version) VALUES (?,?,?,?,?,?,?,?,?)",
                            (p["key"], p["nr"], p["gruppe"], p["navn"], p["kilde"], 1 if p["serie_ai"] else 0, p["rolle"], p["regel"], katalog.KATALOG_VERSION))
            con.execute(f"DELETE FROM b_param WHERE key NOT IN ({','.join('?' * len(keys))})", keys)
    finally:
        con.close()
    return len(katalog.PUNKTER)


def punkter():
    return _rows("SELECT * FROM b_param ORDER BY nr")


def overblik():
    P = punkter()
    con = D["db"]()
    try:
        mode = con.execute("PRAGMA journal_mode").fetchone()[0]
        titler = con.execute("SELECT COUNT(*) FROM b_title").fetchone()[0]
    finally:
        con.close()
    grupper = [{"key": g, "navn": navn, "note": katalog.GRUPPE_NOTE.get(g, ""), "punkter": [p for p in P if p["gruppe"] == g]} for g, navn in katalog.GRUPPER]
    return {"etape": ETAPE, "katalog_version": katalog.KATALOG_VERSION, "antal": len(P),
            "ai_film": len(katalog.ai_keys("movie")), "ai_serie": len(katalog.ai_keys("tv")),
            "grupper": grupper, "advarsler": katalog.ADVARSLER, "advarsel_note": katalog.ADVARSEL_NOTE, "regler": katalog.AI_REGLER,
            "skala": [{"v": 0, "t": "ikke til stede"}, {"v": 0.3, "t": "i begrænset omfang"}, {"v": 0.6, "t": "tydeligt til stede"},
                      {"v": 1, "t": "centralt for titlen"}, {"v": None, "t": "for lidt at gå ud fra"}],
            "titler": titler, "db": {"journal_mode": mode}}


@admin.get("")
def a_overblik():
    return overblik()
