"""One-off: load static shelter info (data/shelters_geo.csv) into the Shelters DynamoDB table.
Usage: .venv/bin/python pipeline/load_shelters.py <SheltersTableName>"""
import csv, os, sys
from decimal import Decimal

import boto3

ROOT = os.path.join(os.path.dirname(__file__), "..", "data")
FIELDS = ("name", "status", "capacity", "type", "purpose", "district", "geo_source")


def main(table_name):
    table = boto3.resource("dynamodb", region_name="ap-southeast-2").Table(table_name)
    n = 0
    with table.batch_writer() as w:
        for r in csv.DictReader(open(os.path.join(ROOT, "shelters_geo.csv"))):
            if not r["lat"]:
                continue
            item = {"shelter_id": r["code"], **{k: r[k] for k in FIELDS},
                    "capacity": int(r["capacity"] or 0), "lat": Decimal(r["lat"]), "lon": Decimal(r["lon"])}
            w.put_item(Item=item)
            n += 1
    print("loaded", n, "shelters into", table_name)


if __name__ == "__main__":
    main(sys.argv[1])
