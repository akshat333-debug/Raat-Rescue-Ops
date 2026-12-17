"""Check shelter coordinates; fill missing or out-of-Delhi ones with Amazon Location geocoding.

Writes data/shelters_geo.csv with a geo_source column: dusib | location | none.
Usage: python3 pipeline/geocheck.py
"""
import csv, os, sys
import boto3

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from shared.geo import geocode as _geocode, in_delhi  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..", "data")
places = boto3.client("geo-places", region_name="ap-southeast-2")


def geocode(name):
    found = _geocode(places, name)
    return found and found[:2]


def main():
    rows = list(csv.DictReader(open(os.path.join(ROOT, "shelters.csv"))))
    fixed = bad = swapped = 0
    for r in rows:
        # DUSIB pages are inconsistent: some have lat/lon reversed. Keep their value either way.
        if r["lat"] and r["lon"] and not in_delhi(float(r["lat"]), float(r["lon"])) \
                and in_delhi(float(r["lon"]), float(r["lat"])):
            r["lat"], r["lon"] = r["lon"], r["lat"]
            swapped += 1
        ok = r["lat"] and r["lon"] and in_delhi(float(r["lat"]), float(r["lon"]))
        r["geo_source"] = "dusib" if ok else "none"
        if not ok:
            g = geocode(r["name"])
            if g:
                r["lat"], r["lon"], r["geo_source"] = g[0], g[1], "location"
                fixed += 1
            else:
                bad += 1
    with open(os.path.join(ROOT, "shelters_geo.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} shelters | DUSIB coords ok {len(rows) - fixed - bad} (of which swapped back {swapped}) | filled by Location {fixed} | still missing {bad}")


if __name__ == "__main__":
    main()
