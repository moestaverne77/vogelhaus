"""Kamera-Test:  venv/bin/python -m vogelhaus.checkcam [--config config.json]
Zeigt die verwendete Adresse (ohne Kennwort), prueft die Erreichbarkeit, liest je ein Bild vom Haupt- und Zweitstrom und speichert sie als
data/kamera_haupt.jpg und data/kamera_sub.jpg. ACHTUNG: pro Aufruf ein Anmeldeversuch je Strom - bei falschen Zugangsdaten nicht in schneller Folge wiederholen."""
import argparse
import os
import sys

import cv2

from . import camera as vcam
from .config import load

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(BASE, "config.json"))
    ap.add_argument("--data", default=os.path.join(BASE, "data"))
    a = ap.parse_args()
    cam = load(a.config)["camera"]
    try:
        urls = {"haupt": vcam.stream_url(cam, "main"), "sub": vcam.stream_url(cam, "sub")}
    except ValueError as e:
        sys.exit(f"Konfiguration unvollstaendig: {e}")
    print("Vorlage/Typ:", cam.get("preset") or "(keine)", "/", vcam.camera_type(cam))
    res, msg = vcam.preflight(cam)
    print(f"Vorpruefung: {res} - {msg}")
    if res in ("auth", "offline"):
        sys.exit(1)
    os.makedirs(a.data, exist_ok=True)
    os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;8000000")
    done = set()
    for name, url in urls.items():
        if url in done:
            print(f"{name}: gleiche Adresse wie zuvor - uebersprungen")
            continue
        done.add(url)
        print(f"{name}: {vcam.mask_url(url)}")
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
        ok, frame = cap.read() if cap.isOpened() else (False, None)
        cap.release()
        if not ok:
            print(f"  -> KEIN BILD (Adresse, Pfad, Zugangsdaten oder Netzwerk pruefen; docs/KAMERAS.md)")
            continue
        out = os.path.join(a.data, f"kamera_{name}.jpg")
        cv2.imwrite(out, frame)
        print(f"  -> OK, {frame.shape[1]}x{frame.shape[0]} Pixel, gespeichert: {out}")


if __name__ == "__main__":
    main()
