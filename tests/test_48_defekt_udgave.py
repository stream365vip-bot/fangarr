"""3.22.0 – defekt udgave: samme udgave fejler flere gange → spærres i sonarr2, trackerens pause ophæves, afsnittet søges igen.
Baggrund: TorrentLeech gav fejl 500 på én torrent (Abbott Elementary S06E02) 44 gange 5. dec. 2026."""
import datetime
import sqlite3

import pytest

from app import hentegraense as hg

REL = "Abbott.Elementary.S06E02.Check-Ins.1080p.DSNP.WEB-DL.DDP5.1.H.264-FLUX"
IDX = "TorrentLeech (Prowlarr)"
NOW = datetime.datetime(2026, 12, 5, 10, 0, tzinfo=datetime.timezone.utc)


def rec(minutes_ago, release=REL, indexer=IDX, limit=False):
    t = (NOW - datetime.timedelta(minutes=minutes_ago)).isoformat()
    out = [{"time": t, "message": f"Couldn't add release '{release}' from Indexer {indexer} to download queue.", "exception": ""}]
    if limit:
        out.append({"time": t, "message": "API Grab Limit reached for http://prowlarr:9696/3/download?file=" + release})
    return out


class Sonarr:
    """Efterligner de dele af sonarr2's API, modulet bruger."""
    def __init__(self, records, has_file=False, test_ok=True):
        self.records, self.has_file, self.test_ok = records, has_file, test_ok
        self.profiles, self.calls, self.next_id = [], [], 1

    def __call__(self, inst, method, path, **kw):
        self.calls.append((method, path, kw.get("json")))
        if path == "/log":
            return {"records": self.records if kw["params"]["page"] == 1 else []}
        if path == "/parse":
            return {"series": {"id": 7, "title": "Abbott Elementary"},
                    "episodes": [{"id": 702, "seasonNumber": 6, "episodeNumber": 2, "monitored": True, "hasFile": self.has_file}]}
        if path == "/indexer" and method == "GET":
            return [{"id": 3, "name": IDX}, {"id": 1, "name": "Superbits (Prowlarr)"}]
        if path == "/indexer/test":
            if not self.test_ok:
                raise RuntimeError("test fejlede")
            return None
        if path == "/releaseprofile" and method == "GET":
            return [dict(p) for p in self.profiles]
        if path == "/releaseprofile" and method == "POST":
            p = dict(kw["json"], id=self.next_id)
            self.next_id += 1
            self.profiles.append(p)
            return p
        if path.startswith("/releaseprofile/"):
            pid = int(path.rsplit("/", 1)[1])
            self.profiles = [p for p in self.profiles if p["id"] != pid]
            if method == "PUT":
                self.profiles.append(dict(kw["json"]))
            return None
        if path == "/queue":
            return {"records": []}
        if path == "/episode":
            return [{"id": 702, "seasonNumber": 6, "episodeNumber": 2, "monitored": True, "hasFile": self.has_file,
                     "airDateUtc": "2026-12-01T00:00:00Z"}]
        if path == "/command":
            return {}
        raise AssertionError(f"uventet kald {method} {path}")


@pytest.fixture
def env(tmp_path, monkeypatch):
    old = dict(hg._d)
    kv, sent = {}, []
    f = str(tmp_path / "t.db")

    def db():
        con = sqlite3.connect(f)
        con.row_factory = sqlite3.Row
        return con

    class Log:
        def info(self, *a): pass
        def warning(self, *a): pass

    def make(sonarr):
        hg.setup(arr=sonarr, sonarr=lambda: {"name": "sonarr2"}, db=db, telegram=sent.append,
                 write_log=lambda *a: None, kv_get=lambda k, d=None: kv.get(k, d), kv_set=kv.__setitem__, log=Log())
        return sonarr
    monkeypatch.setattr(hg, "_utcnow", lambda: NOW)
    monkeypatch.setattr(hg, "ENABLED", True)
    yield type("E", (), {"make": staticmethod(make), "kv": kv, "sent": sent, "db": staticmethod(db)})
    hg._d.clear()
    hg._d.update(old)


def test_failed_adds_and_gap():
    recs = rec(30) + rec(29) + rec(10)          # 30 og 29 min. siden er samme forsøg
    assert [n for n, _i, _t in hg.failed_adds(recs)] == [REL] * 3
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE grab_fail (release TEXT PRIMARY KEY, indexer TEXT, count INTEGER, first_at TEXT, last_at TEXT,"
                " blocked_at TEXT, series TEXT, labels TEXT)")
    assert hg.count_failures(con, hg.failed_adds(rec(30) + rec(29))) == []
    assert con.execute("SELECT count FROM grab_fail").fetchone()[0] == 1
    assert hg.count_failures(con, hg.failed_adds(rec(10))) == [REL]


def test_one_failure_blocks_nothing(env):
    s = env.make(Sonarr(rec(5, limit=True)))
    hg.tick()
    assert s.profiles == []
    assert len(env.sent) == 1 and "hentegrænse" in env.sent[0] and "for meget på én gang" not in env.sent[0]


def test_burst_from_real_limit_is_not_blocked(env):
    recs = []
    for i in range(6):                          # seks forskellige udgaver afvist inden for samme minut
        recs += rec(5, release=f"Show.S01E0{i}.1080p-GRP", indexer="Superbits (Prowlarr)", limit=True)
    s = env.make(Sonarr(recs + rec(5, release="Show.S01E00.1080p-GRP", indexer="Superbits (Prowlarr)")))
    hg.tick()
    assert s.profiles == []


def test_second_failure_blocks_tests_and_searches(env):
    s = env.make(Sonarr(rec(40, limit=True) + rec(10, limit=True)))
    hg.tick()
    assert len(s.profiles) == 1
    p = s.profiles[0]
    assert p["name"] == "Fangarr – defekte udgaver (TorrentLeech)" and p["ignored"] == [REL] and p["indexerId"] == 3
    assert ("POST", "/indexer/test", {"id": 3, "name": IDX}) in s.calls
    assert any(c[0] == "POST" and c[1] == "/command" and c[2]["episodeIds"] == [702] for c in s.calls)   # søgt i samme runde
    dead = [m for m in env.sent if "defekt udgave" in m]
    assert len(dead) == 1 and REL in dead[0] and "ophævet sonarr2's pause af TorrentLeech" in dead[0]
    st = hg.state()
    assert st["dead"][0]["release"] == REL and st["dead"][0]["labels"] == "S06E02"
    # næste runde med samme log: ingen ny spærring og ingen ny besked
    n = len(env.sent)
    hg.tick()
    assert len(s.profiles) == 1 and len(env.sent) == n


def test_second_release_is_added_to_same_profile(env):
    s = env.make(Sonarr(rec(40) + rec(10)))
    hg.tick()
    other = REL.replace("FLUX", "NTb")
    s.records = rec(40, release=other) + rec(10, release=other)
    env.kv["grab_fail_seen"] = (NOW - datetime.timedelta(hours=2)).isoformat()
    hg.tick()
    assert len(s.profiles) == 1 and s.profiles[0]["ignored"] == [REL, other]


def test_no_block_when_episode_is_home(env):
    s = env.make(Sonarr(rec(40) + rec(10), has_file=True))
    hg.tick()
    assert s.profiles == [] and env.sent == []


def test_failed_indexer_test_is_told(env):
    env.make(Sonarr(rec(40) + rec(10), test_ok=False))
    hg.tick()
    assert "kunne ikke ophæve" in [m for m in env.sent if "defekt udgave" in m][0]


def test_unblock_after_days(env, monkeypatch):
    s = env.make(Sonarr(rec(40) + rec(10)))
    hg.tick()
    assert len(s.profiles) == 1
    later = NOW + datetime.timedelta(days=hg.DEAD_DAYS, hours=2)
    monkeypatch.setattr(hg, "_utcnow", lambda: later)
    s.records = []
    hg.tick()
    assert s.profiles == [] and hg.state()["dead"] == []
