"""Plex-hjælperen på Mediabox (Fangarr 2.9.4) – få en ønsket film i Plex på få sekunder.

Plex på Mediabox ser feeders medier gennem rclone, som husker mappelister i 1 minut (--dir-cache-time=1m). Når
Oversætteren viser en ny fil og beder Plex scanne, ser Plex derfor ofte en gammel mappe. Hjælperen beder rclone hente en
frisk mappeliste for netop den mappe (rclone rc vfs/refresh) og beder derefter Plex scanne den.

Sikkerhed: Fangarr logger ind på Mediabox med en nøgle, der KUN må køre /opt/scripts/plexvis/plexvis.py, kun fra
feeders IP-adresse (authorized_keys: from=…,command=…,restrict). Mappen sendes som tekst (SSH_ORIGINAL_COMMAND) og
tjekkes af scriptet. Mediabox' værtsnøgle skal stå i plexvis_known_hosts – ukendte værter afvises.

Filer i Fangarrs datamappe (/opt/fangarr/data): plexvis_ed25519 (privat nøgle, chmod 600), plexvis_known_hosts.
fangarr.env: PLEXVIS_HOST=binlarsen@37.27.105.61. Mangler noget, bruges den gamle løsning (ny scanning efter 62 sek.).
"""
import logging
import os
import threading
import time

logging.getLogger("paramiko").setLevel(logging.WARNING)   # ingen "Connected/Authentication" i Fangarrs log ved hvert kald

D = {}
HOST = (os.environ.get("PLEXVIS_HOST") or "").strip()
_last = {"at": None, "ok": None, "text": "", "secs": None}
_lock = threading.Lock()


def setup(**deps):
    D.update(deps)


def _paths():
    d = D.get("data_dir") or "/config"
    return os.path.join(d, "plexvis_ed25519"), os.path.join(d, "plexvis_known_hosts")


def enabled():
    key, known = _paths()
    return bool(HOST and "@" in HOST and os.path.exists(key) and os.path.exists(known))


def status():
    key, known = _paths()
    return {"host": HOST, "key": os.path.exists(key), "known_hosts": os.path.exists(known), "enabled": enabled(), **_last}


def show(folder, timeout=30):
    """Kør hjælperen for én mappe. Returnerer (ok, tekst). Fejler aldrig."""
    if not enabled():
        return False, "ikke sat op"
    t0 = time.time()
    try:
        import paramiko
        user, host = HOST.split("@", 1)
        key, known = _paths()
        c = paramiko.SSHClient()
        c.load_host_keys(known)
        c.set_missing_host_key_policy(paramiko.RejectPolicy())
        c.connect(host, username=user, key_filename=key, timeout=10, allow_agent=False, look_for_keys=False)
        try:
            inp, out, err = c.exec_command(folder, timeout=timeout)
            text = (out.read().decode("utf-8", "replace") or err.read().decode("utf-8", "replace")).strip()
            ok = out.channel.recv_exit_status() == 0
            for f in (inp, out, err):      # luk før forbindelsen, så paramiko ikke klager ved oprydning
                try:
                    f.close()
                except Exception:
                    pass
        finally:
            c.close()
    except Exception as e:
        ok, text = False, f"{type(e).__name__}: {e}"[:200]
    with _lock:
        _last.update(at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), ok=ok, text=text[:200], secs=round(time.time() - t0, 1))
    if D.get("log"):
        (D["log"].info if ok else D["log"].warning)("Plex-hjælper: %s (%s sek.) – %s", "ok" if ok else "fejl", _last["secs"], text[:120])
    return ok, text


def show_async(folders):
    """I baggrunden, så sporingen ikke venter på SSH."""
    def run():
        for f in folders:
            show(f)
    threading.Thread(target=run, name="plexvis", daemon=True).start()
