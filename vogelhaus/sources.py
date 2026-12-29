"""Bildquellen: RtspSource (Kamera, Lese-Thread haelt immer das neueste Analysebild, verbindet sich selbst neu) und FileSource (Testvideo)."""
import os
import threading
import time

import cv2


class RtspSource:
    """Liest den Kamerastrom dauerhaft (Lese-Thread, hat immer das neueste Analysebild) und verbindet sich selbst neu. Schlaegt das Oeffnen wiederholt
    fehl, wird die Wartezeit laenger (10 s, 30 s, 1 min ... bis 15 min): falsche Zugangsdaten sollen eine Kamera nicht per Dauerversuch sperren."""
    WAITS = (10, 30, 60, 120, 300, 900)

    def __init__(self, url, fps=3.0, log=print, transport="tcp"):
        self.url, self.interval, self.log = url, 1.0 / max(fps, 0.5), log
        self.latest, self.seq, self.connected, self.last_error = None, 0, False, None
        self.cv = threading.Condition()
        self.running = True
        os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", f"rtsp_transport;{transport}|stimeout;8000000")
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        fails = 0
        while self.running:
            cap = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG)
            if not cap.isOpened():
                self.connected, self.last_error = False, "Verbindung zur Kamera fehlgeschlagen (Adresse, Zugangsdaten oder Netzwerk pruefen)"
                wait = self.WAITS[min(fails, len(self.WAITS) - 1)]
                fails += 1
                self.log("Kamera nicht erreichbar/Anmeldung fehlgeschlagen - neuer Versuch in %d s." % wait)
                time.sleep(wait)
                continue
            fails = 0
            self.connected, self.last_error = True, None
            self.log("Kamera verbunden.")
            last = 0.0
            while self.running:
                if not cap.grab():
                    break
                now = time.time()
                if now - last >= self.interval:
                    ok, frame = cap.retrieve()
                    if ok:
                        with self.cv:
                            self.latest, self.seq = (now, frame), self.seq + 1
                            self.cv.notify_all()
                        last = now
            cap.release()
            self.connected, self.last_error = False, "Verbindung zur Kamera verloren"
            self.log("Kamera getrennt - neuer Versuch in 5 s.")
            time.sleep(5)

    def frames(self):
        seq = 0
        while self.running:
            with self.cv:
                self.cv.wait_for(lambda: self.seq != seq, timeout=2.0)
                if self.seq == seq:
                    yield None                                                 # nichts Neues (fuer Statusmeldungen der Hauptschleife)
                    continue
                seq, item = self.seq, self.latest
            yield item


class FileSource:
    """Testvideo: Zeit = Videozeit in Sekunden; realtime=True spielt in Echtzeit ab."""
    def __init__(self, path, fps=3.0, realtime=False, speed=1.0):
        self.path, self.fps, self.realtime, self.speed = path, fps, realtime, speed
        self.connected, self.last_error = True, None

    def frames(self):
        cap = cv2.VideoCapture(self.path)
        vfps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        step = max(1, int(round(vfps / self.fps)))
        n, start = 0, time.time()
        while True:
            ok = cap.grab()
            if not ok:
                break
            if n % step == 0:
                ok, frame = cap.retrieve()
                if ok:
                    t = n / vfps
                    if self.realtime:
                        wait = start + t / self.speed - time.time()
                        if wait > 0:
                            time.sleep(wait)
                    yield (t, frame)
            n += 1
        cap.release()
