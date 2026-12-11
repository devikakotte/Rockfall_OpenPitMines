"""YOLO inference. Raises a clear error if weights are missing (never returns fake detections).
CLI: python predict.py --weights best.pt --source img_or_dir --out outdir --conf 0.25"""
import argparse, json
from pathlib import Path

class ModelUnavailable(RuntimeError): pass

def load_model(weights):
    p = Path(weights)
    if not p.is_file():
        raise ModelUnavailable(f"YOLO weights not found: {p}. Train the model (Colab notebook) and place best.pt there.")
    from ultralytics import YOLO
    return YOLO(str(p))

def detect(model, image, conf=0.25, imgsz=640):
    r = model.predict(image, conf=conf, imgsz=imgsz, verbose=False)[0]
    dets = [dict(class_id=int(b.cls), class_name=r.names[int(b.cls)], confidence=round(float(b.conf), 4),
                 bbox_xyxy=[round(float(v), 1) for v in b.xyxy[0]]) for b in r.boxes]
    counts = {n: sum(d["class_name"] == n for d in dets) for n in r.names.values()}
    avg = round(sum(d["confidence"] for d in dets)/len(dets), 4) if dets else None
    return dict(detections=dets, counts=counts, avg_confidence=avg, image_size=[r.orig_shape[1], r.orig_shape[0]]), r

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--weights", default="best.pt"); ap.add_argument("--source", required=True)
    ap.add_argument("--out", default="predictions"); ap.add_argument("--conf", type=float, default=0.25); a = ap.parse_args()
    m = load_model(a.weights); out = Path(a.out); out.mkdir(exist_ok=True, parents=True)
    src = Path(a.source); files = sorted(src.glob("*.jpg")) if src.is_dir() else [src]
    for f in files:
        res, r = detect(m, str(f), a.conf); r.save(filename=str(out/f.name))
        (out/(f.stem+".json")).write_text(json.dumps(res, indent=1)); print(f.name, res["counts"])
