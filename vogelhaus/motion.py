"""Bewegungsmelder: Hintergrundmodell (MOG2) auf verkleinertem Bild. Liefert den Anteil bewegter Bildflaeche (0..1)."""
import cv2


class MotionGate:
    def __init__(self, learn_frames=8):
        self.bg = cv2.createBackgroundSubtractorMOG2(history=150, varThreshold=28, detectShadows=False)
        self.k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        self.n = 0
        self.learn = learn_frames

    def update(self, bgr):
        h, w = bgr.shape[:2]
        small = cv2.GaussianBlur(cv2.resize(bgr, (320, max(1, int(320 * h / w))), interpolation=cv2.INTER_AREA), (5, 5), 0)
        mask = self.bg.apply(small)
        self.n += 1
        if self.n <= self.learn:                                   # Hintergrund erst einlernen
            return 0.0
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.k)
        return cv2.countNonZero(mask) / float(mask.size)
