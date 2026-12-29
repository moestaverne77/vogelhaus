"""Kamera-Einbindung: Stream-Adressen aus config.json bauen (beliebige IP-Kamera per RTSP/HTTP), Vorlagen fuer gaengige Hersteller, Vorabpruefung.

Zwei Wege in config.json (Abschnitt "camera"):
  1) Komplette Adresse:   "url": "rtsp://benutzer:kennwort@192.168.1.50:554/stream1"   (optional "sub_url" fuer den kleinen Zweitstrom)
  2) Einzelteile:         "preset": "tapo", "host": "192.168.1.50", "user": "...", "password": "..."    (Port/Pfade kommen aus der Vorlage und
                          lassen sich mit "port", "main_path", "sub_path" ueberschreiben)
Sonderzeichen in Benutzer/Kennwort werden bei Weg 2 automatisch kodiert; bei Weg 1 musst du sie selbst kodieren (@ -> %40, : -> %3A, / -> %2F).
"""
import re
import socket
from urllib.parse import quote, urlsplit

# Pfade sind Erfahrungswerte der Hersteller; die genaue Adresse steht meist in der Anleitung/Weboberflaeche der Kamera ("RTSP"). Getestet: foscam (C2), mediamtx.
PRESETS = {
    "foscam":    {"port": 88,   "main_path": "/videoMain", "sub_path": "/videoSub", "type": "foscam", "note": "Foscam HD (C2 u. a.), Port 88; Konto wird nach Fehlversuchen gesperrt"},
    "reolink":   {"port": 554,  "main_path": "/h264Preview_01_main", "sub_path": "/h264Preview_01_sub", "note": "Reolink; RTSP in den Kameraeinstellungen aktivieren"},
    "hikvision": {"port": 554,  "main_path": "/Streaming/Channels/101", "sub_path": "/Streaming/Channels/102", "note": "Hikvision"},
    "dahua":     {"port": 554,  "main_path": "/cam/realmonitor?channel=1&subtype=0", "sub_path": "/cam/realmonitor?channel=1&subtype=1", "note": "Dahua/Amcrest/Lorex"},
    "tapo":      {"port": 554,  "main_path": "/stream1", "sub_path": "/stream2", "note": "TP-Link Tapo/Vigi; in der Tapo-App 'Kamerakonto' (RTSP-Benutzer) anlegen"},
    "mediamtx":  {"port": 8554, "main_path": "/cam", "sub_path": "/cam", "note": "Raspberry-Pi-Kamera mit MediaMTX (siehe docs/PI_KAMERA.md)"},
    "generic":   {"port": 554,  "main_path": "/", "sub_path": "/", "note": "unbekannte Kamera - Pfade selbst eintragen"},
}


def stream_url(cam, which="main"):
    """Adresse des Haupt- ("main") oder Zweitstroms ("sub"). Mit "url"/"sub_url" gilt die dort angegebene Adresse unveraendert."""
    if cam.get("url"):
        return cam.get("sub_url") or cam["url"] if which == "sub" else cam["url"]
    p = PRESETS.get(cam.get("preset") or "generic", PRESETS["generic"])
    host = cam.get("host")
    if not host:
        raise ValueError("camera.host fehlt (oder camera.url angeben)")
    port = cam.get("port") or p["port"]
    path = (cam.get("main_path") if which == "main" else cam.get("sub_path")) or (p["main_path"] if which == "main" else p["sub_path"])
    auth = ""
    if cam.get("user"):
        auth = quote(cam["user"], safe="") + (":" + quote(cam.get("password", ""), safe="") if cam.get("password") is not None else "") + "@"
    return f"rtsp://{auth}{host}:{port}{path}"


def mask_url(url):
    """Adresse ohne Kennwort (fuer Logs/Status)."""
    return re.sub(r"(://[^:/@]+:)[^@]*@", r"\1***@", url)


def camera_type(cam):
    return cam.get("type") or PRESETS.get(cam.get("preset") or "", {}).get("type") or "rtsp"


def host_port(cam):
    u = urlsplit(stream_url(cam, "main"))
    return u.hostname, u.port or 554


def has_credentials_problem(cam):
    """Foscam-Vorlage ohne Benutzer: nichts zu pruefen sonst; True = Eintrag fehlt."""
    if cam.get("url"):
        return False
    return camera_type(cam) == "foscam" and not (cam.get("user") and cam.get("password"))


def preflight(cam):
    """Prueft die Kamera EINMAL vor dem Start. -> ("ok"|"auth"|"offline"|"unbekannt", Text).
    Foscam: Anmeldetest ueber die Web-Schnittstelle (erkennt falsche Zugangsdaten, ohne die Kamera zu sperren). Alle anderen: nur ob der Port antwortet -
    ob die Zugangsdaten stimmen, zeigt sich erst beim Oeffnen des Streams (das Programm wartet dann zunehmend laenger, siehe sources.RtspSource)."""
    host, port = host_port(cam)
    if camera_type(cam) == "foscam" and cam.get("user") and not cam.get("url"):
        import requests
        try:
            r = requests.get(f"http://{host}:{cam.get('port') or 88}/cgi-bin/CGIProxy.fcgi",
                             params={"cmd": "getDevInfo", "usr": cam["user"], "pwd": cam.get("password", "")}, timeout=20)
        except requests.RequestException as e:
            return "offline", f"Kamera nicht erreichbar ({e.__class__.__name__})"
        if r.status_code == 401:
            return "auth", "Zugangsdaten abgelehnt (HTTP 401)"
        m = re.search(r"<result>(-?\d+)</result>", r.text)
        if m and m.group(1) == "0":
            return "ok", "Anmeldung an der Kamera erfolgreich"
        if m and m.group(1) in ("-2", "-3"):
            return "auth", "Zugangsdaten abgelehnt (Foscam sperrt Konten nach mehreren Fehlversuchen zeitweise)"
        return "unbekannt", f"unerwartete Antwort der Kamera (HTTP {r.status_code})"
    try:
        with socket.create_connection((host, port), timeout=8):
            pass
    except OSError as e:
        return "offline", f"{host}:{port} antwortet nicht ({e.__class__.__name__})"
    return "unbekannt", f"{host}:{port} erreichbar (Zugangsdaten werden beim Oeffnen des Streams geprueft)"
