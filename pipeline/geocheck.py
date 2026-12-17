"""Check shelter coordinates; fill missing or out-of-Delhi ones with Amazon Location geocoding.

Writes data/shelters_geo.csv with a geo_source column: dusib | location | none.
Usage: python3 pipeline/geocheck.py
"""
import csv, os
import boto3

ROOT = os.path.join(os.path.dirname(__file__), "..", "data")
DELHI = (28.40, 28.89, 76.83, 77.35)  # lat_min, lat_max, lon_min, lon_max (NCT of Delhi, loose)
places = boto3.client("geo-places", region_name="ap-southeast-2")


def in_delhi(lat, lon):
    return DELHI[0] <= lat <= DELHI[1] and DELHI[2] <= lon <= DELHI[3]


def geocode(name):
    r = places.geocode(QueryText=f"{name}, Delhi, India", Filter={"IncludeCountries": ["IND"]}, MaxResults=1)
    items = r.get("ResultItems", [])
    if items:
        lon, lat = items[0]["Position"]
        if in_delhi(lat, lon):
            return lat, lon
    return None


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
