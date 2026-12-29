# Installation auf dem Raspberry Pi

## 1. Raspberry Pi vorbereiten
1. **Raspberry Pi Imager** auf deinem Rechner installieren (raspberrypi.com/software).
2. Betriebssystem: **Raspberry Pi OS Lite (64-bit)**. Im Imager unter „Einstellungen bearbeiten": Hostnamen (z. B. `vogelhaus`), Benutzer + Kennwort, WLAN (falls kein Netzwerkkabel) und **SSH aktivieren**.
3. SD-Karte (oder besser SSD/USB-Stick) beschreiben, in den Pi stecken, einschalten, 2–3 Minuten warten.
4. Von deinem Rechner aus anmelden: `ssh benutzer@vogelhaus.local` (oder mit der IP-Adresse aus dem Router).

## 2. Programm holen und installieren
```bash
sudo apt-get install -y git
git clone https://github.com/moestaverne77/vogelhaus.git
cd vogelhaus
./install.sh
```
Das Skript (fragt einmal nach dem sudo-Kennwort) macht Folgendes:
* installiert `ffmpeg` und Python-Werkzeuge,
* legt eine eigene Python-Umgebung `venv/` an und installiert die Bibliotheken,
* lädt die beiden Modelle (ca. 220 MB, Prüfsummen werden kontrolliert; Lizenzen siehe README),
* legt `config.json` aus der Vorlage an,
* richtet die Dienste `vogelhaus-watcher` (Erkennung) und `vogelhaus-web` (Webseite) ein – startet sie aber noch nicht.

Dauer: je nach Pi und Internet 5–15 Minuten. Mit `./install.sh --no-services` entfallen die Dienste (zum Ausprobieren von Hand).

## 3. Kamera eintragen und testen
```bash
nano config.json
```
Einfachster Weg: die komplette Stream-Adresse deiner Kamera bei `camera.url` eintragen, z. B.
`"url": "rtsp://benutzer:kennwort@192.168.1.50:554/stream1"`. Wie du die Adresse findest und welche Vorlagen es gibt: [KAMERAS.md](KAMERAS.md).

```bash
venv/bin/python -m vogelhaus.checkcam
```
Das liest ein Bild vom Kamerastrom und speichert es in `data/kamera_haupt.jpg` (zum Ansehen z. B. mit `scp` auf deinen Rechner holen). **Erst weitermachen, wenn „OK" mit der Bildgröße erscheint.**

Optional: Standort für die Nachtpause eintragen (`location.lat/lon`, `night.pause: true`), siehe [KONFIGURATION.md](KONFIGURATION.md).

## 4. Starten
```bash
sudo systemctl start vogelhaus-web vogelhaus-watcher
```
Die Dienste starten ab jetzt bei jedem Einschalten des Pi von selbst.
* **Status ansehen:** `systemctl status vogelhaus-watcher`, Protokoll live: `journalctl -u vogelhaus-watcher -f`
* **Webseite:** zunächst nur auf dem Pi selbst (`http://127.0.0.1:8120`). Für Zugriff im Heimnetz in `config.json` `"web": {"host": "0.0.0.0", "password": "..."}` setzen (ohne Kennwort verweigert das Programm den Start), dann `sudo systemctl restart vogelhaus-web` und `http://<ip-des-pi>:8120` öffnen. Von außen: [INTERNET.md](INTERNET.md).
* Die Seite **Live** zeigt das Kamerabild, Statuszähler und – sobald ein Vogel erkannt wird – grüne Rahmen. Kommt dort „Kamera verbunden", läuft die Erkennung.

## 5. Gut zu wissen
* **Position der Kamera** entscheidet über die Trefferquote: Vogel möglichst groß im Bild (grob mindestens ein Zehntel der Bildbreite), gleichmäßiger Hintergrund, kein Gegenlicht. Auf der Seite „Live" siehst du, was der Detektor sieht.
* **Diagnose:** Die Livezeile zeigt „bester Vogelkandidat" (auch unter der Schwelle von 30 %); die Bilder dazu liegen in `data/debug_best.jpg` und `data/debug_candidates/`.
* **Speicherplatz:** Clips werden nach `storage.clip_keep_days` Tagen (Standard 14) gelöscht, Bilder und Datenbank bleiben. Der Kamerastrom wird für Clips in `/dev/shm` (Arbeitsspeicher) zwischengepuffert.
* **Aktualisieren:**
  ```bash
  cd ~/vogelhaus && git pull
  venv/bin/pip install -r requirements.txt
  sudo systemctl restart vogelhaus-web vogelhaus-watcher
  ```
* **Sichern:** den Ordner `data/` (Datenbank `vogelhaus.db`, `crops/`, `clips/`) und `config.json` kopieren.
* **Deinstallieren:** `sudo systemctl disable --now vogelhaus-web vogelhaus-watcher; sudo rm /etc/systemd/system/vogelhaus-*.service` und den Ordner löschen.

## 6. Wenn etwas nicht klappt
| Beobachtung | Ursache / Abhilfe |
|---|---|
| `checkcam`: „KEIN BILD" | Adresse/Pfad falsch, RTSP in der Kamera nicht aktiviert, Zugangsdaten falsch, Kamera nicht im selben Netz. Der Test mit `ffprobe "rtsp://…"` zeigt dasselbe ohne dieses Programm. |
| Live-Seite: „keine Kamera" | Watcher läuft, bekommt aber keinen Strom: `journalctl -u vogelhaus-watcher -n 50`. Bei falschen Zugangsdaten wartet das Programm zunehmend länger (bis 15 min), um die Kamera nicht zu sperren – nach dem Korrigieren der `config.json` den Dienst neu starten. |
| Nie eine Sichtung | Vogel zu klein/zu schnell/Gegenlicht – „bester Vogelkandidat" auf der Live-Seite und `data/debug_best.jpg` ansehen. `detector.score` vorsichtig senken (z. B. 0,2) oder die Kamera näher heranholen. |
| Viele „Bewegung ohne Vogel" | Wind, Schatten, Regen: `motion.min_area_frac` erhöhen (z. B. 0,01). Harmlos – es entstehen weder Bilder noch Clips. |
| Pi wird heiß / langsam | `analysis_fps` auf 2 senken, `analysis_stream: "sub"` (kleinerer Strom) nutzen, Gehäuse mit Lüfter. |
| Webseite lädt, Seite „Live" ohne Bild | Watcher läuft nicht (Status prüfen) oder `data/live.jpg` fehlt noch (erst nach Kameraverbindung). |
