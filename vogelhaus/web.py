"""Weboberflaeche des Vogelhauses (kleines Flask-Programm, laeuft getrennt vom Erkennungsdienst und liest nur Datenbank, Bilder und Status).

Start:  venv/bin/python -m vogelhaus.web [--config config.json] [--port 8120] [--host 0.0.0.0]      (Host/Port/Kennwort stehen sonst in config.json -> "web")
Seiten: Uebersicht (heute, letzte Besucher, Besuche pro Tag, Tageszeit, haeufigste Arten, Stammgaeste) | Galerie (Filter Art/Zeitraum) | Arten (Tabelle) |
Einzeltiere (Namen, Besuche, Hauptzeit) | Live (Kamerabild, Status, Zaehler) | Detail (Bild, Top-5 der Artbestimmung, Clip, Art korrigieren, Einzeltier zuordnen, loeschen).
Zugangsschutz: web.password in config.json oder Umgebungsvariable VOGELHAUS_PASSWORD (HTTP-Basic, beliebiger Benutzername). Hinter einem Reverse-Proxy
unter einem Unterpfad (z. B. /vogel) beachtet die Seite den Header X-Forwarded-Prefix.
"""
import argparse
import json
import os
import shutil
import sqlite3
import time
from datetime import datetime, timedelta, timezone

from flask import Flask, jsonify, Response, session, abort, redirect, render_template_string, request, send_from_directory, url_for

from . import db as vdb

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PER_PAGE = 48

CSS = """
:root{--bg:#0e1116;--card:#171b22;--line:#262c36;--fg:#e8eaed;--mute:#8b93a1;--acc:#7bd88f;--acc2:#5aa9ff;--warn:#ffb454;--bad:#ff6b6b}
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.45 -apple-system,system-ui,"Segoe UI",sans-serif}
a{color:inherit;text-decoration:none} .wrap{max-width:1100px;margin:0 auto;padding:12px 14px 60px}
header.top{position:sticky;top:0;z-index:5;background:#0e1116ee;backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
header.top .in{max-width:1100px;margin:0 auto;padding:10px 14px;display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.logo{font-weight:700;font-size:18px;margin-right:10px} nav a{padding:6px 12px;border-radius:9px;color:var(--mute)} nav a.on{background:var(--card);color:var(--fg)}
h1{font-size:20px;margin:18px 0 10px} h2{font-size:15px;margin:22px 0 8px;color:var(--mute);font-weight:600;text-transform:uppercase;letter-spacing:.04em}
.banner{background:#3a2d12;border:1px solid #6b5320;color:#ffd78a;border-radius:10px;padding:8px 12px;margin:12px 0;font-size:13px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px} .stat .v{font-size:26px;font-weight:700} .stat .l{color:var(--mute);font-size:12px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden;display:block} .card:hover{border-color:#3b4452}
.card img{width:100%;aspect-ratio:1;object-fit:cover;display:block;background:#000} .card .m{padding:7px 9px;font-size:13px}
.card .n{font-weight:600} .card .s{color:var(--mute);font-size:12px;display:flex;justify-content:space-between;gap:6px}
.pill{display:inline-block;border-radius:20px;padding:0 8px;font-size:11px;background:#222a35;color:var(--mute)} .pill.ok{background:#17321f;color:var(--acc)} .pill.mid{background:#352b12;color:var(--warn)} .pill.low{background:#3a1c1c;color:var(--bad)}
.panel{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:12px} @media(max-width:760px){.cols{grid-template-columns:1fr}}
.bar{display:flex;align-items:center;gap:8px;margin:5px 0;font-size:13px} .bar .t{flex:1;height:8px;background:#222a35;border-radius:5px;overflow:hidden} .bar .t i{display:block;height:100%;background:var(--acc2);border-radius:5px}
.bar .lab{width:34%;min-width:110px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap} .bar .num{width:44px;text-align:right;color:var(--mute)}
table{width:100%;border-collapse:collapse;font-size:14px} th,td{padding:8px 6px;border-bottom:1px solid var(--line);text-align:left} th{color:var(--mute);font-weight:600;font-size:12px}
.filters{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 12px} select,button,input{background:#1d232c;color:var(--fg);border:1px solid var(--line);border-radius:9px;padding:7px 10px;font-size:14px}
button{cursor:pointer} button.pri{background:#1f5a31;border-color:#2e7d46} button.bad{background:#4a2222;border-color:#7a3434}
.detail{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px} @media(max-width:760px){.detail{grid-template-columns:1fr}}
.detail img.big{width:100%;border-radius:12px;background:#000} video{width:100%;border-radius:12px;background:#000;margin-top:10px}
.pager{display:flex;gap:8px;justify-content:center;margin:16px 0} .mute{color:var(--mute)} .small{font-size:12px}
svg text{fill:#8b93a1;font-size:10px}
@keyframes valuePulse{0%{transform:scale(1);text-shadow:none}30%{transform:scale(1.12);text-shadow:0 0 12px currentColor}100%{transform:scale(1);text-shadow:none}}
.value-pulse{animation:valuePulse .5s ease-out}.vp{display:inline-block;font-weight:inherit}
"""

BASE_HTML = """<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ title }} · Vogelhaus</title><style>{{ css|safe }}</style></head><body>
<header class="top"><div class="in"><span class="logo">🐦 Vogelhaus</span><nav>
<a href="{{ url_for('index') }}" class="{{ 'on' if page=='index' }}">Übersicht</a>
<a href="{{ url_for('galerie') }}" class="{{ 'on' if page=='galerie' }}">Galerie</a>
<a href="{{ url_for('arten') }}" class="{{ 'on' if page=='arten' }}">Arten</a>
<a href="{{ url_for('tiere') }}" class="{{ 'on' if page=='tiere' }}">Einzeltiere</a>
<a href="{{ url_for('live_page') }}" class="{{ 'on' if page=='live' }}">Live</a>{% if can_logout %}<a href="{{ url_for('logout') }}" style="margin-left:auto">Abmelden</a>{% endif %}</nav></div></header>
{% if readonly %}<style>form[method="post"]{display:none!important}</style>{% endif %}
<div class="wrap">{% if demo %}<div class="banner">Beispieldaten: Die Bilder sind Testfotos aus iNaturalist (offene Lizenzen), ausgewertet mit der echten Erkennung. Die Uhrzeiten sind erfunden. Echte Sichtungen erscheinen, sobald das Vogelhaus läuft.</div>{% endif %}
{{ body|safe }}</div></body></html>"""


class PrefixMiddleware:
    """Hinter Caddy unter /vogel: Caddy entfernt den Pfadanfang und schickt X-Forwarded-Prefix mit - damit erzeugen url_for()/Weiterleitungen /vogel/..."""
    def __init__(self, wsgi):
        self.wsgi = wsgi

    def __call__(self, environ, start_response):
        prefix = environ.get("HTTP_X_FORWARDED_PREFIX", "").rstrip("/")
        if prefix:
            environ["SCRIPT_NAME"] = prefix
        if not environ.get("PATH_INFO"):
            environ["PATH_INFO"] = "/"
        return self.wsgi(environ, start_response)


def create_app(db_path, crops_dir, clips_dir, species_path, demo=None, force_live=False, password=None, web_cfg=None):
    """db_path/crops_dir/clips_dir = ECHTE Daten (schreibt der Watcher). demo = (db, crops, clips) der Beispieldaten aus den Testfotos oder None.
    Solange es noch keine echte Sichtung gibt (und force_live nicht gesetzt ist), zeigt die Seite die Beispieldaten. Sobald die ERSTE echte Sichtung in der
    echten Datenbank steht, schaltet sie von selbst auf die echten Daten um und LOESCHT die Beispieldaten (Datenbank, Ausschnitte, Clips); die Testfotos
    in data/test bleiben, seed_demo.py kann die Beispiele jederzeit neu erzeugen."""
    app = Flask(__name__)
    app.wsgi_app = PrefixMiddleware(app.wsgi_app)
    ab = os.path.abspath                                                                  # send_from_directory deutet relative Pfade vom Programmordner aus
    live = (ab(db_path), ab(crops_dir), ab(clips_dir))
    demo = tuple(ab(p) for p in demo) if demo else None
    S = {"t": 0.0, "live_conn": vdb.connect(live[0]), "demo_conn": None}

    def _select():
        """Waehlt (hoechstens alle 5 s neu) zwischen echten Daten und Beispieldaten und raeumt die Beispieldaten nach der ersten echten Sichtung weg."""
        if "conn" in S and time.time() - S["t"] < 5:
            return
        S["t"] = time.time()
        has_live = S["live_conn"].execute("SELECT 1 FROM sightings WHERE demo = 0 LIMIT 1").fetchone() is not None
        if demo and os.path.exists(demo[0]) and not (has_live or force_live):
            if S["demo_conn"] is None:
                S["demo_conn"] = vdb.connect(demo[0])
            S.update(conn=S["demo_conn"], crops_dir=demo[1], clips_dir=demo[2], mode="demo")
            return
        S.update(conn=S["live_conn"], crops_dir=live[1], clips_dir=live[2], mode="live")
        if demo and has_live and os.path.exists(demo[0]):                                  # erste echte Sichtung: Beispieldaten entfernen
            if S["demo_conn"] is not None:
                S["demo_conn"].close(); S["demo_conn"] = None
            for p in (demo[0], demo[0] + "-wal", demo[0] + "-shm"):
                try: os.remove(p)
                except OSError: pass
            shutil.rmtree(demo[1], ignore_errors=True); shutil.rmtree(demo[2], ignore_errors=True)

    _select()
    species_de = json.load(open(species_path, encoding="utf-8"))          # englischer Klassenname -> deutscher Name
    from werkzeug.middleware.proxy_fix import ProxyFix
    from .auth import Auth, LOGIN_HTML
    wc = dict(web_cfg or {})
    auth = Auth(wc, os.path.dirname(live[0]), extra_password=password or os.environ.get("VOGELHAUS_PASSWORD"))
    if auth.trusted_proxies:
        n = auth.trusted_proxies
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=n, x_proto=n, x_host=n)        # echte Besucheradresse/HTTPS-Kennzeichen vom Reverse-Proxy (Caddy)
    app.secret_key = auth.secret
    app.config.update(SESSION_COOKIE_NAME="vogelhaus_session", SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
                      SESSION_COOKIE_SECURE=auth.secure_cookies, PERMANENT_SESSION_LIFETIME=auth.session_days * 86400)

    def role():
        """"admin" | "viewer" | None (nicht angemeldet)"""
        if auth.mode == "none":
            return "admin"
        if auth.mode == "login":
            return session.get("role")
        a = request.authorization
        return auth.role_for(a.password) if a and a.password else None

    def same_origin():
        """CSRF-Schutz fuer Aenderungen (POST): Origin bzw. Referer muss zur aufgerufenen Adresse passen."""
        from urllib.parse import urlsplit
        src = request.headers.get("Origin") or request.headers.get("Referer")
        if not src:
            return False
        return urlsplit(src).netloc == request.host

    @app.before_request
    def _auth():
        _select()
        if request.endpoint in ("login", "logout"):
            return None
        r = role()
        if r is None:
            ip = request.remote_addr or "?"
            if auth.mode == "basic":
                if request.authorization:                                          # falsches Kennwort mitgeschickt -> zaehlt als Fehlversuch
                    if auth.locked(ip):
                        return Response("Zu viele Fehlversuche - bitte spaeter erneut versuchen.", 429)
                    auth.fail(ip)
                return Response("Anmeldung nötig", 401, {"WWW-Authenticate": 'Basic realm="Vogelhaus"'})
            if request.path.startswith("/api/") or request.path.endswith((".jpg", ".mp4")):
                return Response("Anmeldung nötig", 401)
            return redirect(url_for("login", next=request.full_path.rstrip("?")))
        if request.method == "POST":
            if r != "admin":
                return Response("Nur lesender Zugang - Änderungen sind dem Administrator vorbehalten.", 403)
            if auth.mode != "none" and not same_origin():
                return Response("Anfrage abgelehnt (Herkunft passt nicht).", 403)
        return None

    @app.after_request
    def _headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; media-src 'self'; style-src 'self' 'unsafe-inline'; "
                                "script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if resp.mimetype == "text/html" or request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if auth.mode != "login":
            return redirect(url_for("index"))
        nxt = request.values.get("next") or ""
        if not nxt.startswith("/") or nxt.startswith("//"):
            nxt = url_for("index")
        err = ""
        if request.method == "POST":
            ip = request.remote_addr or "?"
            if auth.locked(ip):
                err = '<p class="err">Zu viele Fehlversuche - bitte in einigen Minuten erneut versuchen.</p>'
            else:
                rl = auth.role_for(request.form.get("password", ""))
                if rl:
                    auth.ok(ip)
                    session.clear(); session["role"] = rl; session.permanent = True
                    return redirect(nxt)
                auth.fail(ip)
                time.sleep(1)                                                      # bremst Raten zusaetzlich
                err = '<p class="err">Kennwort falsch.</p>'
        from markupsafe import escape
        return Response(LOGIN_HTML.replace("{next}", str(escape(nxt))).replace("{error}", err), 429 if "Zu viele" in err else 200, mimetype="text/html")

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login") if auth.mode == "login" else url_for("index"))

    app.config["VOGELHAUS_AUTH"] = auth

    def q(sql, *args):
        return S["conn"].execute(sql, args).fetchall()

    def ago(ts):
        try:
            s = (datetime.now() - datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")).total_seconds()
        except (TypeError, ValueError):
            return ""
        if s < 90: return "gerade eben"
        if s < 3600: return f"vor {int(s // 60)} Min"
        if s < 86400: return f"vor {int(s // 3600)} Std"
        d = int(s // 86400)
        return "gestern" if d == 1 else f"vor {d} Tagen"

    def pill(p):
        if p is None: return ""
        cls = "ok" if p >= 0.8 else ("mid" if p >= 0.5 else "low")
        return f'<span class="pill {cls}">{p * 100:.0f} %</span>'

    def is_demo():
        r = q("SELECT 1 FROM sightings WHERE demo=1 LIMIT 1")
        return bool(r)

    def page(name, title, body, **kw):
        return render_template_string(BASE_HTML, css=CSS, title=title, page=name, body=body, demo=is_demo(), url_for=url_for,
                                      readonly=(role() == "viewer"), can_logout=(auth.mode == "login"), **kw)

    def card(r):
        de = r["de"] or r["species"] or "unbekannt"
        img = f'<img loading="lazy" src="{url_for("crop", name=r["crop"])}" alt="">' if r["crop"] else '<div style="aspect-ratio:1;background:#000"></div>'
        flag = ' <span class="pill low">korrigiert</span>' if r["manual"] else ""
        return (f'<a class="card" href="{url_for("sichtung", sid=r["id"])}">{img}<div class="m"><div class="n">{de}{flag}</div>'
                f'<div class="s"><span>{r["ts"][5:10].replace("-", ".")[3:]}.{r["ts"][5:7]}. {r["ts"][11:16]}</span>{pill(None if r["manual"] else r["species_score"])}</div></div></a>')

    def bars_svg(vals, labels, w=520, h=130, color="#5aa9ff"):
        if not vals: return ""
        mx = max(vals) or 1
        n = len(vals); bw = (w - 10) / n
        out = [f'<svg viewBox="0 0 {w} {h}" style="width:100%;height:auto">']
        for i, (v, lab) in enumerate(zip(vals, labels)):
            bh = (h - 30) * v / mx
            out.append(f'<rect x="{5 + i * bw + 2:.1f}" y="{h - 18 - bh:.1f}" width="{bw - 4:.1f}" height="{max(bh, 0):.1f}" rx="3" fill="{color}"><title>{lab}: {v}</title></rect>')
            if v: out.append(f'<text x="{5 + i * bw + bw / 2:.1f}" y="{h - 21 - bh:.1f}" text-anchor="middle">{v}</text>')
            if n <= 16 or i % 3 == 0: out.append(f'<text x="{5 + i * bw + bw / 2:.1f}" y="{h - 5}" text-anchor="middle">{lab}</text>')
        out.append("</svg>")
        return "".join(out)

    SEL = f"id, ts, crop, species, {vdb.SP} AS sp, {vdb.SP_DE} AS de, species_score, species_manual IS NOT NULL AS manual"

    @app.route("/")
    def index():
        today = datetime.now().strftime("%Y-%m-%d")
        n_today = q("SELECT COUNT(*) c, COUNT(DISTINCT " + vdb.SP + ") a FROM sightings WHERE ts >= ?", today)[0]
        n_week = q("SELECT COUNT(*) c FROM sightings WHERE ts >= ?", (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d"))[0]["c"]
        n_ev = q("SELECT COUNT(*) c FROM events WHERE ts_start >= ?", (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d"))[0]["c"]
        last = q("SELECT ts FROM sightings ORDER BY ts DESC LIMIT 1")
        latest = q(f"SELECT {SEL} FROM sightings ORDER BY ts DESC, id DESC LIMIT 12")
        days = [(datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(13, -1, -1)]
        per_day = {r["d"]: r["c"] for r in q("SELECT substr(ts,1,10) d, COUNT(*) c FROM sightings WHERE ts >= ? GROUP BY d", days[0])}
        per_h = {int(r["h"]): r["c"] for r in q("SELECT substr(ts,12,2) h, COUNT(*) c FROM sightings WHERE ts >= ? GROUP BY h", (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d"))}
        top = q(f"SELECT {vdb.SP} sp, {vdb.SP_DE} de, COUNT(*) c, MAX(ts) lt FROM sightings WHERE ts >= ? GROUP BY sp ORDER BY c DESC LIMIT 8", (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d"))
        mx = max([r["c"] for r in top] or [1])
        wk = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
        reg = q("""SELECT i.id, i.name, i.species, COUNT(DISTINCT COALESCE(s.event_id, -s.id)) v, MAX(s.ts) lt,
                   (SELECT crop FROM sightings x WHERE x.individual_id = i.id AND x.crop IS NOT NULL ORDER BY x.ts DESC LIMIT 1) crop
                   FROM individuals i JOIN sightings s ON s.individual_id = i.id WHERE s.ts >= ? GROUP BY i.id ORDER BY v DESC, lt DESC LIMIT 6""", wk)
        regulars = ""
        if reg:
            def rtile(r):
                img = f'<img loading="lazy" src="{url_for("crop", name=r["crop"])}" alt="">' if r["crop"] else '<div style="aspect-ratio:1;background:#000"></div>'
                return (f'<a class="card" href="{url_for("tier", iid=r["id"])}">{img}<div class="m"><div class="n">{tname(r)}</div>'
                        f'<div class="s"><span>{r["v"]} Besuche</span><span>{ago(r["lt"])}</span></div></div></a>')
            regulars = f'<h2>Stammgäste (7 Tage)</h2><div class="grid">{"".join(rtile(r) for r in reg)}</div>'
        body = f"""<h1>Übersicht</h1><div class="stats">
<div class="stat"><div class="v">{n_today['c']}</div><div class="l">Sichtungen heute</div></div>
<div class="stat"><div class="v">{n_today['a']}</div><div class="l">Arten heute</div></div>
<div class="stat"><div class="v">{n_week}</div><div class="l">Sichtungen (7 Tage)</div></div>
<div class="stat"><div class="v">{n_ev}</div><div class="l">Besuche (7 Tage)</div></div>
<div class="stat"><div class="v" style="font-size:19px">{ago(last[0]['ts']) if last else '–'}</div><div class="l">letzter Besucher</div></div></div>
<h2>Letzte Besucher</h2><div class="grid">{''.join(card(r) for r in latest) or '<div class="mute">Noch keine Sichtungen.</div>'}</div>
<div class="cols"><div><h2>Sichtungen pro Tag (14 Tage)</h2><div class="panel">{bars_svg([per_day.get(d, 0) for d in days], [d[8:10] + '.' + d[5:7] for d in days])}</div></div>
<div><h2>Tageszeit (letzte 30 Tage)</h2><div class="panel">{bars_svg([per_h.get(h, 0) for h in range(5, 22)], [f'{h}' for h in range(5, 22)], color='#7bd88f')}</div></div></div>
{regulars}<h2>Häufigste Arten (7 Tage)</h2><div class="panel">{''.join(f'<a class="bar" href="{url_for("galerie", art=r["sp"], tage=7)}"><span class="lab">{r["de"] or r["sp"]}</span><span class="t"><i style="width:{r["c"] / mx * 100:.0f}%"></i></span><span class="num">{r["c"]}</span></a>' for r in top) or '<span class="mute">Noch keine Daten.</span>'}</div>"""
        return page("index", "Übersicht", body)

    @app.route("/galerie")
    def galerie():
        art, tage, seite = request.args.get("art", ""), request.args.get("tage", "7"), max(1, request.args.get("seite", 1, type=int))
        where, args = ["1=1"], []
        if art: where.append(vdb.SP + " = ?"); args.append(art)
        if tage.isdigit() and int(tage) > 0: where.append("ts >= ?"); args.append((datetime.now() - timedelta(days=int(tage))).strftime("%Y-%m-%d %H:%M:%S"))
        w = " AND ".join(where)
        total = q(f"SELECT COUNT(*) c FROM sightings WHERE {w}", *args)[0]["c"]
        rows = q(f"SELECT {SEL} FROM sightings WHERE {w} ORDER BY ts DESC, id DESC LIMIT ? OFFSET ?", *args, PER_PAGE, (seite - 1) * PER_PAGE)
        sp = q(f"SELECT {vdb.SP} sp, {vdb.SP_DE} de, COUNT(*) c FROM sightings GROUP BY sp ORDER BY de")
        opts = '<option value="">Alle Arten</option>' + "".join(f'<option value="{r["sp"]}" {"selected" if r["sp"] == art else ""}>{r["de"] or r["sp"]} ({r["c"]})</option>' for r in sp)
        topts = "".join(f'<option value="{v}" {"selected" if v == tage else ""}>{l}</option>' for v, l in (("1", "24 Stunden"), ("7", "7 Tage"), ("30", "30 Tage"), ("0", "alles")))
        pages = max(1, -(-total // PER_PAGE))
        def pl(p, txt): return f'<a class="card" style="padding:7px 12px" href="{url_for("galerie", art=art, tage=tage, seite=p)}">{txt}</a>'
        pager = f'<div class="pager">{pl(seite - 1, "← neuer") if seite > 1 else ""}<span class="mute">Seite {seite} von {pages}</span>{pl(seite + 1, "älter →") if seite < pages else ""}</div>' if pages > 1 else ""
        body = f"""<h1>Galerie <span class="mute small">{total} Sichtungen</span></h1>
<form class="filters" method="get"><select name="art" onchange="this.form.submit()">{opts}</select><select name="tage" onchange="this.form.submit()">{topts}</select></form>
<div class="grid">{''.join(card(r) for r in rows) or '<div class="mute">Keine Sichtungen für diesen Filter.</div>'}</div>{pager}"""
        return page("galerie", "Galerie", body)

    @app.route("/arten")
    def arten():
        rows = q(f"""SELECT {vdb.SP} sp, {vdb.SP_DE} de, COUNT(*) c, COUNT(DISTINCT substr(ts,1,10)) days, MIN(ts) first, MAX(ts) last,
                     AVG(CASE WHEN species_manual IS NULL THEN species_score END) avg, (SELECT s2.crop FROM sightings s2 WHERE COALESCE(s2.species_manual, s2.species) = COALESCE(s.species_manual, s.species) ORDER BY s2.ts DESC LIMIT 1) crop
                     FROM sightings s GROUP BY sp ORDER BY c DESC""")
        trs = "".join(f'<tr><td><a href="{url_for("galerie", art=r["sp"], tage=0)}" style="display:flex;gap:10px;align-items:center"><img src="{url_for("crop", name=r["crop"])}" style="width:42px;height:42px;border-radius:8px;object-fit:cover"><b>{r["de"] or r["sp"]}</b></a></td>'
                      f'<td>{r["c"]}</td><td>{r["days"]}</td><td class="mute">{r["first"][:10]}</td><td class="mute">{ago(r["last"])}</td><td>{pill(r["avg"])}</td></tr>' for r in rows if r["crop"])
        body = f"""<h1>Arten <span class="mute small">{len(rows)} verschiedene</span></h1><div class="panel"><table><tr><th>Art</th><th>Sichtungen</th><th>Tage</th><th>erstmals</th><th>zuletzt</th><th>Ø Sicherheit</th></tr>{trs}</table></div>"""
        return page("arten", "Arten", body)

    @app.route("/sichtung/<int:sid>")
    def sichtung(sid):
        r = q("SELECT *, " + vdb.SP + " sp, " + vdb.SP_DE + " de FROM sightings WHERE id=?", sid)
        if not r: abort(404)
        r = r[0]
        top = json.loads(r["top5"]) if r["top5"] else []
        bars = "".join(f'<div class="bar"><span class="lab">{t["de"]}</span><span class="t"><i style="width:{t["p"] * 100:.0f}%;background:{"var(--acc)" if i == 0 else "var(--acc2)"}"></i></span><span class="num">{t["p"] * 100:.0f} %</span></div>' for i, t in enumerate(top))
        outside = json.loads(r["outside_list"]) if r["outside_list"] else None
        sp_opts = '<option value="">– Erkennung beibehalten –</option>' + "".join(f'<option value="{k}">{v}</option>' for k, v in sorted(species_de.items(), key=lambda kv: kv[1]))
        prev_id = q("SELECT id FROM sightings WHERE (ts, id) < (?, ?) ORDER BY ts DESC, id DESC LIMIT 1", r["ts"], r["id"])
        next_id = q("SELECT id FROM sightings WHERE (ts, id) > (?, ?) ORDER BY ts ASC, id ASC LIMIT 1", r["ts"], r["id"])
        nav = (f'<a class="card" style="padding:6px 12px" href="{url_for("sichtung", sid=prev_id[0]["id"])}">← älter</a>' if prev_id else "") + " " + (f'<a class="card" style="padding:6px 12px" href="{url_for("sichtung", sid=next_id[0]["id"])}">neuer →</a>' if next_id else "")
        clip = f'<video controls preload="metadata" src="{url_for("clip", name=r["clip"])}"></video>' if r["clip"] and os.path.exists(os.path.join(S["clips_dir"], os.path.basename(r["clip"]))) else '<div class="mute small" style="margin-top:10px">Kein Clip gespeichert.</div>'
        manual = f'<div class="pill low" style="margin:6px 0">von Hand korrigiert (erkannt war: {r["species_de"] or r["species"]})</div>' if r["species_manual"] else ""
        indiv = indiv_panel(r)
        body = f"""<p style="display:flex;gap:8px">{nav}</p><div class="detail"><div><img class="big" src="{url_for('crop', name=r['crop'])}" alt="">{clip}</div>
<div><h1 style="margin-top:0">{r['de'] or r['sp'] or 'unbekannt'}</h1>{manual}<div class="mute">{r['ts']} · {r['camera'] or ''}{' · Sicherheit ' + pill(r['species_score']) if not r['species_manual'] else ''}</div>
<h2>Artbestimmung</h2><div class="panel">{bars or '<span class="mute">–</span>'}{f'<div class="small mute" style="margin-top:6px">Hinweis: Das Modell sieht eher {outside["name"].replace("_", " ")} ({outside["p"] * 100:.0f} %) – eine Art außerhalb der Liste mitteleuropäischer Arten.</div>' if outside else ''}</div>
<h2>Art korrigieren</h2><form method="post" action="{url_for('art_setzen', sid=r['id'])}" class="filters"><select name="species">{sp_opts}</select><button class="pri">Speichern</button></form>
<h2>Einzeltier</h2><div class="panel">{indiv}</div>
<h2>Details</h2><div class="panel small mute">Rahmen {r['bbox'] or '–'} · Detektor {('%.2f' % r['det_score']) if r['det_score'] else '–'} · {r['frames']} Bilder<br>{r['notes'] or ''}</div>
<form method="post" action="{url_for('loeschen', sid=r['id'])}" onsubmit="return confirm('Diese Sichtung wirklich löschen?')" style="margin-top:14px"><button class="bad">Sichtung löschen</button></form></div></div>"""
        return page("galerie", r["de"] or "Sichtung", body)

    @app.route("/sichtung/<int:sid>/art", methods=["POST"])
    def art_setzen(sid):
        key = request.form.get("species", "")
        if key and key not in species_de: abort(400)
        S["conn"].execute("UPDATE sightings SET species_manual=?, species_manual_de=? WHERE id=?", (key or None, species_de.get(key) if key else None, sid))
        S["conn"].commit()
        return redirect(url_for("sichtung", sid=sid))

    @app.route("/sichtung/<int:sid>/loeschen", methods=["POST"])
    def loeschen(sid):
        r = q("SELECT crop, clip FROM sightings WHERE id=?", sid)
        if r:
            for d, f in ((S["crops_dir"], r[0]["crop"]), (S["clips_dir"], r[0]["clip"])):
                if f:
                    try: os.remove(os.path.join(d, os.path.basename(f)))
                    except OSError: pass
            S["conn"].execute("DELETE FROM sightings WHERE id=?", (sid,)); S["conn"].commit()
        return redirect(url_for("galerie"))

    def _status():
        p = os.path.join(os.path.dirname(live[1]), "status.json")
        try:
            st = json.load(open(p, encoding="utf-8"))
            st["age"] = int(time.time() - os.path.getmtime(p))
            return st
        except (OSError, ValueError):
            return None

    # ---------------------------------------------------------------- Einzeltiere
    def tname(r):
        return r["name"] or f"Unbenannt #{r['id']}"

    def indiv_stats(iid):
        rows = q("SELECT ts, event_id, id FROM sightings WHERE individual_id=? ORDER BY ts", iid)
        visits = len({r["event_id"] if r["event_id"] is not None else -r["id"] for r in rows})
        hours = [0] * 24
        for r in rows:
            try: hours[int(r["ts"][11:13])] += 1
            except ValueError: pass
        peak = None
        if rows:
            best = max(range(0, 22), key=lambda h: sum(hours[h:h + 3]))
            lo, hi = best, best + 3
            while lo < hi and hours[lo] == 0: lo += 1
            while hi > lo and hours[hi - 1] == 0: hi -= 1
            peak = f"{lo}–{hi} Uhr" if hi - lo > 1 else f"um {lo} Uhr"
        days = len({r["ts"][:10] for r in rows})
        return {"n": len(rows), "visits": visits, "days": days, "hours": hours, "peak": peak,
                "first": rows[0]["ts"] if rows else None, "last": rows[-1]["ts"] if rows else None}

    def mean_emb(iid):
        import numpy as np
        vs = [np.frombuffer(r["embedding"], dtype="float32") for r in q("SELECT embedding FROM sightings WHERE individual_id=? AND embedding IS NOT NULL", iid)]
        if not vs: return None
        m = np.mean([v / (np.linalg.norm(v) or 1) for v in vs], axis=0)
        return m / (np.linalg.norm(m) or 1)

    def indiv_panel(r):
        import numpy as np
        cur = q("SELECT id, name FROM individuals WHERE id=?", r["individual_id"]) if r["individual_id"] else []
        head = (f'<div>Zugeordnet zu <a href="{url_for("tier", iid=cur[0]["id"])}"><b>{tname(cur[0])}</b></a></div>' if cur
                else '<div class="mute small">Noch keinem Einzeltier zugeordnet.</div>')
        sp = r["sp"]
        same = q("SELECT id, name FROM individuals WHERE species=? ORDER BY name, id", sp) if sp else []
        sugg = ""
        if r["embedding"] and same:
            v = np.frombuffer(r["embedding"], dtype="float32"); v = v / (np.linalg.norm(v) or 1)
            sc = []
            for i in same:
                m = mean_emb(i["id"])
                if m is not None and m.shape == v.shape: sc.append((float(v @ m), i))
            sc.sort(key=lambda t: -t[0])
            if sc:
                sugg = ('<div class="small mute" style="margin-top:8px">Ähnlichkeit zu bekannten Tieren (Rohwert, noch nicht kalibriert): '
                        + ", ".join(f'{tname(i)} {c * 100:.0f} %' for c, i in sc[:3]) + "</div>")
        opts = "".join(f'<option value="{i["id"]}" {"selected" if r["individual_id"] == i["id"] else ""}>{tname(i)}</option>' for i in same)
        form = (f'<form method="post" action="{url_for("tier_setzen", sid=r["id"])}" class="filters" style="margin-top:10px">'
                f'<select name="individual" id="indsel"><option value="">– keins –</option>{opts}<option value="neu">+ neues Einzeltier anlegen</option></select>'
                f'<input name="name" placeholder="Name (nur bei neu)" maxlength="40"><button class="pri">Zuordnen</button></form>') if sp else ""
        return head + form + sugg

    def tile_tier(i):
        st = indiv_stats(i["id"])
        c = q("SELECT crop FROM sightings WHERE individual_id=? AND crop IS NOT NULL ORDER BY ts DESC LIMIT 1", i["id"])
        img = f'<img loading="lazy" src="{url_for("crop", name=c[0]["crop"])}" alt="">' if c else '<div style="aspect-ratio:1;background:#000"></div>'
        de = species_de.get(i["species"], i["species"].replace("_", " "))
        return (f'<a class="card" href="{url_for("tier", iid=i["id"])}">{img}<div class="m"><div class="n">{tname(i)}</div>'
                f'<div class="s"><span>{de}</span></div><div class="s"><span>{st["visits"]} Besuche</span><span>{st["peak"] or "–"}</span></div></div></a>')

    @app.route("/tiere")
    def tiere():
        rows = q("SELECT * FROM individuals ORDER BY id")
        rows = sorted(rows, key=lambda i: -indiv_stats(i["id"])["visits"])
        body = f"""<h1>Einzeltiere <span class="mute small">{len(rows)} benannt/angelegt</span></h1>
<div class="grid">{''.join(tile_tier(i) for i in rows) or '<div class="mute">Noch keine Einzeltiere. Öffne eine Sichtung und lege unter „Einzeltier“ ein Tier an, z. B. eine Kohlmeise mit auffälligem Merkmal.</div>'}</div>"""
        return page("tiere", "Einzeltiere", body)

    @app.route("/tier/<int:iid>")
    def tier(iid):
        r = q("SELECT * FROM individuals WHERE id=?", iid)
        if not r: abort(404)
        r = r[0]; st = indiv_stats(iid)
        de = species_de.get(r["species"], r["species"].replace("_", " "))
        rows = q(f"SELECT {SEL} FROM sightings WHERE individual_id=? ORDER BY ts DESC, id DESC LIMIT 60", iid)
        if st["peak"]:
            peak = f'meist <b>{st["peak"]}</b>'
        else:
            peak = "–"
        body = f"""<h1>{tname(r)} <span class="mute small">{de}</span></h1><div class="stats">
<div class="stat"><div class="v">{st['visits']}</div><div class="l">Besuche</div></div>
<div class="stat"><div class="v">{st['n']}</div><div class="l">Sichtungen</div></div>
<div class="stat"><div class="v">{st['days']}</div><div class="l">Tage da</div></div>
<div class="stat"><div class="v" style="font-size:19px">{st['peak'] or '–'}</div><div class="l">Hauptzeit</div></div>
<div class="stat"><div class="v" style="font-size:19px">{ago(st['last']) if st['last'] else '–'}</div><div class="l">zuletzt gesehen</div></div></div>
<div class="cols"><div><h2>Tageszeit</h2><div class="panel">{bars_svg(st['hours'], [str(h) for h in range(24)], color='#7bd88f')}<div class="small mute" style="margin-top:4px">Sichtungen je Uhrzeit (Stunde). Er kommt {peak}. Erstmals {(st['first'] or '–')[:16]}.</div></div></div>
<div><h2>Name &amp; Notiz</h2><form method="post" action="{url_for('tier_name', iid=iid)}" class="panel">
<input name="name" value="{(r['name'] or '').replace('"', '&quot;')}" placeholder="Name" maxlength="40" style="width:100%;margin-bottom:8px">
<input name="notes" value="{(r['notes'] or '').replace('"', '&quot;')}" placeholder="Erkennungsmerkmal / Notiz" maxlength="200" style="width:100%;margin-bottom:8px">
<button class="pri">Speichern</button></form>
<form method="post" action="{url_for('tier_loeschen', iid=iid)}" onsubmit="return confirm('Einzeltier auflösen? Die Sichtungen bleiben erhalten.')" style="margin-top:10px"><button class="bad">Einzeltier auflösen</button></form></div></div>
<h2>Sichtungen</h2><div class="grid">{''.join(card(x) for x in rows)}</div>"""
        return page("tiere", tname(r), body)

    @app.route("/tier/<int:iid>/name", methods=["POST"])
    def tier_name(iid):
        S["conn"].execute("UPDATE individuals SET name=?, notes=? WHERE id=?", (request.form.get("name", "").strip()[:40] or None, request.form.get("notes", "").strip()[:200] or None, iid))
        S["conn"].commit()
        return redirect(url_for("tier", iid=iid))

    @app.route("/tier/<int:iid>/loeschen", methods=["POST"])
    def tier_loeschen(iid):
        S["conn"].execute("UPDATE sightings SET individual_id=NULL WHERE individual_id=?", (iid,))
        S["conn"].execute("DELETE FROM individuals WHERE id=?", (iid,)); S["conn"].commit()
        return redirect(url_for("tiere"))

    @app.route("/sichtung/<int:sid>/tier", methods=["POST"])
    def tier_setzen(sid):
        r = q("SELECT " + vdb.SP + " sp FROM sightings WHERE id=?", sid)
        if not r or not r[0]["sp"]: abort(400)
        v = request.form.get("individual", "")
        if v == "neu":
            cur = S["conn"].execute("INSERT INTO individuals (species, name, created_at) VALUES (?,?,?)",
                                    (r[0]["sp"], request.form.get("name", "").strip()[:40] or None, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            v = cur.lastrowid
        elif v.isdigit():
            if not q("SELECT 1 FROM individuals WHERE id=?", int(v)): abort(400)
            v = int(v)
        else:
            v = None
        S["conn"].execute("UPDATE sightings SET individual_id=? WHERE id=?", (v, sid)); S["conn"].commit()
        return redirect(url_for("sichtung", sid=sid))


    @app.route("/live")
    def live_page():
        st = _status()
        if st is None:
            info = '<div class="panel">Der Dienst läuft nicht (keine <code>status.json</code>).</div>'
        else:
            lc = S["live_conn"]
            nb = lc.execute("SELECT value FROM meta WHERE key='no_bird_total'").fetchone()
            tot = (lc.execute("SELECT COUNT(*) FROM events WHERE demo=0").fetchone()[0], lc.execute("SELECT COUNT(*) FROM sightings WHERE demo=0").fetchone()[0], int(nb[0]) if nb else 0)
            ok = st.get("camera_connected") and st.get("age", 999) < 30
            pill_c = "ok" if ok else "low"
            def v(k, x): return f'<b data-v="{k}" class="vp">{x}</b>'
            info = (f'<div class="panel"><span class="pill {pill_c}">{v("cam", "Kamera verbunden" if st.get("camera_connected") else "keine Kamera")}</span> '
                    f'<span class="pill">{v("state", st.get("state"))}</span> <span class="mute small">Stand vor {st.get("age")} s · {v("fps", st.get("analysis_fps", "–"))} Bilder/s</span>'
                    f'<div class="mute small" style="margin-top:6px">Heute: {v("e", st.get("events", 0))} Ereignisse, {v("s", st.get("sightings", 0))} Sichtungen, {v("n", st.get("no_bird", 0))}× Bewegung ohne Vogel · bester Vogelkandidat {v("bm", f'{st.get("bird_max_score", 0) * 100:.0f} %')} (Schwelle 30 %)</div>'
                    f'<div class="mute small">Gesamt: {v("te", tot[0])} Ereignisse, {v("ts", tot[1])} Sichtungen, {v("tn", tot[2])}× Bewegung ohne Vogel</div>'
                    f'{("<div class=small style=margin-top:6px;color:var(--warn)>" + st["error"] + "</div>") if st.get("error") else ""}</div>')
        body = f"""<h1>Live</h1><div style="max-width:960px"><div id="info">{info}</div><div style="margin-top:12px;position:relative"><img id="liveimg" src="{url_for('live_jpg')}" alt="Kein Livebild" style="width:100%;border-radius:12px;background:#000;min-height:120px;display:block"><div id="frametime" title="Zeitpunkt des Livebilds" style="position:absolute;top:10px;left:10px;background:rgba(0,0,0,.55);color:#fff;border-radius:10px;padding:4px 10px;font-weight:700;font-size:15px;font-variant-numeric:tabular-nums;text-shadow:0 1px 2px #000;display:none"></div>
<div class="mute small" style="display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin:8px 0 0">
<span>Das Bild wird alle 2 Sekunden aktualisiert; grüne Rahmen = erkannte Vögel (#Nummer der Spur).</span>
</div>
</div></div>
<script>
function pulse(el){{el.classList.remove('value-pulse');void el.offsetWidth;el.classList.add('value-pulse')}}
function inf(){{fetch(location.href,{{cache:'no-store'}}).then(r=>r.text()).then(h=>{{const n=new DOMParser().parseFromString(h,'text/html').getElementById('info'),o=document.getElementById('info');if(!n)return;
const old={{}};o.querySelectorAll('[data-v]').forEach(e=>old[e.dataset.v]=e.textContent);const keep=o.querySelector('.panel')&&n.querySelector('.panel');
o.innerHTML=n.innerHTML;o.querySelectorAll('[data-v]').forEach(e=>{{if(keep&&e.dataset.v in old&&old[e.dataset.v]!==e.textContent)pulse(e)}})}}).catch(()=>{{}})}}
const day0=new Date().toDateString();setInterval(()=>{{if(new Date().toDateString()!==day0)location.reload()}},5000);
function ft(){{fetch('{url_for('api_frame')}',{{cache:'no-store'}}).then(r=>r.json()).then(d=>{{const e=document.getElementById('frametime');if(!d.ts){{e.style.display='none';return}}
e.style.display='block';e.textContent=d.ts;e.style.color=d.age>30?'#ff8a8a':'#fff';e.title=d.age>30?'Bild ist '+d.age+' s alt (Kamera/Stream hängt?)':'Zeitpunkt des Livebilds'}}).catch(()=>{{}})}}
ft();setInterval(ft,2000);
setInterval(inf,5000);setInterval(()=>{{document.getElementById('liveimg').src='{url_for('live_jpg')}?t='+Date.now()}},2000)</script>"""
        return page("live", "Live", body)

    @app.route("/api/frame")
    def api_frame():
        """Zeitpunkt des aktuellen Livebilds (Aenderungszeit von live.jpg, lokale Zeit) - ersetzt die in der Kamera eingebrannte Zeit-/Datumsanzeige."""
        try:
            m = os.path.getmtime(os.path.join(os.path.dirname(live[1]), "live.jpg"))
        except OSError:
            return jsonify({"ts": None, "age": None})
        return jsonify({"ts": datetime.fromtimestamp(m).strftime("%d.%m.%Y %H:%M:%S"), "age": int(time.time() - m)})

    @app.route("/live.jpg")
    def live_jpg():
        resp = send_from_directory(os.path.dirname(live[1]), "live.jpg", max_age=0)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.route("/crop/<name>")
    def crop(name):
        return send_from_directory(S["crops_dir"], os.path.basename(name), max_age=3600)

    @app.route("/clip/<name>")
    def clip(name):
        return send_from_directory(S["clips_dir"], os.path.basename(name), conditional=True, max_age=3600)

    @app.route("/api/status")
    def status():
        r = q("SELECT COUNT(*) c, MAX(ts) last FROM sightings")[0]
        return {"sightings": r["c"], "last": r["last"], "events": q("SELECT COUNT(*) c FROM events")[0]["c"], "mode": S["mode"]}

    return app


def main():
    from .config import load as load_cfg
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(BASE, "config.json"))
    ap.add_argument("--data", default=os.path.join(BASE, "data"))
    ap.add_argument("--species", default=os.path.join(BASE, "models", "species_de.json"))
    ap.add_argument("--host")
    ap.add_argument("--port", type=int)
    a = ap.parse_args()
    cfg = load_cfg(a.config)["web"]
    host = a.host or cfg["host"]
    crops, clips = os.path.join(a.data, "crops"), os.path.join(a.data, "clips")
    os.makedirs(crops, exist_ok=True); os.makedirs(clips, exist_ok=True)
    app = create_app(os.path.join(a.data, "vogelhaus.db"), crops, clips, a.species, demo=None, force_live=True, web_cfg=cfg)
    auth = app.config["VOGELHAUS_AUTH"]
    if host not in ("127.0.0.1", "localhost", "::1") and auth.mode == "none" and not auth.allow_insecure:
        raise SystemExit("Die Seite soll auf %s lauschen, aber es ist kein Kennwort gesetzt (web.password / web.password_hash in config.json). "
                         "Abbruch - siehe docs/INTERNET.md." % host)
    app.run(host=host, port=a.port or cfg["port"], threaded=True)


if __name__ == "__main__":
    main()
