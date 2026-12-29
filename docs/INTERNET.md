# Von außen erreichbar machen

Die Webseite zeigt dein Kamerabild und alle Aufnahmen. Bevor du sie ins Internet stellst: **erst absichern, dann freigeben.** Es gibt zwei Wege.

## Weg 1 (empfohlen): VPN – es wird gar kein Port geöffnet
Mit [Tailscale](https://tailscale.com) (kostenlos für Privatpersonen) oder WireGuard kommst du von Handy/Laptop wie im Heimnetz an den Pi. In `config.json`: `"web": { "host": "0.0.0.0", "password_hash": "…" }`. Von außen ist nichts angreifbar, weil der Pi nicht öffentlich erreichbar ist. Familie bekommt eine Einladung ins VPN.

## Weg 2: öffentlich mit HTTPS über Caddy
Geeignet, wenn Leute ohne VPN die Seite aufrufen sollen. Du brauchst eine Domain (DynDNS genügt, z. B. DuckDNS/No-IP), die auf deinen Router zeigt.

### Was das Programm selbst mitbringt
* **Anmeldeseite** mit Kennwort (als Hash gespeichert), Sitzungs-Cookie (`HttpOnly`, `SameSite=Strict`, bei HTTPS `Secure`)
* **Sperre nach Fehlversuchen** (Standard 5 in 15 Minuten, je Besucheradresse) plus eine Sekunde Verzögerung je falscher Eingabe
* **zwei Rollen:** Administrator (alles) und optional **Betrachter** (nur ansehen – Löschen/Korrigieren/Benennen gesperrt, Formulare ausgeblendet)
* **CSRF-Schutz** für alle Änderungen (Herkunftsprüfung), Sicherheits-Header (CSP, `X-Frame-Options`, `nosniff`, `no-store`)
* Beim Ändern eines Kennworts werden alle bestehenden Anmeldungen ungültig
* Das Programm **weigert sich zu starten**, wenn es auf einer Netzwerkadresse lauscht und kein Kennwort gesetzt ist

### Einrichtung
1. **Kennwort-Hash erzeugen** (mindestens 12 Zeichen, nicht wiederverwenden):
   ```bash
   venv/bin/python -m vogelhaus.passwd
   ```
2. **`config.json`:**
   ```json
   "web": {
     "host": "127.0.0.1",
     "port": 8120,
     "password_hash": "scrypt:32768:8:1$...",
     "viewer_password_hash": "",
     "secure_cookies": true,
     "trusted_proxies": 1
   }
   ```
   `host` bleibt `127.0.0.1`: nur Caddy auf dem Pi darf die App erreichen, nie das Internet direkt.
3. **Caddy** installieren ([Anleitung](https://caddyserver.com/docs/install)) und `deploy/Caddyfile.example` (Variante A oder B) als `/etc/caddy/Caddyfile` übernehmen, Domain anpassen, `sudo systemctl reload caddy`. Caddy holt und erneuert das HTTPS-Zertifikat selbst.
4. **Router:** Port **443** (und 80 für die Zertifikatsprüfung) auf den Pi weiterleiten – **sonst nichts**.
5. `sudo systemctl restart vogelhaus-web`, dann `https://deine.domain` aufrufen.

### Zusätzliche Schichten (in der Caddyfile als Kommentar vorbereitet)
* **IP-Beschränkung** auf bestimmte Netze (`remote_ip`)
* **Zusätzliche Anmeldung durch Caddy** (`basic_auth`) vor der Anmeldeseite der App: wer sie nicht kennt, sieht nicht einmal die Anmeldeseite

### Checkliste
- [ ] Kennwort lang und einmalig (Passwortmanager), als **Hash** in `config.json`
- [ ] `host` = `127.0.0.1`, `secure_cookies` = `true`, `trusted_proxies` = `1`
- [ ] Nur Port 80/443 zum Pi weitergeleitet – **nie** 8120, **nie** die Kamera (554/88/80)
- [ ] Der Pi ist aktuell: `sudo apt update && sudo apt full-upgrade`, dieses Programm per `git pull`
- [ ] SSH vom Internet aus gesperrt oder nur mit Schlüssel (kein Kennwort-Login)
- [ ] Im Bild sind keine fremden Grundstücke oder Personen erkennbar (Datenschutz)
- [ ] Ein Blick in `/var/log/caddy/vogelhaus.log` ab und zu: viele 401/429 aus fremden Adressen = jemand probiert Kennwörter (die Sperre greift)

### Grenzen
Die Sperre arbeitet im Speicher des Programms und gilt je Besucheradresse; wer sehr viele Adressen nutzt, kann sie umgehen – deshalb ein langes Kennwort. Für höhere Ansprüche (Zwei-Faktor, Konten, Protokolle) schalte einen Anmeldedienst wie Authelia oder Authentik vor Caddy; die App lässt sich dann mit `"auth": "none"` hinter dem Dienst betreiben (nur, wenn **nichts** außer dem Dienst die App erreichen kann).
