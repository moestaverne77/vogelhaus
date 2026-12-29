# Einstellungen (`config.json`)

Alles, was in `config.json` fehlt, nimmt den Standardwert aus `vogelhaus/config.py`. Die Datei enthält Zugangsdaten – sie ist per `.gitignore` vom Repository ausgeschlossen und sollte nur für dich lesbar sein (`chmod 600 config.json`). Änderungen wirken nach `sudo systemctl restart vogelhaus-watcher vogelhaus-web`.

## camera – Kamera
| Schlüssel | Standard | Bedeutung |
|---|---|---|
| `url` | – | komplette Stream-Adresse (`rtsp://…`), siehe [KAMERAS.md](KAMERAS.md) |
| `sub_url` | – | Adresse des kleinen Zweitstroms (optional) |
| `preset`, `host`, `port`, `user`, `password`, `main_path`, `sub_path` | – | Alternative zu `url`: Vorlage + Einzelteile |
| `type` | – | `foscam` aktiviert den Foscam-Anmeldetest (kommt sonst von der Vorlage) |
| `analysis_stream` | `main` | `main` oder `sub` – welcher Strom ausgewertet wird (Clips kommen immer vom Hauptstrom) |
| `analysis_fps` | 3 | wie viele Bilder pro Sekunde höchstens ausgewertet werden (der Pi schafft je nach Modell 1–2,5) |

## location, night – Nachtpause
| Schlüssel | Standard | Bedeutung |
|---|---|---|
| `location.lat`, `location.lon` | – | Standort in Grad, z. B. `51.05` / `13.74` (Osten positiv) |
| `night.pause` | `false` | `true`: nachts keine Erkennung (nur Livebild). Braucht den Standort |
| `night.before_sunrise_min`, `night.after_sunset_min` | 30 / 30 | Puffer um Sonnenauf-/-untergang |

## motion, detector, species – Erkennung
| Schlüssel | Standard | Bedeutung |
|---|---|---|
| `motion.min_area_frac` | 0,004 | Anteil des Bildes (bei 320 px Breite), der sich bewegen muss. Höher = unempfindlicher gegen Wind/Schatten |
| `motion.start_frames` | 2 | so viele Bilder mit Bewegung hintereinander starten ein Ereignis |
| `motion.end_seconds` | 6 | so lange ohne Bewegung/Vogel endet das Ereignis |
| `motion.max_event_seconds` | 120 | längstes Ereignis |
| `detector.score` | 0,30 | Mindestsicherheit des Vogel-Detektors. Niedriger = mehr Treffer, aber auch mehr Fehlalarme |
| `detector.min_frames` | 2 | so viele Bilder mit Vogel braucht eine Sichtung |
| `detector.threads`, `species.threads` | 2 / 3 | Rechenkerne für die Modelle |
| `species.classify_every_s` | 1,2 | Abstand der Artbestimmungen je Vogel |
| `species.max_per_track` | 4 | höchstens so viele Artbestimmungen je Vogel (die Wahrscheinlichkeiten werden gemittelt) |

## storage – Clips
| Schlüssel | Standard | Bedeutung |
|---|---|---|
| `clips` | `true` | `false`: keine Videoclips (spart Speicher und Rechenzeit, nur Bilder) |
| `clip_pre_roll_s`, `clip_post_roll_s` | 4 / 4 | Sekunden vor/nach dem Ereignis |
| `clip_keep_days` | 14 | Clips werden danach gelöscht |
| `ring_dir`, `ring_segment_s` | `/dev/shm/vogelhaus_ring`, 4 | Zwischenspeicher (im Arbeitsspeicher) |

## web – Webseite und Zugangsschutz
| Schlüssel | Standard | Bedeutung |
|---|---|---|
| `host` | `127.0.0.1` | `0.0.0.0` = im ganzen Netz erreichbar. Dann ist ein Kennwort Pflicht (sonst verweigert das Programm den Start) |
| `port` | 8120 | |
| `auth` | automatisch | `login` (Anmeldeseite, Standard sobald ein Kennwort gesetzt ist), `basic` (Browser-Dialog, für Skripte) oder `none` |
| `password` / `password_hash` | – | Kennwort des Administrators (darf alles). **Hash statt Klartext:** `venv/bin/python -m vogelhaus.passwd` |
| `viewer_password` / `viewer_password_hash` | – | optionaler zweiter Zugang zum **Ansehen** (kein Löschen, Korrigieren, Benennen) – z. B. für Familie |
| `secure_cookies` | `false` | `true`, sobald die Seite per HTTPS läuft |
| `session_days` | 14 | Dauer der Anmeldung |
| `trusted_proxies` | 0 | Anzahl vorgeschalteter Reverse-Proxys (Caddy = 1), damit die echte Besucheradresse für die Sperre gilt |
| `max_failed_logins`, `lockout_minutes` | 5 / 15 | Sperre je Adresse nach Fehlversuchen |
| `secret_key` | automatisch | Schlüssel für die Sitzungen; wird in `data/.secret_key` gespeichert |
| `allow_insecure` | `false` | erlaubt den Betrieb auf einer Netzwerkadresse **ohne** Kennwort (nicht empfohlen) |

Ein Beispiel für den Betrieb am Internet steht in [INTERNET.md](INTERNET.md).
