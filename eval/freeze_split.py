"""Freeze the DEV/TEST split of eval/labels.csv once (D-20). Refuses to overwrite an existing split."""
import csv, json, os, random, sys

HERE = os.path.dirname(__file__)
OUT = os.path.join(HERE, "split.json")
N_DEV = 15

if os.path.exists(OUT):
    sys.exit(f"{OUT} exists; the split is frozen. Do not re-split.")
ids = [r["id"] for r in csv.DictReader(open(os.path.join(HERE, "labels.csv")))]
if len(ids) != len(set(ids)):
    sys.exit("duplicate ids in labels.csv")
if len(ids) < N_DEV + 10:
    sys.exit(f"only {len(ids)} labelled notes; record more before freezing (target about 40)")
random.Random(20261217).shuffle(ids)
json.dump({"seed": 20261217, "dev": sorted(ids[:N_DEV]), "test": sorted(ids[N_DEV:])}, open(OUT, "w"), indent=1)
print(f"frozen: {N_DEV} dev, {len(ids) - N_DEV} test -> {OUT}")
