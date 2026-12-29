"""Clips: RingRecorder haelt per ffmpeg (ohne Neukodierung, -c copy) die letzten Sekunden des Kamerastroms in kleinen Segmenten im Arbeitsspeicher und setzt daraus
bei einem Ereignis einen Clip MIT Vorlauf zusammen. FileRecorder schneidet fuer Tests den Clip aus dem Testvideo."""
import glob
import os
import subprocess
import threading
import time


class NullRecorder:
    """Ohne Clips (storage.clips = false): spart Speicher/CPU, die Sichtungen haben dann nur das Bild."""
    def make_clip(self, t0, t1, out):
        return False

    def close(self):
        pass


class FileRecorder:
    def __init__(self, path):
        self.path = path

    def make_clip(self, t0, t1, out):
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{max(0, t0):.2f}", "-to", f"{t1:.2f}", "-i", self.path, "-an", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "27", "-vf", "scale=-2:480", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], capture_output=True)
        return r.returncode == 0 and os.path.exists(out)

    def close(self):
        pass


class RingRecorder:
    def __init__(self, url, ring_dir, seg_s=4, keep_s=120, log=print):
        self.url, self.dir, self.seg, self.keep, self.log = url, ring_dir, seg_s, keep_s, log
        self.proc, self.running = None, True
        os.makedirs(ring_dir, exist_ok=True)
        for f in glob.glob(os.path.join(ring_dir, "*.ts")):
            os.remove(f)
        threading.Thread(target=self._run, daemon=True).start()

    def _start(self):
        rtsp = ["-rtsp_transport", "tcp"] if self.url.lower().startswith("rtsp") else []
        return subprocess.Popen(["ffmpeg", "-loglevel", "error", *rtsp, "-i", self.url, "-an", "-c:v", "copy", "-f", "segment",
                                 "-segment_time", str(self.seg), "-segment_format", "mpegts", "-reset_timestamps", "1", "-strftime", "1",
                                 os.path.join(self.dir, "%s.ts")], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _run(self):
        while self.running:
            if self.proc is None or self.proc.poll() is not None:
                if self.proc is not None:
                    self.log("Clip-Aufnahme (ffmpeg) beendet - starte neu.")
                    time.sleep(10)
                self.proc = self._start()
            now = time.time()
            for f in glob.glob(os.path.join(self.dir, "*.ts")):               # alte Segmente wegraeumen
                try:
                    if now - os.path.getmtime(f) > self.keep:
                        os.remove(f)
                except OSError:
                    pass
            time.sleep(5)

    def make_clip(self, t0, t1, out):
        segs = []
        for f in glob.glob(os.path.join(self.dir, "*.ts")):
            try:
                s = int(os.path.basename(f)[:-3])
            except ValueError:
                continue
            if s + self.seg >= t0 and s <= t1:
                segs.append((s, f))
        if not segs:
            return False
        lst = out + ".txt"
        with open(lst, "w") as fh:
            for _, f in sorted(segs):
                fh.write(f"file '{f}'\n")
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", out], capture_output=True)
        try:
            os.remove(lst)
        except OSError:
            pass
        return r.returncode == 0 and os.path.exists(out)

    def close(self):
        self.running = False
        if self.proc:
            self.proc.terminate()
