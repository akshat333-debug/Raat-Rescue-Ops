"""Score an intake extractor against the hand labels (D-20, project.md section 6).

    python3 eval/score_intake.py dev baseline      # keyword rules (eval/baseline.py)
    python3 eval/score_intake.py dev llm           # the deployed extractor (Bedrock), needs AWS login
    python3 eval/score_intake.py test llm          # TEST: run once, on Day 4, and log the result

Input is the labelled transcript, so this measures extraction only, not Transcribe.
shortcut: no speech-to-text in the loop; add Transcribe on eval/audio if time allows and report both numbers.
"""
import csv, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIELDS = ("count", "gender", "age_group")
NEAR_M = 300


def _label(row, field):
    v = (row.get(field) or "").strip()
    if field == "count":
        return int(v) if v else None
    return None if v in ("", "unknown") else v


def score(labels, preds, geocode=None):
    """labels: rows of labels.csv. preds: {id: extractor output}; a missing id (the extractor failed) counts
    as wrong on every field. geocode(text) -> (lat, lon) or None. Returns {metric: (right, total)} plus
    flags_tp_fp_fn."""
    from backend.shared.rules import metres

    out = {f: [0, 0] for f in FIELDS + ("flags_exact", "landmark_300m")}
    tp = fp = fn = 0
    for row in labels:
        p = preds.get(row["id"])
        for f in FIELDS:
            out[f][1] += 1
            out[f][0] += p is not None and p.get(f) == _label(row, f)
        true = {x for x in (row.get("flags") or "").split(";") if x}
        got = set(p.get("flags") or []) if p is not None else set()
        tp, fp, fn = tp + len(true & got), fp + len(got - true), fn + len(true - got)
        out["flags_exact"][1] += 1
        out["flags_exact"][0] += p is not None and true == got
        if (row.get("landmark_lat") or "").strip():
            out["landmark_300m"][1] += 1
            hit = p is not None and p.get("landmark") and geocode and geocode(p["landmark"])
            out["landmark_300m"][0] += bool(hit) and metres(hit[0], hit[1], float(row["landmark_lat"]),
                                                            float(row["landmark_lon"])) <= NEAR_M
    res = {k: tuple(v) for k, v in out.items()}
    res["flags_tp_fp_fn"] = (tp, fp, fn)
    return res


def _extractor(name):
    if name == "baseline":
        from eval.baseline import extract
        return extract
    from backend.shared.extract import extract, make_model
    model = make_model()
    return lambda text: extract(text, model).model_dump()


def main(split, name):
    ids = set(json.load(open(os.path.join(HERE, "split.json")))[split])
    labels = [r for r in csv.DictReader(open(os.path.join(HERE, "labels.csv"))) if r["id"] in ids]
    run = _extractor(name)
    preds = {}
    for r in labels:
        try:
            preds[r["id"]] = run(r["transcript"])
        except Exception as e:  # a failed call is scored as wrong, not dropped
            print(f"{r['id']}: extractor failed: {e}", file=sys.stderr)
    import boto3
    from backend.shared.geo import geocode
    places = boto3.client("geo-places", region_name="ap-southeast-2")
    # same score floor as the live API (D-26)
    s = score(labels, preds, geocode=lambda t: (lambda g: g and g[:2])(geocode(places, t, min_score=0.85)))
    print(f"{split} / {name}: {len(labels)} notes")
    for k, (right, total) in s.items():
        if k != "flags_tp_fp_fn":
            print(f"  {k:14} {right}/{total}" + (f"  {right / total:.0%}" if total else ""))
    tp, fp, fn = s["flags_tp_fp_fn"]
    print(f"  flags          precision {tp}/{tp + fp}  recall {tp}/{tp + fn}")


if __name__ == "__main__":
    sys.path.insert(0, ROOT)
    if len(sys.argv) != 3 or sys.argv[1] not in ("dev", "test") or sys.argv[2] not in ("baseline", "llm"):
        sys.exit(__doc__)
    main(*sys.argv[1:])
