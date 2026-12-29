#!/usr/bin/env bash
# Vogelhaus - Installation auf einem Raspberry Pi (Pi 4/5 mit Raspberry Pi OS 64 bit empfohlen) oder einem anderen Debian/Ubuntu-Rechner.
#   ./install.sh            installiert Pakete, Python-Umgebung, Modelle und richtet die Dienste ein (fragt nach sudo)
#   ./install.sh --no-services    nur Programm + Modelle, ohne systemd-Dienste
set -euo pipefail
cd "$(dirname "$0")"
DIR="$(pwd)"; USER_NAME="$(id -un)"
SERVICES=1; [ "${1:-}" = "--no-services" ] && SERVICES=0

echo "== 1/5 Systempakete (ffmpeg, Python) =="
sudo apt-get update
sudo apt-get install -y python3-venv python3-pip ffmpeg

echo "== 2/5 Python-Umgebung =="
python3 -m venv venv
venv/bin/pip install --upgrade pip
venv/bin/pip install -r requirements.txt

echo "== 3/5 Modelle laden (ca. 220 MB) =="
venv/bin/python scripts/get_models.py

echo "== 4/5 Konfiguration =="
if [ ! -f config.json ]; then
  cp config.example.json config.json
  echo "   config.json aus der Vorlage angelegt - bitte Kamera eintragen (siehe docs/KAMERAS.md)."
fi
chmod 600 config.json
mkdir -p data logs

if [ "$SERVICES" = "1" ]; then
  echo "== 5/5 Dienste einrichten =="
  for s in watcher web; do
    sed -e "s#@DIR@#$DIR#g" -e "s#@USER@#$USER_NAME#g" "deploy/vogelhaus-$s.service" | sudo tee "/etc/systemd/system/vogelhaus-$s.service" > /dev/null
  done
  sudo systemctl daemon-reload
  sudo systemctl enable vogelhaus-web.service vogelhaus-watcher.service
  echo "   Dienste sind eingerichtet, aber noch NICHT gestartet - erst die Kamera in config.json eintragen und testen:"
else
  echo "== 5/5 Dienste uebersprungen (--no-services) =="
fi

cat <<MSG

Fertig. Naechste Schritte:
  1. nano config.json                         Kamera eintragen (camera.url oder camera.preset/host/user/password)
  2. venv/bin/python -m vogelhaus.checkcam    Kamera testen (liest je ein Bild und speichert es in data/)
  3. sudo systemctl start vogelhaus-web vogelhaus-watcher
  4. Browser: http://$(hostname -I 2>/dev/null | awk '{print $1}'):8120   (standardmaessig nur auf dem Pi selbst erreichbar - siehe docs/INTERNET.md fuer Zugriff von aussen)
Logs: journalctl -u vogelhaus-watcher -f
MSG
