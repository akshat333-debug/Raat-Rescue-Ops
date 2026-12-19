"""Daily caps on routes that start paid AWS calls (Bedrock, Transcribe, Location, Polly).

API Gateway throttles cap the rate; this caps the total per day, so a bot running all day on the
public routes or the shared demo logins cannot spend the $20 budget. One S3 object per name and
day (IST), bumped with a conditional write like the case store (D-25).
"""
import json
from datetime import datetime, timedelta, timezone

from botocore.exceptions import ClientError

IST = timezone(timedelta(hours=5, minutes=30))
LIMITS = {"public_report": 200, "uploads": 400, "places": 1000, "staff_paid": 1000, "agent": 150, "morning_report": 30}


def spend(s3, bucket, name, tries=5, limit=None):
    """Count one call against today's limit for `name` (LIMITS, or `limit`). False once the limit is used up."""
    key = f"quota/{name}-{datetime.now(IST).date().isoformat()}.json"
    for _ in range(tries):
        try:
            obj = s3.get_object(Bucket=bucket, Key=key)
            n, cond = json.loads(obj["Body"].read())["n"], {"IfMatch": obj["ETag"]}
        except ClientError as e:
            if e.response["Error"]["Code"] not in ("NoSuchKey", "404"):
                raise
            n, cond = 0, {"IfNoneMatch": "*"}
        if n >= (limit or LIMITS[name]):
            return False
        try:
            s3.put_object(Bucket=bucket, Key=key, Body=json.dumps({"n": n + 1}).encode(), **cond)
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] not in ("PreconditionFailed", "412", "ConditionalRequestConflict"):
                raise
    return False  # still racing after retries: refuse rather than overspend
