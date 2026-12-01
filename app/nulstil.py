"""Nulstil en kundes spor i guiden og Find og ønsk (3.3.7, Jesper 1. dec. 2026).

Bruges, når en kundes konto har været brugt til test. Uden --udfoer vises kun, hvad der findes (ændrer intet).

    docker exec fangarr python -m app.nulstil "Aja L. Larsen"
    docker exec fangarr python -m app.nulstil "Aja L. Larsen" --udfoer

Med --udfoer tages først en kopi af databasen (/opt/fangarr/data/backup/foer-nulstil-<tid>.db), og derefter slettes:
- guidens ønsker (f_wish), fulgte titler (f_follow), forslag (f_sugg, f_sugg_run) og henvendelser fra guiden (g_msg)
- Stream-point-bevægelserne – erstattes af én linje med den nuværende saldo ("Startsaldo"), så pointene bliver stående
- med --fjern-koeb også Stream-point-køb, der ligger på næste betaling (k_adjust med teksten "Stream-point …")
Rører IKKE: Seerr-ønsker, film og serier i Plex/radarr/sonarr, kundekortet, betalinger, tidslinjen.
Guidens egne filer (regler accepteret, valg, statistik) nulstilles med nulstil.py i nyt-containeren.
"""
import datetime
import os
import sqlite3
import sys

from . import main


def _db():
    con = sqlite3.connect(main.DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    return con


def _q(con, sql, args=()):
    try:
        return con.execute(sql, args).fetchall()
    except sqlite3.OperationalError:
        return []


def find_customer(con, name):
    hits = _q(con, "SELECT id, name, status FROM k_customers WHERE name LIKE ? ORDER BY name", (f"%{name}%",))
    if len(hits) != 1:
        print(f"Fandt {len(hits)} kunder med \"{name}\" i navnet – skriv mere af navnet, så der kun er én:")
        for h in hits:
            print(f"  - {h['name']} (kunde {h['id']}, {h['status']})")
        return None
    return hits[0]


def report(con, c):
    cid = c["id"]
    pids = [r["plex_user_id"] for r in _q(con, "SELECT plex_user_id FROM k_services WHERE customer_id=? AND service='plex' AND plex_user_id IS NOT NULL", (cid,))]
    ph = ",".join("?" * len(pids)) or "NULL"
    bal = (_q(con, "SELECT COALESCE(SUM(delta),0) n FROM p_ledger WHERE customer_id=? AND undone=0", (cid,)) or [{"n": 0}])[0]["n"]
    r = {
        "cid": cid, "pids": pids, "balance": int(bal),
        "wish": _q(con, f"SELECT request_id, title FROM f_wish WHERE customer_id=? OR plex_user_id IN ({ph})", (cid, *pids)),
        "follow": _q(con, f"SELECT kind, tmdb, title FROM f_follow WHERE uid IN ({ph})", tuple(pids)),
        "sugg": _q(con, f"SELECT COUNT(*) n FROM f_sugg WHERE uid IN ({ph})", tuple(pids))[0]["n"] if pids else 0,
        "msg": _q(con, f"SELECT id, kind, status FROM g_msg WHERE customer_id=? OR plex_user_id IN ({ph})", (cid, *pids)),
        "ledger": _q(con, "SELECT id, delta, kind, text, created FROM p_ledger WHERE customer_id=? ORDER BY id", (cid,)),
        "koeb": _q(con, "SELECT id, amount, text, remaining FROM k_adjust WHERE customer_id=? AND text LIKE 'Stream-point%' AND remaining>0", (cid,)),
    }
    print(f"Kunde: {c['name']} (kunde {cid}, {c['status']}) – Plex-konti: {', '.join(map(str, pids)) or 'ingen'}")
    print(f"Stream-point nu: {r['balance']} (bliver stående)")
    print(f"Ønsker fra guiden: {len(r['wish'])}" + "".join(f"\n  - {w['title']}" for w in r["wish"][:20]))
    print(f"Titler, kunden følger: {len(r['follow'])}" + "".join(f"\n  - {f['title']}" for f in r["follow"][:20]))
    print(f"Forslag (\"Fordi du så …\"): {r['sugg']} – beregnes igen")
    print(f"Henvendelser fra guiden (fejlmeldinger m.m.): {len(r['msg'])}")
    print(f"Pointbevægelser: {len(r['ledger'])}" + "".join(f"\n  - {l['created'][:16]}  {l['delta']:+d}  {l['kind']}  {l['text']}" for l in r["ledger"][-15:]))
    print(f"Stream-point-køb på næste betaling: {len(r['koeb'])}" + "".join(f"\n  - {k['amount']:.2f} kr.  {k['text']}" for k in r["koeb"]))
    if r["koeb"]:
        print("  → Er det testkøb, så tilføj --fjern-koeb, ellers betaler kunden for dem.")
    return r


def run(con, c, r, fjern_koeb):
    os.makedirs(os.path.join(main.DATA_DIR, "backup"), exist_ok=True)
    bak = os.path.join(main.DATA_DIR, "backup", "foer-nulstil-" + datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S") + ".db")
    dst = sqlite3.connect(bak)
    con.backup(dst)
    dst.close()
    print(f"Kopi af databasen: {bak}")
    cid, pids = r["cid"], r["pids"]
    ph = ",".join("?" * len(pids)) or "NULL"
    now = datetime.datetime.now().isoformat(timespec="seconds")
    with con:
        con.execute(f"DELETE FROM f_wish WHERE customer_id=? OR plex_user_id IN ({ph})", (cid, *pids))
        if pids:
            con.execute(f"DELETE FROM f_follow WHERE uid IN ({ph})", tuple(pids))
            con.execute(f"DELETE FROM f_sugg WHERE uid IN ({ph})", tuple(pids))
            _q(con, f"DELETE FROM f_sugg_run WHERE uid IN ({ph})", tuple(pids))
        con.execute(f"DELETE FROM g_msg WHERE customer_id=? OR plex_user_id IN ({ph})", (cid, *pids))
        con.execute("DELETE FROM p_ledger WHERE customer_id=?", (cid,))
        if r["balance"]:
            con.execute("INSERT INTO p_ledger (customer_id, plex_user_id, delta, kind, text, created, points) VALUES (?,?,?,?,?,?,0)",
                        (cid, pids[0] if pids else None, r["balance"], "ret", "Startsaldo", now))
        if fjern_koeb:
            for k in r["koeb"]:
                con.execute("DELETE FROM k_adjust WHERE id=?", (k["id"],))
    print(f"Nulstillet: {len(r['wish'])} ønsker, {len(r['follow'])} fulgte titler, {r['sugg']} forslag, {len(r['msg'])} henvendelser, "
          f"{len(r['ledger'])} pointbevægelser → 1 linje \"Startsaldo\" {r['balance']} point"
          + (f", {len(r['koeb'])} køb fjernet fra næste betaling" if fjern_koeb and r["koeb"] else "") + ".")
    print("Fortryd: stop Fangarr, kopiér kopien tilbage til /opt/fangarr/data/fangarr.db, og start Fangarr igen.")


def cli(argv):
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 1
    con = _db()
    c = find_customer(con, args[0])
    if not c:
        return 1
    r = report(con, c)
    if "--udfoer" in argv:
        print()
        run(con, c, r, "--fjern-koeb" in argv)
    else:
        print("\nIntet er ændret. Kør igen med --udfoer for at nulstille.")
    return 0


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1:]))
