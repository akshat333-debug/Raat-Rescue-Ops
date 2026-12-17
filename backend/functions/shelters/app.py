"""Daily cron: pull DUSIB's public occupancy index (one request) and update spare beds in the Shelters table.
Static fields (name, purpose, coordinates) come from pipeline/load_shelters.py; contact details are never stored."""
import os
import urllib.request
from datetime import datetime, timezone

import boto3

from shared.dusib import BASE, latest_nights, parse_index

UA = {"User-Agent": "Mozilla/5.0 (RaatRescueOps hackathon; 1 request/day)"}
TABLE = boto3.resource("dynamodb").Table(os.environ["SHELTERS_TABLE"])


def handler(event, context):
    with urllib.request.urlopen(urllib.request.Request(BASE, headers=UA), timeout=60) as r:
        page = r.read().decode("utf-8", errors="ignore")
    nights = latest_nights(parse_index(page))
    if not nights:  # layout change or empty page: keep yesterday's data rather than wiping it
        raise RuntimeError("DUSIB index parsed to 0 shelters; table left unchanged")
    pulled = datetime.now(timezone.utc).isoformat()
    for code, n in nights.items():
        TABLE.update_item(
            Key={"shelter_id": f"{code:03d}"},
            UpdateExpression="SET night_date=:d, night_count=:c, spare_beds=:s, reported_at=:r, pulled_at=:p",
            ExpressionAttributeValues={":d": n["night_date"], ":c": n["night_count"], ":s": n["spare_beds"],
                                       ":r": n["reported_at"], ":p": pulled})
    return {"updated": len(nights)}
