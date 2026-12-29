#!/usr/bin/env python3
"""Laedt die beiden Modelle in models/ und bereitet sie vor (einmalig; install.sh ruft das auf):

  1. YOLOX-nano (Vogel-Detektor)        Apache-2.0, Megvii   https://github.com/Megvii-BaseDetection/YOLOX
  2. BirdTrace FastViT-MA36 (10.480 Arten)   CC BY-NC 4.0 = NUR NICHT-KOMMERZIELL   https://huggingface.co/warden123/BirdTrace-FastViT-MA36-10K
     Das Original-ONNX wird um einen zweiten Ausgang ergaenzt (Merkmalsvektor vor dem Klassifikationskopf, 1216 Werte) - Grundlage fuer die
     Wiedererkennung einzelner Voegel. Die Pruefsummen der Originaldateien werden gegen die Liste des Autors geprueft.

Die Modelle liegen bewusst NICHT in diesem Repository (Groesse, Lizenzen). Aufruf:  venv/bin/python scripts/get_models.py
"""
import hashlib
import os
import sys
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.environ.get("VOGELHAUS_MODELS") or os.path.join(BASE, "models")
HF = "https://huggingface.co/warden123/BirdTrace-FastViT-MA36-10K/resolve/main/"
YOLOX = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx"


def fetch(url, dest, expect_sha=None, what=""):
    print(f"Lade {what or os.path.basename(dest)} ...", flush=True)
    tmp = dest + ".part"
    h = hashlib.sha256()
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "vogelhaus-get-models"}), timeout=60) as r, open(tmp, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b); h.update(b)
    if expect_sha and h.hexdigest() != expect_sha:
        os.remove(tmp)
        sys.exit(f"Pruefsumme von {os.path.basename(dest)} stimmt nicht (erwartet {expect_sha[:12]}..., erhalten {h.hexdigest()[:12]}...) - Abbruch.")
    os.replace(tmp, dest)


def add_embedding_output(src, dst):
    """Gibt den Merkmalsvektor (Eingang des letzten Gemm-Knotens) zusaetzlich als zweiten Modellausgang aus."""
    import onnx
    from onnx import TensorProto, helper
    m = onnx.load(src)
    last = m.graph.node[-1]
    if last.op_type != "Gemm":
        sys.exit("Unerwarteter Aufbau des BirdTrace-Modells (letzter Knoten ist kein Gemm) - bitte Issue melden.")
    feat = last.input[0]
    if len(m.graph.output) < 2:
        m.graph.output.append(helper.make_tensor_value_info(feat, TensorProto.FLOAT, [1, None]))
    onnx.save(m, dst)
    print(f"  zweiter Ausgang '{feat}' hinzugefuegt (Merkmalsvektor)")


def main():
    os.makedirs(MODELS, exist_ok=True)
    y = os.path.join(MODELS, "yolox_nano.onnx")
    if not os.path.exists(y):
        fetch(YOLOX, y, what="YOLOX-nano (3,6 MB)")
    b = os.path.join(MODELS, "birdtrace_emb.onnx")
    if os.path.exists(b):
        print("BirdTrace ist schon vorhanden.")
    else:
        sums = {}
        with urllib.request.urlopen(HF + "SHA256SUMS", timeout=60) as r:
            for line in r.read().decode().splitlines():
                if line.strip():
                    sha, name = line.split(None, 1)
                    sums[name.strip().lstrip("*")] = sha
        fetch(HF + "classes.json", os.path.join(MODELS, "birdtrace_classes.json"), sums.get("classes.json"), "BirdTrace Klassenliste")
        fetch(HF + "THIRD_PARTY_NOTICES.txt", os.path.join(MODELS, "birdtrace_THIRD_PARTY_NOTICES.txt"), sums.get("THIRD_PARTY_NOTICES.txt"), "Lizenzhinweise")
        raw = os.path.join(MODELS, "birdtrace_original.onnx")
        fetch(HF + "model.onnx", raw, sums.get("model.onnx"), "BirdTrace-Modell (212 MB)")
        add_embedding_output(raw, b)
        os.remove(raw)
    print("Fertig. Hinweis: BirdTrace steht unter CC BY-NC 4.0 (nur nicht-kommerzielle Nutzung), siehe models/birdtrace_THIRD_PARTY_NOTICES.txt.")


if __name__ == "__main__":
    main()
