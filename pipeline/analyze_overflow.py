"""Who overflows, and could the nearest shelter really absorb them? (warm-up + DEV nights only; TEST untouched)

Usage: python3 pipeline/analyze_overflow.py data/history_2026-12-17.csv
"""
import csv, json, math, os, sys
from collections import Counter, defaultdict
from datetime import date
from statistics import median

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


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))



SAME_SITE_KM = 0.15  # closer than this = same compound (e.g. sibling tents)


def main():
    meta = {r["code"]: r for r in csv.DictReader(open(os.path.join(ROOT, "shelters_geo.csv")))}
    split = json.load(open(os.path.join(ROOT, "split.json")))
    caps, coords, nights = load(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, split["source"]))
    days = [date.fromisoformat(d) for d in split["warmup"] + split["dev"]]

    cases = []
    for t in days:
        rep = {c for c, s in nights.items() if t in s and c in coords}
        for o in rep:
            excess = nights[o][t] - caps[o]
            if excess <= 0:
                continue
            others = sorted((km(coords[o], coords[c]), c) for c in rep if c != o)
            d, n = others[0]
            free_n = caps[n] - nights[n][t]
            # nearest shelter (any distance) that could absorb ALL the excess, same purpose
            same_p = [(dd, c) for dd, c in others
                      if meta[c]["purpose"] == meta[o]["purpose"] and caps[c] - nights[c][t] >= excess]
            cases.append({
                "night": t, "code": o, "name": meta[o]["name"][:45], "purpose": meta[o]["purpose"],
                "geo": meta[o]["geo_source"], "excess": excess,
                "nearest_km": round(d, 2), "nearest_same_site": d < SAME_SITE_KM,
                "nearest_geo": meta[n]["geo_source"], "nearest_free": free_n,
                "nearest_absorbs": free_n >= excess, "nearest_same_purpose": meta[n]["purpose"] == meta[o]["purpose"],
                "absorb_same_purpose_km": round(same_p[0][0], 2) if same_p else None,
            })

    n = len(cases)
    print(f"overflow cases (warm-up+DEV nights): {n}, distinct shelters: {len({c['code'] for c in cases})}")
    print("by shelter:", Counter(f"{c['code']} {c['name']}" for c in cases).most_common(8))
    print("purposes:", Counter(c["purpose"] for c in cases))
    print("excess people per case: total", sum(c["excess"] for c in cases),
          "| max", max(c["excess"] for c in cases))
    def share(k): return f"{sum(1 for c in cases if c[k])}/{n}"
    print("nearest is same compound (<150 m):", share("nearest_same_site"))
    print("nearest could absorb ALL excess:", share("nearest_absorbs"))
    print("nearest has same purpose:", share("nearest_same_purpose"))
    print("origin coords geocoded (less reliable):", sum(1 for c in cases if c["geo"] == "location"), "/", n,
          "| nearest geocoded:", sum(1 for c in cases if c["nearest_geo"] == "location"), "/", n)
    hard = [c for c in cases if not (c["nearest_absorbs"] and c["nearest_same_purpose"])]
    print(f"\nHARD cases (nearest can't take everyone, or wrong purpose): {len(hard)}/{n}")
    for c in hard[:12]:
        print(f"  {c['night']} {c['code']} {c['name']:45s} {c['purpose']:12s} excess {c['excess']:3d} | nearest {c['nearest_km']} km "
              f"free {c['nearest_free']} same-purpose {c['nearest_same_purpose']} | absorbing same-purpose shelter at {c['absorb_same_purpose_km']} km")

    # citywide picture per night: excess people vs spare beds, all and by purpose
    print("\nper night: excess people | spare beds (reporting shelters) | non-reporting shelters")
    spare, reporting = [], []
    for t in days:
        rep = [c for c, s in nights.items() if t in s]
        ex = sum(max(0, nights[c][t] - caps[c]) for c in rep)
        sp = sum(max(0, caps[c] - nights[c][t]) for c in rep)
        spare.append(sp)
        reporting.append(len(rep))
        print(f"  {t}: {ex:4d} | {sp:5d} | {len(caps) - len(rep)}")
    print(f"{len(days)} nights, {min(reporting)}-{max(reporting)} reporting shelters, median spare beds: {median(spare)}")
    print("\npurposes citywide:", Counter(m["purpose"] for m in meta.values()))


if __name__ == "__main__":
    main()
