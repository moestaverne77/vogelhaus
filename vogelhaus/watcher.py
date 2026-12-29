"""Vogelhaus-Dienst: holt Bilder von der Kamera, erkennt Voegel, bestimmt die Art und schreibt Sichtungen in die Datenbank.

Start:  venv/bin/python -m vogelhaus.watcher                       (Kamera laut config.json, siehe docs/KAMERAS.md)
Test:   venv/bin/python -m vogelhaus.watcher --source video.mp4 --data data/_test   (Testvideo statt Kamera; Zeit = Videozeit)

Ablauf (pro Analysebild, ca. 3 pro Sekunde):
  1. Bewegungsmelder (MOG2) - billig, laeuft immer. Ab `start_frames` Bildern mit Bewegung beginnt ein EREIGNIS.
  2. Im Ereignis: Vogel-Detektor (YOLOX-nano) auf jedem Bild, Spurverfolgung (IoU) macht aus den Rahmen einzelne Voegel (Spuren).
  3. Je Spur wird der Ausschnitt im Abstand von `classify_every_s` bis zu `max_per_track`-mal artbestimmt (BirdTrace); die Wahrscheinlichkeiten werden gemittelt,
     der Ausschnitt mit der groessten Flaeche x Sicherheit wird Bild + Merkmalsvektor der Sichtung.
  4. Ereignis-Ende (`end_seconds` ohne Bewegung/Vogel): je Spur mit genug Bildern eine Sichtung (Tabelle sightings), ein Clip mit Vorlauf (Ring aus dem
     Kamerastrom, ohne Neukodierung), Ausschnitt nach data/crops/<id>.jpg. Bewegung ohne Vogel wird verworfen (kein Eintrag, kein Clip).
  5. Nebenbei: data/live.jpg (Bild mit Rahmen, fuer die Seite "Live"), data/status.json, stuendliches Aufraeumen alter Clips.
Zeitstempel in der Datenbank sind Ortszeit. Alles laeuft mit niedriger Prioritaet (nice 10).
"""
import argparse
import json
import logging
import os
import threading
import time
from datetime import datetime

import cv2
import numpy as np

from . import camera as vcam
from . import db as vdb
from .config import load as load_cfg
from .detector import BirdDetector
from .motion import MotionGate
from .recorder import FileRecorder, NullRecorder, RingRecorder
from .sources import FileSource, RtspSource
from .species import SpeciesClassifier
from .sun import sunrise_sunset
from .tracker import Tracker

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
log = logging.getLogger("vogelhaus")


def wait_for_config_change(path, seconds):
    """Wartet bis zu `seconds` Sekunden, bricht aber ab, sobald sich config.json aendert (neue Zugangsdaten)."""
    try:
        m0 = os.path.getmtime(path)
    except OSError:
        m0 = 0
    end = time.time() + seconds
    while time.time() < end:
        time.sleep(5)
        try:
            if os.path.getmtime(path) != m0:
                return
        except OSError:
            pass


class Watcher:
    def __init__(self, cfg, data_dir, source_file=None, realtime=False, speed=1.0):
        self.cfg, self.data = cfg, os.path.abspath(data_dir)
        for d in ("crops", "clips"):
            os.makedirs(os.path.join(self.data, d), exist_ok=True)
        self.conn = vdb.connect(os.path.join(self.data, "vogelhaus.db"))
        self.dblock = threading.Lock()
        self.det = BirdDetector(os.path.join(BASE, "models", "yolox_nano.onnx"), threads=cfg["detector"]["threads"], score_thr=min(0.10, cfg["detector"]["score"]))
        self.score = cfg["detector"]["score"]                       # unter 0.10 erkannte Kandidaten zaehlen nur fuers Diagnose-Maximum (status.json "bird_max_score")
        self.max_raw = 0.0
        self.cand_t = 0.0
        self.cls = SpeciesClassifier(os.path.join(BASE, "models", "birdtrace_emb.onnx"), os.path.join(BASE, "models", "birdtrace_classes.json"),
                                     os.path.join(BASE, "models", "species_de.json"), threads=cfg["species"]["threads"])
        self.gate, self.tracker = MotionGate(), Tracker()
        self.file_mode = source_file is not None
        self.wall0 = time.time()
        cam, st = cfg["camera"], cfg["storage"]
        if self.file_mode:
            self.src = FileSource(source_file, fps=cam["analysis_fps"], realtime=realtime, speed=speed)
            self.rec = FileRecorder(source_file)
        else:
            self.src = RtspSource(vcam.stream_url(cam, cam["analysis_stream"]), fps=cam["analysis_fps"], log=log.info)
            self.rec = (RingRecorder(vcam.stream_url(cam, "main"), st["ring_dir"], seg_s=st["ring_segment_s"], log=log.info) if st.get("clips", True)
                        else NullRecorder())
        self.event, self.streak = None, 0
        self.n_frames, self.last_live, self.last_status, self.last_clean = 0, 0.0, 0.0, 0.0
        self.counts = {"events": 0, "sightings": 0, "no_bird": 0}
        self.t_run = time.time()
        self.sun, self.sun_t, self.wake_at, self.src_is_file = None, 0.0, 0.0, bool(source_file)
        self.day = time.strftime("%Y-%m-%d")                      # Tageszaehler (Ereignisse, Sichtungen, Bewegung ohne Vogel) (Reset um 0 Uhr)
        self.clip_threads = []

    # ---- Zeit ----
    def wall(self, t):
        return self.wall0 + t if self.file_mode else t

    def ts(self, t):
        return datetime.fromtimestamp(self.wall(t)).strftime("%Y-%m-%d %H:%M:%S")

    # ---- Status / Live-Bild ----
    def is_night(self):
        """True, wenn die Erkennung ruhen soll: von (Sonnenuntergang + after) bis (Sonnenaufgang - before) laut location.lat/lon (siehe sun.py).
        Setzt self.wake_at. Ohne Standort oder mit night.pause = false nie Nacht."""
        n, loc = self.cfg.get("night") or {}, self.cfg.get("location") or {}
        if not n.get("pause") or self.src_is_file or loc.get("lat") is None or loc.get("lon") is None:
            return False
        now = time.time()
        today = datetime.fromtimestamp(now).date()
        rise, sset = sunrise_sunset(loc["lat"], loc["lon"], today)
        if rise is None:                                                          # Polartag/-nacht: keine Pause
            return False
        rise -= n.get("before_sunrise_min", 30) * 60
        sset += n.get("after_sunset_min", 30) * 60
        if now < rise:
            self.wake_at = rise
            return True
        if now > sset:
            nr, _ = sunrise_sunset(loc["lat"], loc["lon"], today.fromordinal(today.toordinal() + 1))
            self.wake_at = (nr if nr else rise + 86400) - n.get("before_sunrise_min", 30) * 60
            return True
        return False

    def write_status(self, state):
        now = time.time()
        s = {"ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "state": state, "camera_connected": bool(self.src.connected), "error": self.src.last_error,
             "analysis_fps": round(self.n_frames / max(1.0, now - self.t_run), 2), "bird_max_score": round(self.max_raw, 2), **self.counts}
        tmp = os.path.join(self.data, "status.json.tmp")
        with open(tmp, "w") as f:
            json.dump(s, f)
        os.replace(tmp, os.path.join(self.data, "status.json"))
        self.last_status = now

    def write_live(self, frame, dets=(), labels=()):
        now = time.time()
        if now - self.last_live < 2.0:
            return
        self.last_live = now
        h, w = frame.shape[:2]
        img = cv2.resize(frame, (960, int(960 * h / w)), interpolation=cv2.INTER_AREA)
        k = 960 / w
        for d, lab in zip(dets, labels):
            x1, y1, x2, y2 = [int(v * k) for v in d["bbox"]]
            cv2.rectangle(img, (x1, y1), (x2, y2), (123, 216, 143), 2)
            cv2.putText(img, f"{lab} {d['score']:.2f}", (x1, max(14, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (123, 216, 143), 2)
        tmp = os.path.join(self.data, "live.tmp.jpg")
        cv2.imwrite(tmp, img, [cv2.IMWRITE_JPEG_QUALITY, 78])
        os.replace(tmp, os.path.join(self.data, "live.jpg"))

    # ---- Artbestimmung je Spur ----
    def maybe_classify(self, tr, d, frame, t):
        c = self.cfg["species"]
        if tr.n_cls >= c["max_per_track"] or (tr.n_cls > 0 and t - tr.last_cls_t < c["classify_every_s"]):
            return
        crop = SpeciesClassifier.square_crop(frame, d["bbox"], gray_fill=True)
        r = self.cls.classify(crop)
        tr.last_cls_t = t
        tr.add_classification(r, crop, d["bbox"], d["score"])

    # ---- Ereignis abschliessen ----
    def finalize(self, t_end):
        ev, self.event, self.streak = self.event, None, 0
        tracks = self.tracker.expired(t_end, force=True)
        good = [tr for tr in tracks if tr.n_det >= self.cfg["detector"]["min_frames"] and tr.n_cls > 0]
        if not good:
            self.counts["no_bird"] += 1
            with self.dblock:                                                   # Gesamtzaehler bleibt ueber Neustarts erhalten
                self.conn.execute("INSERT INTO meta (key, value) VALUES ('no_bird_total', '1') ON CONFLICT(key) DO UPDATE SET value = CAST(value AS INTEGER) + 1")
                self.conn.commit()
            log.info("Bewegung ohne Vogel (%d kurze Spuren verworfen).", len(tracks))
            return
        allowed = self.cls.allowed
        with self.dblock:
            cur = self.conn.execute("INSERT INTO events (ts_start, ts_end, camera, motion_frames, sightings) VALUES (?,?,?,?,0)",
                                    (self.ts(ev["t0"]), self.ts(t_end), self.cfg["camera"]["name"], ev["frames"]))
            ev_id = cur.lastrowid
            names = []
            for tr in good:
                p = tr.mean_probs()
                order = np.argsort(-p)[:5]
                top = [{"name": self.cls.names[allowed[i]], "de": self.cls.de[self.cls.names[allowed[i]]], "p": float(p[i])} for i in order]
                b = tr.best
                cur = self.conn.execute(
                    """INSERT INTO sightings (event_id, ts, camera, species, species_de, species_score, top5, outside_list, det_score, bbox, frames,
                                              embedding, embedding_model, embedding_dim, demo)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)""",
                    (ev_id, self.ts(tr.t_first), self.cfg["camera"]["name"], top[0]["name"], top[0]["de"], top[0]["p"], json.dumps(top, ensure_ascii=False),
                     json.dumps(b["outside"]) if b["outside"] else None, tr.det_max, json.dumps([int(v) for v in b["bbox"]]), tr.n_det,
                     b["embedding"].astype(np.float32).tobytes(), "birdtrace-fastvit-ma36", int(b["embedding"].shape[0])))
                sid = cur.lastrowid
                crop = b["crop"]
                if max(crop.shape[:2]) > 480:
                    crop = cv2.resize(crop, (480, 480), interpolation=cv2.INTER_AREA)
                cv2.imwrite(os.path.join(self.data, "crops", f"{sid}.jpg"), crop, [cv2.IMWRITE_JPEG_QUALITY, 90])
                self.conn.execute("UPDATE sightings SET crop=? WHERE id=?", (f"{sid}.jpg", sid))
                names.append(f"{top[0]['de']} {top[0]['p'] * 100:.0f} %")
            self.conn.execute("UPDATE events SET sightings=? WHERE id=?", (len(good), ev_id))
            self.conn.commit()
        self.counts["events"] += 1
        self.counts["sightings"] += len(good)
        log.info("Ereignis %d: %s", ev_id, ", ".join(names))
        th = threading.Thread(target=self._make_clip, args=(ev_id, ev["t0"], t_end), daemon=True)
        th.start()
        self.clip_threads = [t for t in self.clip_threads if t.is_alive()] + [th]

    def _make_clip(self, ev_id, t0, t1):
        st = self.cfg["storage"]
        if not self.file_mode:
            time.sleep(st["clip_post_roll_s"] + st["ring_segment_s"] + 1)             # Segment mit dem Ende des Ereignisses fertig schreiben lassen
        name = f"e{ev_id}.mp4"
        out = os.path.join(self.data, "clips", name)
        if self.rec.make_clip(t0 - st["clip_pre_roll_s"], t1 + st["clip_post_roll_s"], out):
            with self.dblock:
                self.conn.execute("UPDATE events SET clip=? WHERE id=?", (name, ev_id))
                self.conn.execute("UPDATE sightings SET clip=? WHERE event_id=?", (name, ev_id))
                self.conn.commit()
        else:
            log.warning("Clip zu Ereignis %d konnte nicht erstellt werden.", ev_id)

    # ---- Aufraeumen ----
    def clean(self):
        keep = self.cfg["storage"]["clip_keep_days"] * 86400
        d = os.path.join(self.data, "clips")
        for f in os.listdir(d):
            p = os.path.join(d, f)
            try:
                if time.time() - os.path.getmtime(p) > keep:
                    os.remove(p)
                    with self.dblock:
                        self.conn.execute("UPDATE sightings SET clip=NULL WHERE clip=?", (f,))
                        self.conn.execute("UPDATE events SET clip=NULL WHERE clip=?", (f,))
                        self.conn.commit()
            except OSError:
                pass
        self.last_clean = time.time()

    # ---- Hauptschleife ----
    def run(self, max_seconds=None):
        m, fps = self.cfg["motion"], self.cfg["camera"]["analysis_fps"]
        last_t = 0.0
        for item in self.src.frames():
            now = time.time()
            if time.strftime("%Y-%m-%d") != self.day:
                self.day = time.strftime("%Y-%m-%d")
                self.counts = {"events": 0, "sightings": 0, "no_bird": 0}
                self.max_raw = 0.0
            night = self.is_night()
            if now - self.last_status > 5:
                if night:
                    self.write_status("Nacht - pausiert bis " + time.strftime("%H:%M", time.localtime(self.wake_at)))
                else:
                    self.write_status("aktiv" if self.event else ("bereit" if self.src.connected else "keine Kamera"))
            if now - self.last_clean > 3600:
                self.clean()
            if max_seconds and now - self.t_run > max_seconds:
                break
            if item is None:
                continue
            t, frame = item
            last_t = t
            if night:                                                     # Nacht: nur Livebild, keine Erkennung (offenes Ereignis sauber beenden)
                if self.event is not None:
                    self.finalize(t)
                    self.event, self.streak = None, 0
                self.write_live(frame)
                continue
            self.n_frames += 1
            motion = self.gate.update(frame)
            moving = motion >= m["min_area_frac"]
            if self.event is None:
                self.streak = self.streak + 1 if moving else 0
                if self.streak >= m["start_frames"]:
                    self.event = {"t0": t - 1.0 / fps, "last": t, "frames": 0}
                    log.info("Bewegung - Ereignis beginnt (%.1f %% Bildflaeche).", motion * 100)
                else:
                    self.write_live(frame)
                    continue
            ev = self.event
            ev["frames"] += 1
            raw = self.det.detect(frame)
            if raw and raw[0]["score"] >= 0.10 and time.time() - self.cand_t > 8:        # Diagnose: jeden Kandidaten >= 10 % (hoechstens alle 8 s) ablegen, max. 300 Dateien
                self.cand_t = time.time()
                cdir = os.path.join(self.data, "debug_candidates")
                os.makedirs(cdir, exist_ok=True)
                x1, y1, x2, y2 = [int(v) for v in raw[0]["bbox"]]
                h_, w_ = frame.shape[:2]
                pad = max(x2 - x1, y2 - y1)
                crop = frame[max(0, y1 - pad):min(h_, y2 + pad), max(0, x1 - pad):min(w_, x2 + pad)]
                name = time.strftime("%Y%m%d_%H%M%S") + "_%02d.jpg" % int(raw[0]["score"] * 100)
                cv2.imwrite(os.path.join(cdir, name), crop, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
                old = sorted(os.listdir(cdir))
                for f in old[:-300]:
                    os.remove(os.path.join(cdir, f))
            if raw and raw[0]["score"] > self.max_raw:                       # Diagnose: Bild mit dem bisher besten Kandidaten heute ablegen
                self.max_raw = raw[0]["score"]
                dbg = frame.copy()
                x1, y1, x2, y2 = [int(v) for v in raw[0]["bbox"]]
                cv2.rectangle(dbg, (x1, y1), (x2, y2), (0, 255, 255), 3)
                cv2.putText(dbg, "%.2f" % self.max_raw, (x1, max(30, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 255), 3)
                cv2.imwrite(os.path.join(self.data, "debug_best.jpg"), cv2.resize(dbg, (960, int(960 * dbg.shape[0] / dbg.shape[1]))))
            dets = [d for d in raw if d["score"] >= self.score]
            hits = self.tracker.update(dets, t)
            for tr, d in hits:
                self.maybe_classify(tr, d, frame, t)
            if moving or hits:
                ev["last"] = t
            self.write_live(frame, [d for _, d in hits], [f"#{tr.id}" for tr, _ in hits])
            if t - ev["last"] > m["end_seconds"] or t - ev["t0"] > m["max_event_seconds"]:
                self.finalize(t)
        if self.event is not None:
            self.finalize(last_t)
        for th in self.clip_threads:                                                       # laufende Clip-Erstellung abwarten (beim Test mit Video wichtig)
            th.join(timeout=120)
        self.write_status("beendet")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(BASE, "config.json"))
    ap.add_argument("--data", default=os.path.join(BASE, "data"))
    ap.add_argument("--source", help="Testvideo statt Kamera")
    ap.add_argument("--realtime", action="store_true")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--max-seconds", type=float)
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    try:
        os.nice(10)
    except OSError:
        pass
    cfg = load_cfg(a.config)
    cam = cfg["camera"]

    def put_status(state, error=None):
        os.makedirs(a.data, exist_ok=True)
        with open(os.path.join(a.data, "status.json"), "w") as f:
            json.dump({"ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "state": state, "camera_connected": False, "error": error}, f)

    while not a.source:                       # erst starten, wenn die Kamera antwortet (ein Versuch, dann Pause - Sperrschutz bei falschen Zugangsdaten)
        cfg = load_cfg(a.config)
        cam = cfg["camera"]
        if not (cam.get("url") or cam.get("host")):
            log.warning("Keine Kamera eingetragen: camera.url oder camera.host in %s setzen - warte.", a.config)
            put_status("keine Kamera eingetragen", "camera.url oder camera.host in config.json eintragen")
            wait_for_config_change(a.config, 60)
            continue
        if vcam.has_credentials_problem(cam):
            log.warning("Kamera-Zugangsdaten fehlen in %s (camera.user / camera.password) - warte.", a.config)
            put_status("keine Zugangsdaten", "camera.user/camera.password in config.json eintragen")
            wait_for_config_change(a.config, 60)
            continue
        try:
            res, msg = vcam.preflight(cam)
        except ValueError as e:
            put_status("Konfiguration fehlerhaft", str(e))
            wait_for_config_change(a.config, 60)
            continue
        if res in ("ok", "unbekannt"):
            log.info("Kamera-Pruefung: %s", msg)
            break
        log.warning("Kamera-Pruefung: %s", msg)
        if res == "auth":
            put_status("Zugangsdaten abgelehnt", msg + " - naechster Versuch in 15 Minuten oder sobald config.json geaendert wird")
            wait_for_config_change(a.config, 900)
        else:
            put_status("Kamera nicht erreichbar", msg + " - neuer Versuch in 1 Minute")
            wait_for_config_change(a.config, 60)
    w = Watcher(cfg, a.data, source_file=a.source, realtime=a.realtime, speed=a.speed)
    log.info("Vogelhaus-Dienst gestartet (%s).", a.source or "Kamera " + vcam.mask_url(vcam.stream_url(cam, "main")))
    try:
        w.run(max_seconds=a.max_seconds)
    finally:
        w.rec.close()


if __name__ == "__main__":
    main()
