"""Enrichment, invoked async by the API after a case is created:
voice note -> Transcribe hi-IN -> LLM extraction (fields only) -> rules: priority, 112 banner, duplicate suggestions.
Every decision comes from shared/rules.py; the LLM only fills fields (D-18)."""
import json
import os
import time
import urllib.request
import uuid

import boto3

from shared import extract, rules, store

BUCKET = os.environ["DATA_BUCKET"]
S3 = boto3.client("s3")
TRANSCRIBE = boto3.client("transcribe")
S = store.CaseStore(S3, BUCKET)
MODEL = None  # built on first use (cold start stays fast for cases with no text)
METEO = ("https://api.open-meteo.com/v1/forecast?latitude={lat:.3f}&longitude={lon:.3f}"
         "&hourly=temperature_2m&timezone=Asia%2FKolkata&forecast_hours=12")


def tonight_min_c(lat, lon):
    """Lowest forecast temperature over the next 12 hours (Open-Meteo), or None if unavailable."""
    try:
        with urllib.request.urlopen(METEO.format(lat=lat, lon=lon), timeout=8) as r:
            temps = [t for t in json.load(r)["hourly"]["temperature_2m"] if t is not None]
        return min(temps) if temps else None
    except Exception as e:  # a missing forecast must not block the case; priority falls back to flags
        print("open-meteo failed:", e)
        return None


def transcribe(key, wait_s=100):
    job = f"rro-{uuid.uuid4().hex}"
    TRANSCRIBE.start_transcription_job(TranscriptionJobName=job, LanguageCode="hi-IN",
                                       Media={"MediaFileUri": f"s3://{BUCKET}/{key}"},
                                       OutputBucketName=BUCKET, OutputKey=f"transcripts/{job}.json")
    deadline = time.time() + wait_s
    while time.time() < deadline:
        status = TRANSCRIBE.get_transcription_job(TranscriptionJobName=job)["TranscriptionJob"]["TranscriptionJobStatus"]
        if status == "COMPLETED":
            out = json.loads(S3.get_object(Bucket=BUCKET, Key=f"transcripts/{job}.json")["Body"].read())
            return out["results"]["transcripts"][0]["transcript"]
        if status == "FAILED":
            raise RuntimeError(f"transcription {job} failed")
        time.sleep(3)
    raise TimeoutError(f"transcription {job} still running after {wait_s}s")


def handler(event, context):
    global MODEL
    cid = event["case_id"]
    case = S.get_case(cid)
    fields, text = {}, case.get("text", "")
    try:
        if case.get("audio_key"):
            fields["transcript"] = transcribe(case["audio_key"])
            text = f"{text}\n{fields['transcript']}".strip()
        if text:
            MODEL = MODEL or extract.make_model()
            intake = extract.extract(text, MODEL).model_dump()
            if case.get("landmark"):  # the spotter's typed landmark already placed the case
                intake.pop("landmark")
            fields.update(intake)
    except Exception as e:  # keep going: rules still set a priority from what we have
        print("enrichment step failed:", repr(e))
        fields["enrich_error"] = str(e)[:200]
    flags = set(fields.get("flags", []))
    flags |= {g for g in ("elderly", "child") if fields.get("age_group") == g}
    fields["flags"] = sorted(flags)
    fields["min_temp_c"] = tonight_min_c(case["lat"], case["lon"])
    fields["priority"], fields["call_112"] = rules.priority(flags, fields["min_temp_c"])
    fields["duplicate_of"] = rules.duplicate_suggestions({**case, **fields}, S.list_open())
    S.enrich(cid, fields, actor="enricher")
    return {"case_id": cid, "priority": fields["priority"], "duplicates": len(fields["duplicate_of"])}
