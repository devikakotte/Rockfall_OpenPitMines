"""Train + evaluate YOLOv8. Run on a GPU machine (Colab). Usage: python train_yolo.py --data <dir with data.yaml> [--config train_config.yaml]"""
import argparse, json, yaml, torch
from pathlib import Path
from ultralytics import YOLO
ap = argparse.ArgumentParser(); ap.add_argument("--data", required=True); ap.add_argument("--config", default="ml/yolo/configs/train_config.yaml")
a = ap.parse_args()
cfg = yaml.safe_load(open(a.config)); data = Path(a.data).resolve()
yaml_path = data/"data.yaml"
y = yaml.safe_load(open(yaml_path)); y["path"] = str(data); abs_yaml = data/"data_abs.yaml"; yaml.safe_dump(y, open(abs_yaml, "w"))
print("CUDA available:", torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU ONLY")
model = YOLO(cfg.pop("model")); cfg.pop("data")
model.train(data=str(abs_yaml), device=0 if torch.cuda.is_available() else "cpu", **cfg)
best = Path(model.trainer.save_dir)/"weights"/"best.pt"
m = YOLO(str(best)); out = {}
for split in ("val", "test"):
    r = m.val(data=str(abs_yaml), split=split, plots=True, project="runs", name=f"eval_{split}")
    out[split] = dict(precision=float(r.box.mp), recall=float(r.box.mr), mAP50=float(r.box.map50), mAP50_95=float(r.box.map),
                      per_class={r.names[i]: dict(P=float(r.box.p[k]), R=float(r.box.r[k]), mAP50=float(r.box.ap50[k]), mAP50_95=float(r.box.ap[k]))
                                 for k, i in enumerate(r.box.ap_class_index)})
json.dump(out, open("yolo_eval_metrics.json", "w"), indent=2); print(json.dumps(out, indent=2)); print("best.pt:", best)
