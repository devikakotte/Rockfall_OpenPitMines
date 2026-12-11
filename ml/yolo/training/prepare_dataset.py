"""Stage 2: build processed YOLO dataset (copies only; raw files untouched).
Unified classes: 0 crack, 1 loose_rock, 2 rockfall.
  OpenPitMines  crack   -> 0 crack
  OpenPitMines  debris- -> 1 loose_rock   (debris/talus AREA boxes; approximate semantic match, documented)
  RockfallDetection rockfall -> 2 rockfall (mostly individual boulders in rockfall/landslide scenes)
  RockfallDetection normal   -> dropped (5 boxes, not a usable negative class)
  open-pit-rock-chunks       -> excluded (different domain)
Split is grouped by Roboflow source id (augmented copies stay together) and near-duplicate images are grouped too.
"""
import json, random, shutil, collections, hashlib, sys
from pathlib import Path
from PIL import Image
import imagehash

SEED = 42
RAW = Path("datasets/raw/datasets"); OUT = Path("datasets/processed/rockfall_yolo")
CLASSES = ["crack", "loose_rock", "rockfall"]
MAP = {("OpenPitMines", 0): 0, ("OpenPitMines", 1): 1, ("RockfallDetection", 1): 2}
SRC = {"OpenPitMines": RAW/"OpenPitMines/OpenPitMines", "RockfallDetection": RAW/"RockfallDetection/RockfallDetection"}
if OUT.exists(): sys.exit(f"{OUT} exists - refusing to overwrite. Delete it manually to rebuild.")

items = []  # dict per image
log = collections.Counter()
for ds, base in SRC.items():
    for sp in [p.name for p in base.iterdir() if p.is_dir()]:
        for im in sorted((base/sp/"images").glob("*.jpg")):
            rows = []
            for l in (base/sp/"labels"/(im.stem+".txt")).read_text().splitlines():
                q = l.split()
                if len(q) != 5: continue
                k = (ds, int(q[0]))
                if k in MAP: rows.append(f"{MAP[k]} {' '.join(q[1:])}")
                else: log[f"dropped_box_{ds}_cls{q[0]}"] += 1
            if not rows:
                log[f"excluded_image_no_valid_boxes_{ds}"] += 1; continue
            src = im.name.split(".rf.")[0] if ds == "OpenPitMines" else im.name
            with Image.open(im) as I: ph = imagehash.phash(I)
            items.append(dict(ds=ds, orig_split=sp, path=im, name=im.name, rows=rows, group=f"{ds}:{src}", ph=ph,
                              classes={int(r.split()[0]) for r in rows}))
# merge near-duplicate groups (pHash hamming <= 4) via union-find
parent = {}
def find(x):
    parent.setdefault(x, x)
    while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
    return x
for i in range(len(items)):
    find(items[i]["group"])
    for j in range(i+1, len(items)):
        if items[i]["ph"] - items[j]["ph"] <= 4: parent[find(items[i]["group"])] = find(items[j]["group"])
groups = collections.defaultdict(list)
for it in items: groups[find(it["group"])].append(it)
# stratify groups by (dataset, has_crack)
random.seed(SEED)
strata = collections.defaultdict(list)
for g, its in groups.items():
    ds = its[0]["ds"]; crack = any(0 in i["classes"] for i in its)
    strata[(ds, crack)].append(g)
assign = {}
for key, gl in sorted(strata.items()):
    random.shuffle(gl); n = len(gl)
    nv = max(1, round(.15*n)) if n >= 3 else 0; nt = max(1, round(.15*n)) if n >= 3 else 0
    for k, g in enumerate(gl):
        assign[g] = "val" if k < nv else "test" if k < nv+nt else "train"
for sp in ("train", "val", "test"):
    (OUT/"images"/sp).mkdir(parents=True); (OUT/"labels"/sp).mkdir(parents=True)
manifest = []
for g, its in groups.items():
    sp = assign[g]
    for it in its:
        new = f"{it['ds'][:3].lower()}_{hashlib.md5(it['name'].encode()).hexdigest()[:8]}_{it['name'][:40]}"
        new = Path(new).stem.replace(".", "_") + ".jpg"
        shutil.copy2(it["path"], OUT/"images"/sp/new)
        (OUT/"labels"/sp/(Path(new).stem+".txt")).write_text("\n".join(it["rows"])+"\n")
        manifest.append(dict(file=new, split=sp, dataset=it["ds"], source_group=g, orig_split=it["orig_split"]))
(OUT/"data.yaml").write_text("path: .\ntrain: images/train\nval: images/val\ntest: images/test\nnc: 3\nnames:\n  0: crack\n  1: loose_rock\n  2: rockfall\n")
# stats
st = {}
for sp in ("train", "val", "test"):
    c = collections.Counter(); ims = collections.Counter()
    for f in (OUT/"labels"/sp).glob("*.txt"):
        for l in f.read_text().split("\n"):
            if l.strip(): c[CLASSES[int(l.split()[0])]] += 1
        ims[next(m["dataset"] for m in manifest if Path(m["file"]).stem == f.stem)] += 1
    st[sp] = dict(images=sum(ims.values()), by_dataset=dict(ims), instances=dict(c))
# leakage check
gs = collections.defaultdict(set)
for m in manifest: gs[m["source_group"]].add(m["split"])
leak = [g for g, s in gs.items() if len(s) > 1]
res = dict(seed=SEED, classes=CLASSES, filters=dict(log), splits=st, leaking_groups=len(leak), n_groups=len(groups))
json.dump(manifest, open(OUT/"manifest.json", "w"), indent=1); json.dump(res, open("reports/yolo_dataset_prep.json", "w"), indent=2)
print(json.dumps(res, indent=2))
