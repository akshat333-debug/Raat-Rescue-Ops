"""Daily cron: pull DUSIB's public occupancy index (one request) and update spare beds in shelters.json.
Static fields (name, purpose, coordinates) come from pipeline/load_shelters.py; contact details are never stored."""
import json
import os
import urllib.request
from datetime import datetime, timezone

import boto3

from shared.dusib import BASE, latest_nights, parse_index

UA = {"User-Agent": "Mozilla/5.0 (RaatRescueOps hackathon; 1 request/day)"}
S3 = boto3.client("s3")
KEY = "shelters.json"  # {shelter_id: {...}}, written by pipeline/load_shelters.py


def handler(event, context):
    with urllib.request.urlopen(urllib.request.Request(BASE, headers=UA), timeout=60) as r:
        status, page = r.status, r.read().decode("utf-8", errors="ignore")
    nights = latest_nights(parse_index(page))
    if not nights:  # layout change or empty page: keep yesterday's data rather than wiping it
        raise RuntimeError(f"DUSIB index parsed to 0 shelters (HTTP {status}, {len(page)} chars); shelters.json left unchanged")
    pulled = datetime.now(timezone.utc).isoformat()
    bucket = os.environ["DATA_BUCKET"]
    shelters = json.loads(S3.get_object(Bucket=bucket, Key=KEY)["Body"].read())
    updated = 0
    for code, n in nights.items():
        if f"{code:03d}" in shelters:  # only shelters we have locations for
            shelters[f"{code:03d}"].update(n, pulled_at=pulled)
            updated += 1
    S3.put_object(Bucket=bucket, Key=KEY, Body=json.dumps(shelters).encode(), ContentType="application/json")
    return {"updated": updated}
