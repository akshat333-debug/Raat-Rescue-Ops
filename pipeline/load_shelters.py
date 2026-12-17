"""One-off: write static shelter info (data/shelters_geo.csv) to s3://<bucket>/shelters.json.
Run before the daily shelters Lambda, which adds the latest night counts.
Usage: .venv/bin/python pipeline/load_shelters.py <DataBucketName>"""
import csv, json, os, sys

import boto3

ROOT = os.path.join(os.path.dirname(__file__), "..", "data")
FIELDS = ("name", "status", "type", "purpose", "district", "geo_source")


def main(bucket):
    shelters = {}
    for r in csv.DictReader(open(os.path.join(ROOT, "shelters_geo.csv"))):
        if r["lat"]:
            shelters[r["code"]] = {"shelter_id": r["code"], **{k: r[k] for k in FIELDS},
                                   "capacity": int(r["capacity"] or 0), "lat": float(r["lat"]), "lon": float(r["lon"])}
    boto3.client("s3", region_name="ap-southeast-2").put_object(
        Bucket=bucket, Key="shelters.json", Body=json.dumps(shelters).encode(), ContentType="application/json")
    print("wrote", len(shelters), "shelters to", bucket)


if __name__ == "__main__":
    main(sys.argv[1])
