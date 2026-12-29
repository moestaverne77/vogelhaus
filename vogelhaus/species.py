"""Artbestimmung + Merkmalsvektor: BirdTrace FastViT-MA36 (ONNX, 10.480 Arten, 384x384 RGB, Normalisierung im Modell eingebaut).

Das Modell wurde um einen zweiten Ausgang erweitert (models/birdtrace_emb.onnx): der 1216-dimensionale Merkmalsvektor direkt vor dem
Klassifikationskopf. Er wird pro Sichtung gespeichert (Grundlage der spaeteren Wiedererkennung einzelner Voegel).
Die Auswahl wird auf mitteleuropaeische Arten eingeschraenkt (models/species_de.json) - das hebt die Trefferquote deutlich; steht ausserhalb dieser
Liste eine andere Art klar vorne, wird sie trotzdem gemeldet (outside_list).
"""
import json
import cv2
import numpy as np
import onnxruntime as ort

SIZE = 384


def _softmax(x):
    e = np.exp(x - x.max())
    return e / e.sum()


class SpeciesClassifier:
    def __init__(self, model_path, classes_path, species_de_path, threads=3):
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        self.sess = ort.InferenceSession(model_path, so, providers=["CPUExecutionProvider"])
        self.names = [c["species_name"] for c in json.load(open(classes_path, encoding="utf-8"))]
        self.de = json.load(open(species_de_path, encoding="utf-8"))
        self.allowed = np.array([i for i, n in enumerate(self.names) if n in self.de], dtype=np.int64)

    @staticmethod
    def square_crop(bgr, bbox, pad=0.18, gray_fill=False):
        """Quadratischer Ausschnitt um den Rahmen (mit etwas Rand), fehlende Bereiche mit Randpixeln aufgefuellt."""
        h, w = bgr.shape[:2]
        x1, y1, x2, y2 = bbox
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        half = max(x2 - x1, y2 - y1) * (1 + pad) / 2
        half = max(half, 24)
        x0, y0, x3, y3 = int(cx - half), int(cy - half), int(cx + half), int(cy + half)
        pl, pt, pr, pb = max(0, -x0), max(0, -y0), max(0, x3 - w), max(0, y3 - h)
        crop = bgr[max(0, y0):min(h, y3), max(0, x0):min(w, x3)]
        if pl or pt or pr or pb:
            crop = (cv2.copyMakeBorder(crop, pt, pb, pl, pr, cv2.BORDER_CONSTANT, value=(127, 127, 127)) if gray_fill
                else cv2.copyMakeBorder(crop, pt, pb, pl, pr, cv2.BORDER_REFLECT_101))
        return crop

    def classify(self, crop_bgr, top=5):
        """-> dict: probs (Vektor ueber self.allowed), top (Liste {name, de, p} innerhalb der Liste), best_all (beste Art des ganzen Modells {name, p}), outside_list, embedding (float32, L2-normiert)."""
        rgb = cv2.cvtColor(cv2.resize(crop_bgr, (SIZE, SIZE), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
        x = (rgb.astype(np.float32) / 255.0).transpose(2, 0, 1)[None]
        logits, feat = self.sess.run(None, {"image": x})
        logits = logits[0]
        p_all = _softmax(logits)
        best_all = int(p_all.argmax())
        p_in = _softmax(logits[self.allowed])                                  # nur mitteleuropaeische Arten
        order = np.argsort(-p_in)[:top]
        tops = [{"name": self.names[self.allowed[i]], "de": self.de[self.names[self.allowed[i]]], "p": float(p_in[i])} for i in order]
        emb = feat[0].astype(np.float32)
        emb /= (np.linalg.norm(emb) or 1.0)
        outside = best_all not in set(self.allowed.tolist()) and float(p_all[best_all]) >= 0.5
        return {"top": tops, "best_all": {"name": self.names[best_all], "p": float(p_all[best_all])}, "outside_list": outside, "embedding": emb,
                "probs": p_in.astype(np.float32)}                                # Wahrscheinlichkeiten ueber ALLE erlaubten Arten (Reihenfolge = self.allowed) - zum Mitteln ueber mehrere Bilder
