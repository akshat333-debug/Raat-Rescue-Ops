"""One conditional S3 object per shelter serializes caretaker counts, holds and admissions."""
import json
import uuid
from datetime import datetime, timedelta, timezone
from time import time as clock

from botocore.exceptions import ClientError

from . import rules, store

IST = timezone(timedelta(hours=5, minutes=30))
HOLD_SECONDS = 3600


def _update(s3, bucket, sid, change):
    key = f"beds/{sid}.json"
    for _ in range(5):
        try:
            obj = s3.get_object(Bucket=bucket, Key=key)
            record, cond = json.loads(obj["Body"].read()), {"IfMatch": obj["ETag"]}
        except s3.exceptions.NoSuchKey:
            record, cond = {}, {"IfNoneMatch": "*"}
        record["holds"] = {k: v for k, v in record.get("holds", {}).items() if v["until"] > clock()}
        result = change(record)
        try:
            s3.put_object(Bucket=bucket, Key=key, Body=json.dumps(record).encode(), **cond)
            return result
        except ClientError as exc:
            if not store._precondition_failed(exc):
                raise
    raise store.Conflict(sid)


def available(shelter, record, day):
    s = shelter.copy()
    if record.get("night_date") == day.isoformat():
        s.update(spare_beds=record["spare_beds"], night_date=record["night_date"],
                 beds_from="shelter", beds_at=record["at"])
    count = rules.fresh_beds(s, day)
    if count is not None:
        held = sum(h["count"] for h in record.get("holds", {}).values() if h["until"] > clock())
        used = record.get("used", {}).get(s["night_date"], 0)
        count = max(0, count - held - used)
    s["spare_beds"] = count
    return s


def recount(s3, bucket, sid, rec):
    def change(record):
        record.update(rec, used={})
        held = sum(h["count"] for h in record["holds"].values())
        return {**rec, "spare_beds": max(0, rec["spare_beds"] - held)}
    return _update(s3, bucket, sid, change)


def reserve(s3, bucket, shelter, cid, count):
    sid = shelter["shelter_id"]

    def change(record):
        if cid in record["holds"]:
            raise store.Conflict("already held")
        s = available(shelter, record, datetime.now(IST).date())
        if s["spare_beds"] is None or s["spare_beds"] < count:
            raise store.InvalidTransition("Space unavailable. Refresh the count or find another shelter.")
        hold = {"id": uuid.uuid4().hex, "count": count, "until": int(clock()) + HOLD_SECONDS,
                "shelter_id": sid, "night_date": s["night_date"]}
        record["holds"][cid] = hold
        return hold
    return _update(s3, bucket, sid, change)


def finish(s3, bucket, cid, hold, delivered=False):
    def change(record):
        if record["holds"].get(cid, {}).get("id") != hold["id"]:
            return
        del record["holds"][cid]
        if delivered:
            day = datetime.now(IST).date().isoformat()
            night = day if record.get("night_date") == day else hold["night_date"]
            used = record.setdefault("used", {})
            record["used"] = {night: used.get(night, 0) + hold["count"]}
    _update(s3, bucket, hold["shelter_id"], change)
