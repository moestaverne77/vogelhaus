"""Konfiguration: config.json im Projektordner (Vorlage: config.example.json). Alles Fehlende nimmt die Standardwerte unten.
Zugangsdaten stehen nur in config.json - die Datei ist per .gitignore ausgeschlossen und sollte nur fuer den Benutzer lesbar sein (chmod 600)."""
import copy
import json
import os

DEFAULTS = {
    "camera": {"name": "Kamera",
               "url": "", "sub_url": "",                    # entweder komplette Adresse (rtsp://...) ...
               "preset": "", "host": "", "port": 0, "user": "", "password": "",   # ... oder Vorlage + Einzelteile (siehe vogelhaus/camera.py, docs/KAMERAS.md)
               "main_path": "", "sub_path": "",             # Pfade der Vorlage ueberschreiben
               "type": "",                                  # "foscam" aktiviert den Anmeldetest dieser Marke; sonst leer
               "analysis_stream": "main",                   # "main" (beste Artbestimmung) oder "sub" (kleiner, spart CPU/Bandbreite)
               "analysis_fps": 3},
    "location": {"lat": None, "lon": None},                 # Standort in Grad (z. B. 51.05 / 13.74) - nur fuer die Nachtpause
    "motion": {"min_area_frac": 0.004,                      # Anteil bewegter Bildflaeche (auf 320 px Breite), ab dem "Bewegung" gilt
               "start_frames": 2,                           # so viele Analysebilder hintereinander mit Bewegung loesen ein Ereignis aus
               "end_seconds": 6,                            # so lange ohne Bewegung/Vogel = Ereignis zu Ende
               "max_event_seconds": 120},
    "detector": {"score": 0.30, "threads": 2, "min_frames": 2},      # YOLOX-Schwelle; Spur zaehlt erst ab min_frames Bildern mit Vogel
    "species": {"threads": 3, "classify_every_s": 1.2, "max_per_track": 4},
    "night": {"pause": False,                               # True: nachts keine Erkennung (nur Livebild); braucht location.lat/lon
              "before_sunrise_min": 30, "after_sunset_min": 30},
    "storage": {"clips": True, "clip_pre_roll_s": 4, "clip_post_roll_s": 4, "clip_keep_days": 14,
                "ring_dir": "/dev/shm/vogelhaus_ring", "ring_segment_s": 4},
    "web": {"host": "127.0.0.1", "port": 8120,               # host 0.0.0.0 = im ganzen Netz erreichbar (dann ist ein Kennwort Pflicht)
            "auth": "", "password": "", "password_hash": "", "viewer_password": "", "viewer_password_hash": "",   # Zugangsschutz, Erklaerung in vogelhaus/auth.py
            "secure_cookies": False, "session_days": 14, "trusted_proxies": 0, "max_failed_logins": 5, "lockout_minutes": 15,
            "secret_key": "", "allow_insecure": False},
}


def _merge(base, extra):
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def load(path):
    cfg = copy.deepcopy(DEFAULTS)
    if os.path.exists(path):
        _merge(cfg, json.load(open(path, encoding="utf-8")))
    return cfg
