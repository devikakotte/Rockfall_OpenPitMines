"""Stage 1: read-only inspection of the three Roboflow YOLO datasets."""
import os, sys, json, hashlib, collections
from pathlib import Path
from PIL import Image
import imagehash, yaml

ROOT = Path(sys.argv[1])
OUT = Path(sys.argv[2])
DS = {"OpenPitMines": ROOT/"OpenPitMines"/"OpenPitMines",
      "RockfallDetection": ROOT/"RockfallDetection"/"RockfallDetection",
      "open-pit-rock-chunks": ROOT/"open-pit-rock-chunks"/"open-pit-rock-chunks"}
res = {}
allimgs = []
for name, base in DS.items():
    cfg = yaml.safe_load(open(next(base.glob("data.yaml"))))
    names = cfg["names"]
    r = {"names": names, "splits": {}, "corrupt": [], "malformed": 0, "polygon_rows": 0, "bbox_rows": 0,
         "non_txt_label_files": [], "extra_files": []}
    for f in base.iterdir():
        if f.is_file() and f.name not in ("data.yaml",): r["extra_files"].append(f.name)
    for sp in sorted(p.name for p in base.iterdir() if p.is_dir()):
        imgs = sorted((base/sp/"images").glob("*"))
        lbls = sorted((base/sp/"labels").glob("*"))
        cls = collections.Counter(); empty = 0; missing = 0; orphan = 0; boxes = 0
        lblset = {l.stem for l in lbls}; imgset = {i.stem for i in imgs}
        missing = len(imgset - lblset); orphan = len(lblset - imgset)
        sizes = collections.Counter(); areas = []
        for im in imgs:
            try:
                with Image.open(im) as I:
                    I.verify()
                with Image.open(im) as I:
                    sizes[I.size] += 1
                    ph = imagehash.phash(I)
                md5 = hashlib.md5(im.read_bytes()).hexdigest()
                allimgs.append((name, sp, im.name, md5, ph))
            except Exception as e:
                r["corrupt"].append(f"{im.name}: {e}")
        for l in lbls:
            if l.suffix != ".txt": r["non_txt_label_files"].append(l.name); continue
            rows = [x.split() for x in l.read_text().splitlines() if x.strip()]
            if not rows: empty += 1
            for p in rows:
                try:
                    c = int(p[0]); vals = list(map(float, p[1:]))
                except Exception:
                    r["malformed"] += 1; continue
                if len(vals) == 4: r["bbox_rows"] += 1; areas.append(vals[2]*vals[3])
                elif len(vals) >= 6 and len(vals) % 2 == 0: r["polygon_rows"] += 1
                else: r["malformed"] += 1; continue
                if c >= len(names): r["malformed"] += 1; continue
                cls[names[c]] += 1; boxes += 1
        r["splits"][sp] = {"images": len(imgs), "label_files": len(lbls), "empty_labels": empty,
                           "images_without_label": missing, "labels_without_image": orphan,
                           "instances": boxes, "class_counts": dict(cls),
                           "image_sizes": {f"{k[0]}x{k[1]}": v for k, v in sizes.most_common(4)},
                           "median_bbox_area_frac": (sorted(areas)[len(areas)//2] if areas else None)}
    res[name] = r
# duplicates
byhash = collections.defaultdict(list)
for t in allimgs: byhash[t[3]].append(t)
exact = [v for v in byhash.values() if len(v) > 1]
# Roboflow stem: <orig>_jpg.rf.<hash>.jpg -> source image id
def src(n):
    return n.split(".rf.")[0] if ".rf." in n else n
groups = collections.defaultdict(list)
for t in allimgs: groups[(t[0], src(t[2]))].append(t)
dup = {"exact_md5_groups": len(exact),
       "exact_md5_cross_dataset": sum(1 for g in exact if len({x[0] for x in g}) > 1),
       "exact_md5_cross_split": sum(1 for g in exact if len({(x[0], x[1]) for x in g}) > 1)}
srcstats = {}
for ds in DS:
    g = {k: v for k, v in groups.items() if k[0] == ds}
    multi = {k: v for k, v in g.items() if len(v) > 1}
    cross = {k: v for k, v in multi.items() if len({x[1] for x in v}) > 1}
    srcstats[ds] = {"unique_source_ids": len(g), "source_ids_with_>1_variant": len(multi),
                    "source_ids_spanning_multiple_splits": len(cross),
                    "max_variants_per_source": max((len(v) for v in g.values()), default=0)}
# perceptual near-duplicates across different source ids (hamming<=4)
items = [t for t in allimgs]
near = 0; near_cross_ds = 0; near_cross_split = 0; ex = []
import itertools
for i in range(len(items)):
    for j in range(i+1, len(items)):
        a, b = items[i], items[j]
        if (a[0], src(a[2])) == (b[0], src(b[2])): continue
        if a[4] - b[4] <= 4:
            near += 1
            if a[0] != b[0]: near_cross_ds += 1
            elif a[1] != b[1]: near_cross_split += 1
            if len(ex) < 6: ex.append((a[0], a[1], a[2][:40], b[0], b[1], b[2][:40], int(a[4]-b[4])))
dup.update({"perceptual_near_dup_pairs_diff_source(hamming<=4)": near,
            "of_which_cross_dataset": near_cross_ds, "of_which_cross_split_same_dataset": near_cross_split,
            "examples": ex, "per_dataset_source_stats": srcstats})
res["_duplicates"] = dup
json.dump(res, open(OUT, "w"), indent=2, default=str)
print(json.dumps(res, indent=2, default=str))
