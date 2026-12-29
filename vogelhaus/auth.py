"""Zugangsschutz der Weboberflaeche (konfigurierbar in config.json -> "web"), gedacht auch fuer den Betrieb direkt am Internet hinter einem Reverse-Proxy (Caddy).

  auth             "login" (Anmeldeseite mit Sitzungs-Cookie, Standard sobald ein Kennwort gesetzt ist) | "basic" (Browser-Dialog, praktisch fuer Skripte) | "none"
  password / password_hash          Kennwort des Administrators (darf alles). Besser den Hash eintragen:  venv/bin/python -m vogelhaus.passwd
  viewer_password / viewer_password_hash   optional: zweites Kennwort nur zum ANSEHEN (kein Loeschen/Korrigieren/Benennen)
  secret_key       Schluessel zum Signieren der Sitzung; leer = wird beim ersten Start erzeugt und in data/.secret_key gespeichert
  secure_cookies   true, wenn die Seite per HTTPS ausgeliefert wird (Cookie nur ueber HTTPS)
  session_days     Dauer der Anmeldung (Standard 14)
  trusted_proxies  Anzahl vorgeschalteter Reverse-Proxys (Caddy = 1), damit die echte Besucheradresse fuer die Sperre bei Fehlversuchen gilt
  max_failed_logins / lockout_minutes     Sperre je Adresse nach zu vielen falschen Kennwoertern (Standard 5 / 15 min)
  allow_insecure   true erlaubt, ohne Kennwort auf einer Netzwerkadresse (host != 127.0.0.1) zu lauschen (nicht empfohlen)
"""
import hashlib
import os
import secrets
import threading
import time

from werkzeug.security import check_password_hash, generate_password_hash


class Auth:
    def __init__(self, web_cfg, data_dir, extra_password=None):
        c = web_cfg or {}
        self.admin_hash = c.get("password_hash") or self._hash(c.get("password") or extra_password)
        self.viewer_hash = c.get("viewer_password_hash") or self._hash(c.get("viewer_password"))
        mode = (c.get("auth") or "").lower()
        self.mode = mode if mode in ("login", "basic", "none") else ("login" if self.admin_hash else "none")
        if self.mode != "none" and not self.admin_hash:
            raise SystemExit("web.auth ist '%s', aber weder web.password noch web.password_hash ist gesetzt." % self.mode)
        self.secure_cookies = bool(c.get("secure_cookies"))
        self.session_days = int(c.get("session_days") or 14)
        self.trusted_proxies = int(c.get("trusted_proxies") or 0)
        self.max_fail = int(c.get("max_failed_logins") or 5)
        self.lock_s = int(c.get("lockout_minutes") or 15) * 60
        self.allow_insecure = bool(c.get("allow_insecure"))
        key = c.get("secret_key") or self._persisted_key(data_dir)
        # Aendert sich ein Kennwort, werden alle bestehenden Anmeldungen ungueltig
        self.secret = hashlib.sha256((key + (self.admin_hash or "") + (self.viewer_hash or "")).encode()).hexdigest()
        self._fails, self._lock = {}, threading.Lock()

    @staticmethod
    def _hash(pw):
        return generate_password_hash(pw) if pw else ""

    @staticmethod
    def _persisted_key(data_dir):
        path = os.path.join(data_dir, ".secret_key")
        try:
            key = open(path).read().strip()
            if key:
                return key
        except OSError:
            pass
        key = secrets.token_hex(32)
        os.makedirs(data_dir, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(key)
        return key

    def role_for(self, password):
        """-> "admin" | "viewer" | None"""
        if self.admin_hash and check_password_hash(self.admin_hash, password or ""):
            return "admin"
        if self.viewer_hash and check_password_hash(self.viewer_hash, password or ""):
            return "viewer"
        return None

    # ---- Sperre bei Fehlversuchen (im Speicher, je Adresse) ----
    def locked(self, ip):
        with self._lock:
            now = time.time()
            self._fails[ip] = [t for t in self._fails.get(ip, []) if now - t < self.lock_s]
            return len(self._fails[ip]) >= self.max_fail

    def fail(self, ip):
        with self._lock:
            self._fails.setdefault(ip, []).append(time.time())

    def ok(self, ip):
        with self._lock:
            self._fails.pop(ip, None)


LOGIN_HTML = """<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Anmelden · Vogelhaus</title><style>
body{margin:0;background:#0e1116;color:#e8eaed;font:15px/1.45 -apple-system,system-ui,"Segoe UI",sans-serif;display:grid;place-items:center;min-height:100vh}
form{background:#171b22;border:1px solid #262c36;border-radius:14px;padding:26px 28px;width:min(340px,90vw)}
h1{font-size:20px;margin:0 0 16px} input,button{width:100%;box-sizing:border-box;border-radius:9px;border:1px solid #262c36;background:#1d232c;color:inherit;padding:10px 12px;font-size:15px}
button{margin-top:12px;background:#1f5a31;border-color:#2e7d46;cursor:pointer} .err{color:#ff8a8a;margin:10px 0 0;font-size:13px}
</style></head><body><form method="post"><h1>🐦 Vogelhaus</h1>
<input type="password" name="password" placeholder="Kennwort" autofocus autocomplete="current-password" required>
<input type="hidden" name="next" value="{next}"><button>Anmelden</button>{error}</form></body></html>"""
