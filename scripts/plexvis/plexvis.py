#!/usr/bin/env python3
"""Plex-hjælper til Fangarr "Find og ønsk" (29. nov. 2026) – ligger på Mediabox i /opt/scripts/plexvis/.

Får en ny film/et nyt afsnit i Plex på få sekunder: beder rclone hente en frisk mappeliste fra feeder for netop den
mappe (rclone rc vfs/refresh – rclone husker ellers mappelister i 1 min) og beder derefter Plex scanne mappen.

Køres af Fangarr på feeder via SSH med en nøgle, der KUN må køre dette script (authorized_keys: from=…,command=…,
restrict). Mappen kommer i SSH_ORIGINAL_COMMAND (eller som første argument ved test i hånden) og skal ligge under
/mnt/unionfs/Media/. rclones login læses fra /etc/default/saltbox_managed_rclone_feeder og Plex' token fra Plex'
Preferences.xml – begge med sudo, hver gang, og de skrives aldrig ud eller i loggen. Log: plexvis.log ved siden af.
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.request

UNION = "/mnt/unionfs/"
ALLOWED = "/mnt/unionfs/Media/"
ENVF = "/etc/default/saltbox_managed_rclone_feeder"
RC = "http://127.0.0.1:5572/"
PREFS = "/opt/plex/Library/Application Support/Plex Media Server/Preferences.xml"
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plexvis.log")
T0 = time.time()


def log(msg):
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 1_000_000:
            os.replace(LOG, LOG + ".1")
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def done(ok, msg):
    secs = round(time.time() - T0, 1)
    log(("OK " if ok else "FEJL ") + f"{msg} ({secs} sek.)")
    print(("ok " if ok else "fejl ") + f"{msg} ({secs} sek.)")
    sys.exit(0 if ok else 1)


def sudo_read(args):
    r = subprocess.run(["sudo", "-n"] + args, capture_output=True, text=True, timeout=10)
    return r.stdout


def rc_login():
    vals = {}
    for line in sudo_read(["cat", ENVF]).splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            vals[k.strip()] = v.strip().strip("'\"")
    return vals.get("RCLONE_RC_USER", ""), vals.get("RCLONE_RC_PASS", "")


def rc(cmd, params, login):
    req = urllib.request.Request(RC + cmd, data=json.dumps(params).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    if login[0]:
        req.add_header("Authorization", "Basic " + base64.b64encode(f"{login[0]}:{login[1]}".encode()).decode())
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read() or b"{}")


def plex(path, token, params=None, code_only=False):
    cmd = ["docker", "exec", "plex", "curl", "-s", "-G", "-H", "Accept: application/json", "-H", f"X-Plex-Token: {token}"]
    if code_only:
        cmd += ["-o", "/dev/null", "-w", "%{http_code}"]
    for k, v in (params or {}).items():
        cmd += ["--data-urlencode", f"{k}={v}"]
    cmd.append("http://localhost:32400" + path)
    return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout


def main():
    folder = (os.environ.get("SSH_ORIGINAL_COMMAND") or (sys.argv[1] if len(sys.argv) > 1 else "")).strip()
    if (not folder.startswith(ALLOWED) or ".." in folder or len(folder) > 500
            or any(ord(c) < 32 for c in folder)):
        done(False, "ugyldig mappe")
    rel = folder[len(UNION):].rstrip("/")
    login = rc_login()
    try:
        rc("vfs/refresh", {"dir": os.path.dirname(rel)}, login)
    except Exception as e:
        log(f"rclone: kunne ikke opdatere {os.path.dirname(rel)} ({type(e).__name__})")
    for _ in range(20):                     # op til 10 sek.
        try:
            if os.path.isdir(folder) and any(os.scandir(folder)):
                break
        except OSError:
            pass
        try:
            rc("vfs/refresh", {"dir": rel}, login)
        except Exception:
            pass
        time.sleep(0.5)
    else:
        done(False, f"mappen er ikke synlig på Mediabox endnu: {rel}")
    token = sudo_read(["grep", "-oP", 'PlexOnlineToken="\\K[^"]+', PREFS]).strip()
    if not token:
        done(False, "fandt ikke Plex' token")
    try:
        sections = json.loads(plex("/library/sections", token) or "{}")["MediaContainer"].get("Directory") or []
    except (ValueError, KeyError):
        done(False, "Plex svarede ikke på /library/sections")
    best, blen = None, -1
    for sec in sections:
        for loc in sec.get("Location") or []:
            root = (loc.get("path") or "").rstrip("/")
            if root and (folder == root or folder.startswith(root + "/")) and len(root) > blen:
                best, blen = sec, len(root)
    if not best:
        done(False, "intet Plex-bibliotek indeholder mappen")
    code = plex(f"/library/sections/{best['key']}/refresh", token, {"path": folder}, code_only=True).strip()
    done(code == "200", f"Plex scanner {rel} i {best.get('title')} (HTTP {code})")


if __name__ == "__main__":
    main()
