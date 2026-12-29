"""Einfache Spurverfolgung ueber Bilder: Rahmen mit genuegend Ueberlappung (IoU) gehoeren zum selben Vogel. Pro Spur wird gesammelt, was fuer eine
Sichtung noetig ist (bester Ausschnitt, gemittelte Artwahrscheinlichkeiten, bester Merkmalsvektor)."""
import numpy as np


def iou(a, b):
    ix1, iy1, ix2, iy2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


class Track:
    _next = 1

    def __init__(self, bbox, score, t):
        self.id = Track._next
        Track._next += 1
        self.bbox, self.t_first, self.t_last = bbox, t, t
        self.n_det, self.det_max = 1, score
        self.n_cls, self.last_cls_t = 0, -1e9
        self.probs_sum, self.w_sum = None, 0.0
        self.best_q, self.best = -1.0, None             # best: dict(crop, bbox, det, embedding, outside, best_all)

    def hit(self, bbox, score, t):
        self.bbox, self.t_last = bbox, t
        self.n_det += 1
        self.det_max = max(self.det_max, score)

    def add_classification(self, r, crop, bbox, det_score):
        w = max(det_score, 0.05)
        self.probs_sum = r["probs"] * w if self.probs_sum is None else self.probs_sum + r["probs"] * w
        self.w_sum += w
        self.n_cls += 1
        area = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
        q = area * det_score
        if q > self.best_q:
            self.best_q = q
            self.best = {"crop": crop, "bbox": bbox, "det": det_score, "embedding": r["embedding"], "outside": r["best_all"] if r["outside_list"] else None}

    def mean_probs(self):
        return None if self.probs_sum is None else self.probs_sum / self.w_sum


class Tracker:
    def __init__(self, min_iou=0.2, ttl=4.0):
        self.tracks, self.min_iou, self.ttl = [], min_iou, ttl

    def update(self, dets, t):
        """dets = [{bbox, score}] -> Liste (Track, det) dieses Bildes."""
        out, used = [], set()
        for d in dets:
            best, bi = None, self.min_iou
            for tr in self.tracks:
                if id(tr) in used:
                    continue
                v = iou(tr.bbox, d["bbox"])
                if v >= bi:
                    best, bi = tr, v
            if best is None:
                best = Track(d["bbox"], d["score"], t)
                self.tracks.append(best)
            else:
                best.hit(d["bbox"], d["score"], t)
            used.add(id(best))
            out.append((best, d))
        return out

    def expired(self, t, force=False):
        gone = [tr for tr in self.tracks if force or t - tr.t_last > self.ttl]
        self.tracks = [tr for tr in self.tracks if tr not in gone]
        return gone
