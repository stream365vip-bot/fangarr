"""3.16.0 (Buddy etape 1a): WAL-tilstand, tabellerne og kataloget med de 60 punkter. Ingen AI, ingen kald ud af huset."""
import sqlite3
from collections import Counter

from app import buddy, main
from app.buddy import katalog


def test_wal_er_slaaet_til(client):
    con = main.db()
    try:
        assert con.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    finally:
        con.close()
    assert main.wal_mode() == "wal"          # kan kaldes igen uden at ændre noget


def test_kopi_med_backup_faar_alt_med(client):
    """Med WAL skal en kopi tages med SQLite selv – så kommer også det nyeste med."""
    main.kv_set("buddy_test_kopi", "ja")
    src = sqlite3.connect(main.DB_PATH)
    dst = sqlite3.connect(main.DB_PATH + ".kopi")
    try:
        src.backup(dst)
        assert dst.execute("SELECT COUNT(*) FROM b_param").fetchone()[0] == 60
    finally:
        src.close()
        dst.close()


def test_tabeller_findes(client):
    con = main.db()
    try:
        names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        con.close()
    assert {"b_param", "b_title", "b_ai_log", "b_job_run", "b_profile"} <= names


def test_katalog_60_punkter():
    P = katalog.PUNKTER
    assert len(P) == 60 and [p["nr"] for p in P] == list(range(1, 61))
    assert len({p["key"] for p in P}) == 60 and len({p["navn"] for p in P}) == 60
    assert Counter(p["gruppe"] for p in P) == {"genrer": 18, "stemning": 8, "tempo": 10, "miljo": 8, "form": 10, "graenser": 6}
    assert {p["gruppe"] for p in P} == {g for g, _ in katalog.GRUPPER}
    assert all(p["kilde"] in ("tmdb", "ai", "tmdb+ai") and p["rolle"] in "SFOG" and p["regel"].strip() for p in P)
    assert all(p["rolle"] == "G" for p in P if p["gruppe"] == "graenser")


def test_ai_punkter():
    film, serie = katalog.ai_keys("movie"), katalog.ai_keys("tv")
    assert len(film) == 31 and len(serie) == 41 and "sand_historie" in film and "action" not in film
    assert set(serie) - set(film) == {"action", "eventyr", "scifi", "fantasy", "historisk", "krig", "musik", "thriller", "gys", "romantik"}
    assert len(katalog.ADVARSLER) == 5 and not {a["key"] for a in katalog.ADVARSLER} & {p["key"] for p in katalog.PUNKTER}


def test_navne_fra_godkendelsen():
    navne = {p["navn"] for p in katalog.PUNKTER}
    assert {"Krimi", "Mysterie", "Historisk", "Krig", "Western", "Musik", "Serie", "Britisk/irsk", "Kort spilletid", "Lang spilletid",
            "Ældre titler (før 1990)", "Nøgenhed og seksuelt indhold", "Familievenlig", "Nordisk"} <= navne
    assert not navne & {"Børnevenlig", "Brede hits", "Klassiker (før 1990)", "Dansk/nordisk sprog", "Britisk"}


def test_katalog_4_kendt_bedoemt_og_kult_er_ikke_smagspunkter():
    """3.17.1: de fire punkter er ude af de 60. Kult og Kendt i Danmark er mærker for sig, og grænserne for kendt/overset er faste."""
    assert katalog.KATALOG_VERSION >= 4
    assert not {p["key"] for p in katalog.PUNKTER} & {"kendt", "mindre_kendt", "hoejt_bedoemt", "kult", "kendt_dk", "historisk_krig"}
    assert not {p["navn"] for p in katalog.PUNKTER} & {"Kendte titler", "Mindre kendte titler", "Højt bedømt", "Kult", "Krimi/mysterie", "Historisk/krig"}
    assert [e["key"] for e in katalog.EKSTRA] == ["kult", "kendt_dk"] and "popularitet" not in dict(katalog.GRUPPER)
    assert katalog.UDBREDELSE == {"movie": {"kendt": 5000, "overset": 250}, "tv": {"kendt": 1200, "overset": 30}} and katalog.UDBREDELSE_VERSION == 1
    assert set(katalog.SERIE_ALTID_AI) | set(katalog.SERIE_SAMMENLAGT) == set(katalog.ai_keys("tv")) - set(katalog.ai_keys("movie"))


def test_sync_retter_og_fjerner(client):
    con = main.db()
    with con:
        con.execute("UPDATE b_param SET navn='Forkert' WHERE key='action'")
        con.execute("INSERT INTO b_param (key, nr, gruppe, navn) VALUES ('gammelt', 99, 'genrer', 'Findes ikke mere')")
    con.close()
    assert buddy.sync_katalog() == 60
    P = {p["key"]: p for p in buddy.punkter()}
    assert len(P) == 60 and P["action"]["navn"] == "Action" and "gammelt" not in P
    assert P["action"]["serie_ai"] == 1 and P["drama"]["serie_ai"] == 0 and P["moerk"]["katalog_version"] == katalog.KATALOG_VERSION


def test_api(client):
    r = client.get("/api/buddy")
    assert r.status_code == 200
    d = r.json()
    assert d["etape"] == "1c" and d["antal"] == 60 and d["katalog_version"] == katalog.KATALOG_VERSION
    assert d["db"]["journal_mode"] == "wal" and d["ai_film"] == 31 and d["ai_serie"] == 41
    assert [g["navn"] for g in d["grupper"]][-2:] == ["Form og sprog", "Grænser"] and [e["navn"] for e in d["ekstra"]] == ["Kult", "Kendt i Danmark"]
    assert sum(len(g["punkter"]) for g in d["grupper"]) == 60 and len(d["advarsler"]) == 5 and len(d["regler"]) == 10
    assert [x["v"] for x in d["skala"]] == [0, 0.3, 0.6, 1, None]
