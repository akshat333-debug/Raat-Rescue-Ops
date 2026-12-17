"""Backtest night-occupancy forecasts on real DUSIB data, respecting the reporting lag.

At the evening of night t we only know nights <= t-1 (reports for t-1 land on the
morning of t), and only for shelters that reported. Predict night t, score against
what DUSIB later published.

Split is frozen in data/split.json: tune on DEV nights only; TEST nights are touched
once, for the final number.

Usage: python3 pipeline/backtest.py data/history_2026-12-17.csv [--test]
"""
import csv, json, math, os, sys
from collections import defaultdict
from datetime import date, timedelta

ROOT = os.path.join(os.path.dirname(__file__), "..", "data")


def load(hist_path):
    caps, coords = {}, {}
    geo = os.path.join(ROOT, "shelters_geo.csv")
    for s in csv.DictReader(open(geo if os.path.exists(geo) else os.path.join(ROOT, "shelters.csv"))):
        if s["capacity"] and s["status"] == "Active":
            caps[s["code"]] = int(s["capacity"])
            if s["lat"] and s["lon"] and s.get("geo_source", "dusib") != "none":
                coords[s["code"]] = (float(s["lat"]), float(s["lon"]))
    nights = defaultdict(dict)  # code -> {date: count}
    for r in csv.DictReader(open(hist_path)):
        if r["night"] and r["code"] in caps:
            nights[r["code"]][date.fromisoformat(r["date"])] = int(r["night"])
    return caps, coords, nights


def known_before(series, t, window=None):
    """Reported nights strictly before t (what we'd have at the evening of t)."""
    past = sorted((d, v) for d, v in series.items() if d < t and (window is None or d >= t - timedelta(days=window)))
    return past


def last_value(series, t):
    p = known_before(series, t)
    return p[-1][1] if p else None


def mean7(series, t):
    p = known_before(series, t, window=7)
    return sum(v for _, v in p) / len(p) if p else last_value(series, t)


MODELS = {"last_reported": last_value, "mean_last_7": mean7}


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def evaluate(nights_to_score, caps, coords, nights, min_free=3):
    out = {}
    for name, f in MODELS.items():
        err, n = 0.0, 0
        for t in nights_to_score:
            for code, s in nights.items():
                if t in s:
                    p = f(s, t)
                    if p is not None:
                        err += abs(p - s[t])
                        n += 1
        out[name] = {"MAE_beds": round(err / max(n, 1), 2), "n": n}

    # Routing check: people turned away at overflowing shelters (real ones, that night).
    # "nearest": the closest other shelter (what a nearest-shelter app does).
    # model: the closest shelter predicted to have >= min_free free beds.
    # hit = that shelter really had >= 1 free bed that night.
    for name, f in [("nearest", None)] + list(MODELS.items()):
        hits = trips = 0
        dist = 0.0
        for t in nights_to_score:
            reported = {c for c, s in nights.items() if t in s and c in coords}
            origins = [c for c in reported if nights[c][t] > caps[c]]
            for o in origins:
                cands = sorted((km(coords[o], coords[c]), c) for c in reported if c != o)
                if f is not None:
                    cands = [(d, c) for d, c in cands
                             if (f(nights[c], t) is not None and caps[c] - f(nights[c], t) >= min_free)]
                if not cands:
                    continue
                d, pick = cands[0]
                trips += 1
                dist += d
                hits += nights[pick][t] < caps[pick]
        out.setdefault(name, {}).update({"route_hit_rate": round(hits / max(trips, 1), 3),
                                         "route_trips": trips, "avg_km": round(dist / max(trips, 1), 2)})
    return out


def main():
    hist = sys.argv[1]
    caps, coords, nights = load(hist)
    split_path = os.path.join(ROOT, "split.json")
    if not os.path.exists(split_path):
        all_days = sorted({d for s in nights.values() for d in s})
        first, last = all_days[0], all_days[-1]
        days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
        # first 7 nights = warm-up only; last 7 = frozen TEST; middle = DEV
        split = {"source": os.path.basename(hist), "warmup": [str(d) for d in days[:7]],
                 "dev": [str(d) for d in days[7:-7]], "test": [str(d) for d in days[-7:]]}
        json.dump(split, open(split_path, "w"), indent=1)
        print("froze split ->", split_path)
    split = json.load(open(split_path))
    which = "test" if "--test" in sys.argv else "dev"
    score_nights = [date.fromisoformat(d) for d in split[which]]
    print(f"{which.upper()} nights {split[which][0]}..{split[which][-1]} | shelters {len(nights)} | with coords {len(coords)}")
    for k, v in evaluate(score_nights, caps, coords, nights).items():
        print(f"  {k:15s} {v}")


if __name__ == "__main__":
    main()
