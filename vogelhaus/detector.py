"""Vogel-Detektor: YOLOX-nano (ONNX, COCO) - findet "bird" (Klasse 14) im Bild und liefert Rahmen in Bildkoordinaten.

YOLOX erwartet BGR, 0..255 (keine Normalisierung), 416x416 mit grauem Rand (114); die Ausgabe [1, 3549, 85] sind rohe Vorhersagen
(cx, cy, w, h relativ zum Gitter, objectness, 80 Klassen) und muessen mit Gitter/Schrittweite (8, 16, 32) dekodiert werden.
"""
import cv2
import numpy as np
import onnxruntime as ort

COCO_BIRD = 14
INPUT = 416
STRIDES = (8, 16, 32)


def _grids():
    gs, ss = [], []
    for s in STRIDES:
        n = INPUT // s
        yv, xv = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
        gs.append(np.stack((xv, yv), 2).reshape(-1, 2))
        ss.append(np.full((n * n, 1), s))
    return np.concatenate(gs).astype(np.float32), np.concatenate(ss).astype(np.float32)


class BirdDetector:
    def __init__(self, model_path, threads=2, score_thr=0.35, nms_thr=0.45):
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        self.sess = ort.InferenceSession(model_path, so, providers=["CPUExecutionProvider"])
        self.inp = self.sess.get_inputs()[0].name
        self.grids, self.strides = _grids()
        self.score_thr, self.nms_thr = score_thr, nms_thr

    def detect(self, bgr):
        """-> Liste {bbox: (x1,y1,x2,y2) in Bildpixeln, score} der Voegel, beste zuerst."""
        h, w = bgr.shape[:2]
        r = min(INPUT / h, INPUT / w)
        nh, nw = int(round(h * r)), int(round(w * r))
        canvas = np.full((INPUT, INPUT, 3), 114, np.uint8)
        canvas[:nh, :nw] = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
        x = canvas.transpose(2, 0, 1)[None].astype(np.float32)
        out = self.sess.run(None, {self.inp: x})[0][0]
        xy = (out[:, :2] + self.grids) * self.strides
        wh = np.exp(out[:, 2:4]) * self.strides
        scores = out[:, 4] * out[:, 5 + COCO_BIRD]
        keep = scores >= self.score_thr
        if not keep.any():
            return []
        xy, wh, sc = xy[keep], wh[keep], scores[keep]
        boxes = np.concatenate([xy - wh / 2, wh], 1) / r                       # x, y, w, h im Originalbild
        idx = cv2.dnn.NMSBoxes(boxes.tolist(), sc.tolist(), self.score_thr, self.nms_thr)
        res = []
        for i in np.array(idx).reshape(-1):
            x0, y0, bw, bh = boxes[i]
            res.append({"bbox": (max(0, int(x0)), max(0, int(y0)), min(w, int(x0 + bw)), min(h, int(y0 + bh))), "score": float(sc[i])})
        return sorted(res, key=lambda d: -d["score"])
