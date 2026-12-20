"""Enrichment, invoked async by the API after a case is created:
voice note -> Transcribe hi-IN -> LLM extraction (fields only) -> rules: priority, 112 banner, duplicate suggestions.
Every decision comes from shared/rules.py; the LLM only fills fields (D-18)."""
import io
import json
import os
import time
import urllib.request
import uuid

import boto3

from shared import extract, geo, rules, store

BUCKET = os.environ["DATA_BUCKET"]
S3 = boto3.client("s3")
TRANSCRIBE = boto3.client("transcribe")
REKOGNITION = boto3.client("rekognition")
PLACES = boto3.client("geo-places")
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


def blur_faces(key):
    """Blur every face Rekognition finds, overwriting the upload in place; returns how many.
    Runs before any screen may show the photo (the API hides it until `faces_blurred` is set)."""
    faces = REKOGNITION.detect_faces(Image={"S3Object": {"Bucket": BUCKET, "Name": key}})["FaceDetails"]
    if not faces:
        return 0
    from PIL import Image, ImageFilter  # in the AI layer; imported only when there is a face

    obj = S3.get_object(Bucket=BUCKET, Key=key)
    img = Image.open(io.BytesIO(obj["Body"].read()), formats=["JPEG", "PNG", "WEBP"])  # uploads allow these only
    fmt = img.format or "JPEG"
    img = img.convert("RGB")
    w, h = img.size
    for f in faces:
        b = f["BoundingBox"]
        pad_x, pad_y = b["Width"] * 0.2, b["Height"] * 0.2  # cover hair and chin too
        box = (max(0, int((b["Left"] - pad_x) * w)), max(0, int((b["Top"] - pad_y) * h)),
               min(w, int((b["Left"] + b["Width"] + pad_x) * w)), min(h, int((b["Top"] + b["Height"] + pad_y) * h)))
        if box[2] > box[0] and box[3] > box[1]:
            region = img.crop(box)
            img.paste(region.filter(ImageFilter.GaussianBlur(max(region.size) / 5)), box)
    out = io.BytesIO()
    img.save(out, fmt, quality=88)
    S3.put_object(Bucket=BUCKET, Key=key, Body=out.getvalue(), ContentType=obj.get("ContentType", "image/jpeg"))
    return len(faces)


def handler(event, context):
    global MODEL
    cid = event["case_id"]
    case = S.get_case(cid)
    if not case or case.get("intake_done"):
        return {"case_id": cid, "skipped": "missing or already processed"}
    if case["state"] in store.CLOSED:  # closed before enrichment ran: nothing left to decide
        return {"case_id": cid, "skipped": case["state"]}
    fields, text = {"intake_done": True, "intake_pending": False}, case.get("text", "")
    if case.get("photo_key"):
        try:
            fields["faces_blurred"] = blur_faces(case["photo_key"])
        except Exception as e:  # unchecked photo stays hidden: the API shows it only once faces_blurred is set
            print("face blur failed:", repr(e))
    if case.get("audio_key"):
        try:
            fields["transcript"] = transcribe(case["audio_key"])
            text = f"{text}\n{fields['transcript']}".strip()
        except Exception as e:
            print("transcription failed:", repr(e))
            fields["enrich_error"] = "Voice transcription unavailable"
    try:
        if text:
            MODEL = MODEL or extract.make_model()
            intake = extract.extract(text, MODEL).model_dump()
            if case.get("landmark"):  # the spotter's typed landmark already placed the case
                intake.pop("landmark")
            fields.update(intake)
    except Exception as e:  # keep going: rules still set a priority from what we have
        print("enrichment step failed:", repr(e))
        fields["enrich_error"] = str(e)[:200]
    if not (case.get("landmark") or fields.get("landmark")):  # GPS only: name the nearest street for the crew
        try:
            fields["near"] = geo.near(PLACES, case["lat"], case["lon"])
        except Exception as e:
            print("reverse geocode failed:", repr(e))
    flags = set(fields.get("flags", []))
    flags |= {g for g in ("elderly", "child") if fields.get("age_group") == g}
    fields["flags"] = sorted(flags)
    fields["min_temp_c"] = tonight_min_c(case["lat"], case["lon"])
    fields["priority"], fields["call_112"] = rules.priority(flags, fields["min_temp_c"])
    fields["duplicate_of"] = rules.duplicate_suggestions({**case, **fields}, S.list_open())
    try:
        S.enrich(cid, fields, actor="enricher")
    except store.InvalidTransition:  # withdrawn or cancelled while we worked: raising would make Lambda retry and pay again
        return {"case_id": cid, "skipped": "closed"}
    print(json.dumps({"operation": "intake_failed" if fields.get("enrich_error") else "intake_complete"}))
    return {"case_id": cid, "priority": fields["priority"], "duplicates": len(fields["duplicate_of"])}
