# Kameras einbinden

Das Programm liest den **RTSP-Videostrom** der Kamera (so wie VLC oder ein Netzwerkrekorder). Fast jede IP-Kamera kann das – oft muss „RTSP" in den Kameraeinstellungen aber erst eingeschaltet und ein eigenes Konto angelegt werden.

## Weg 1: komplette Adresse (am einfachsten)
In `config.json`:
```json
"camera": { "url": "rtsp://benutzer:kennwort@192.168.1.50:554/stream1" }
```
* Sonderzeichen im Kennwort müssen kodiert werden: `@` → `%40`, `:` → `%3A`, `/` → `%2F`, `#` → `%23`, `%` → `%25`. Einfacher: ein Kennwort nur aus Buchstaben und Zahlen.
* Hat die Kamera einen **kleinen Zweitstrom**, trage ihn bei `sub_url` ein und setze `"analysis_stream": "sub"` – die Erkennung wird dann deutlich leichter für den Pi; die Clips kommen weiter vom Hauptstrom (`url`). Bei schwachem Pi oder 4K-Kameras sehr empfehlenswert.

## Weg 2: Vorlage + Einzelteile
```json
"camera": { "preset": "tapo", "host": "192.168.1.50", "user": "benutzer", "password": "kennwort" }
```
Port und Pfade kommen aus der Vorlage und lassen sich mit `port`, `main_path`, `sub_path` überschreiben. Sonderzeichen werden hier automatisch kodiert.

| `preset` | Port | Hauptstrom | Zweitstrom | Hinweis |
|---|---|---|---|---|
| `foscam` | 88 | `/videoMain` | `/videoSub` | Foscam HD (C2 …). **Getestet.** Aktiviert einen Anmeldetest; Foscam sperrt Konten nach mehreren Fehlversuchen |
| `reolink` | 554 | `/h264Preview_01_main` | `/h264Preview_01_sub` | RTSP in der Reolink-App/Weboberfläche aktivieren |
| `hikvision` | 554 | `/Streaming/Channels/101` | `/Streaming/Channels/102` | |
| `dahua` | 554 | `/cam/realmonitor?channel=1&subtype=0` | `…subtype=1` | auch Amcrest/Lorex |
| `tapo` | 554 | `/stream1` | `/stream2` | TP-Link Tapo/Vigi: in der Tapo-App unter *Erweitert → Kamerakonto* ein RTSP-Konto anlegen |
| `mediamtx` | 8554 | `/cam` | `/cam` | Raspberry-Pi-Kamera mit MediaMTX (unten). **Getestet** |
| `generic` | 554 | `/` | `/` | unbekannte Kamera – Pfade selbst eintragen |

Außer `foscam` und `mediamtx` beruhen die Vorlagen auf den üblichen Herstellerangaben und sind **nicht von mir getestet** – stimmt ein Pfad nicht, steht die richtige Adresse meist in der Anleitung oder auf [ispyconnect.com/cameras](https://www.ispyconnect.com/cameras).

## Empfohlene Kameraeinstellungen
* **Videoformat H.264** (nicht H.265/„Smart Codec"): Clips werden ohne Neukodierung aus dem Strom geschnitten, und Browser spielen H.264 ab. Bei H.265 klappt die Erkennung, aber die Clips lassen sich im Browser oft nicht abspielen.
* **Auflösung 1280×720 bis 1920×1080**, 10–15 Bilder/s genügen. Mehr Pixel kosten nur Rechenzeit.
* **Zeit-/Namenseinblendung (OSD) abschalten**, wenn möglich: sie wird fest ins Bild gebrannt und landet in den Ausschnitten. Die Webseite blendet die Zeit selbst ein.
* **Feste IP-Adresse** (im Router eine Reservierung) – sonst findet das Programm die Kamera nach einem Neustart evtl. nicht mehr.
* Gute Belichtung ohne starke Gegenlichtkompensation; Nachtmodus (IR) ist für die Artbestimmung ungeeignet (schwarzweiß) – deshalb gibt es die **Nachtpause** (`night.pause`).

## Kamera ausprobieren, ohne das Programm
```bash
sudo apt-get install -y ffmpeg
ffprobe -rtsp_transport tcp "rtsp://benutzer:kennwort@192.168.1.50:554/stream1"
```
Zeigt dieser Befehl Auflösung und Codec, stimmt die Adresse. Dann `venv/bin/python -m vogelhaus.checkcam`.

## Raspberry-Pi-Kamera als IP-Kamera (z. B. Pi Zero + Camera Module 3)
Der kleine Pi macht mit [MediaMTX](https://github.com/bluenviron/mediamtx) einen RTSP-Server aus der Kamera (Hardware-H.264, ab Camera Module 3 mit Autofokus – wichtig bei kurzem Abstand zum Futterplatz):
```yaml
# mediamtx.yml (Auszug) – auf dem Kamera-Pi
paths:
  cam:
    source: rpiCamera
    rpiCameraWidth: 1920
    rpiCameraHeight: 1080
    rpiCameraFPS: 15
    rpiCameraBitrate: 4000000
    rpiCameraAfMode: continuous
    rpiCameraAfRange: macro      # Nahbereich ca. 10 cm – 1 m
```
Auf dem Vogelhaus-Pi dann `"preset": "mediamtx"`, `"host": "<ip-des-kamera-pi>"`. Die ausführliche Einrichtung (Benutzer, Dienste) ist bei MediaMTX beschrieben.

## USB-Webcam
Wird nicht direkt gelesen. Mit MediaMTX/ffmpeg lässt sie sich als RTSP-Strom bereitstellen (z. B. `ffmpeg -f v4l2 -i /dev/video0 -c:v libx264 -f rtsp rtsp://127.0.0.1:8554/cam` auf einem Pi mit laufendem MediaMTX) und dann wie jede andere Kamera eintragen.

## Sicherheit der Kamera
* Die Kamera gehört **nicht** ins offene Internet (keine Portweiterleitung auf 554/88/80). Nur der Pi spricht mit ihr; von außen wird die Webseite des Programms erreichbar gemacht, siehe [INTERNET.md](INTERNET.md).
* Ein eigenes Kamerakonto nur für den Videostrom (ohne Verwaltungsrechte) ist am besten.
