"""HTTP API for cases. Routes:
POST /cases                      create (spotter report)
GET  /cases                      open cases
GET  /cases/{id}                 one case + history
POST /cases/{id}/claim           {"crew_id"}
POST /cases/{id}/transition      {"to", "reason"?}
GET  /shelters                   all shelters with latest reported spare beds
POST /uploads                    {"kind": photo|audio, "content_type"} -> presigned S3 POST for the browser
POST /cases/{id}/destination     pick shelter + backup by rules on real road times; saved on the case
POST /crews/{crew}/route         {"lat", "lon", "seats"} -> pickup order for this van's claimed cases
"""
import json
import os
import re
import uuid

import boto3

from datetime import datetime, timedelta, timezone

from shared import geo, roads, rules, store

BUCKET = os.environ["DATA_BUCKET"]
S3 = boto3.client("s3")
S = store.CaseStore(S3, BUCKET)
PLACES = boto3.client("geo-places")
LAMBDA = boto3.client("lambda")
ROUTES = boto3.client("geo-routes")
NEAREST = 8  # shelters sent to the route matrix after a straight-line pre-filter
IST = timezone(timedelta(hours=5, minutes=30))
UPLOAD_TYPES = {
    "photo": {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"},
    "audio": {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/mpeg": "mp3", "audio/wav": "wav"},
}
MAX_UPLOAD = 10 * 1024 * 1024
KEY_RE = re.compile(r"^uploads/(photo|audio)/[0-9a-f]{32}\.[a-z0-9]{3,4}$")
MAX_TEXT = 1000


def _resp(code, body):
    return {"statusCode": code, "headers": {"content-type": "application/json"},
            "body": json.dumps(body, default=str)}


def _actor(event, body):
    # shortcut: actor comes from the request until Cognito is wired (tasklist Day 2); then use JWT claims
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    return claims.get("cognito:username") or str(body.get("actor", "anonymous"))[:64]


def _report(body):
    text = body.get("text", "")
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise ValueError(f"text must be a string up to {MAX_TEXT} chars")
    lat, lon = body.get("lat"), body.get("lon")
    if lat is None and lon is None:  # no GPS: place the case from a typed landmark
        landmark = body.get("landmark")
        if not isinstance(landmark, str) or not landmark.strip() or len(landmark) > 200:
            raise ValueError("send lat and lon, or a landmark (up to 200 chars)")
        found = geo.geocode(PLACES, landmark.strip(), min_score=0.85)
        if not found:
            raise ValueError("could not find that landmark in Delhi; add more detail")
        return {"lat": found[0], "lon": found[1], "text": text, "landmark": landmark.strip(),
                "landmark_match": found[2], "location_source": "landmark"}
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (lat, lon)):
        raise ValueError("lat and lon must be numbers")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("lat/lon out of range")
    return {"lat": float(lat), "lon": float(lon), "text": text, "location_source": "gps"}


def _upload(body):
    kind, ctype = body.get("kind"), body.get("content_type")
    ext = UPLOAD_TYPES.get(kind, {}).get(ctype)
    if not ext:
        raise ValueError("kind must be photo or audio with a supported content_type")
    key = f"uploads/{kind}/{uuid.uuid4().hex}.{ext}"
    post = S3.generate_presigned_post(BUCKET, key, Fields={"Content-Type": ctype}, ExpiresIn=300,
                                      Conditions=[{"Content-Type": ctype}, ["content-length-range", 1, MAX_UPLOAD]])
    return {"key": key, **post}


def _media(body):
    """photo_key / audio_key from an earlier POST /uploads; must exist in our bucket."""
    out = {}
    for field, kind in (("photo_key", "photo"), ("audio_key", "audio")):
        key = body.get(field)
        if key is None:
            continue
        m = isinstance(key, str) and KEY_RE.match(key)
        if not m or m.group(1) != kind:
            raise ValueError(f"bad {field}")
        try:
            S3.head_object(Bucket=BUCKET, Key=key)
        except S3.exceptions.ClientError:
            raise ValueError(f"{field} not uploaded")
        out[field] = key
    return out


def _with_urls(case):
    if case.get("photo_key"):  # short-lived link; the bucket stays private
        case["photo_url"] = S3.generate_presigned_url("get_object", Params={"Bucket": BUCKET, "Key": case["photo_key"]},
                                                      ExpiresIn=3600)
    return case


def _shelters():
    return list(json.loads(S3.get_object(Bucket=BUCKET, Key="shelters.json")["Body"].read()).values())


def _destination(cid, actor):
    case = S.get_case(cid)
    if case is None:
        return None
    purposes = {p for tier in rules.suitable_purposes(case) for p in tier}
    near = sorted((s for s in _shelters() if s.get("purpose") in purposes),
                  key=lambda s: rules.metres(case["lat"], case["lon"], s["lat"], s["lon"]))[:NEAREST]
    if not near:
        raise ValueError("no suitable shelter found")
    mins = roads.minutes_matrix(ROUTES, [(case["lat"], case["lon"])], [(s["lat"], s["lon"]) for s in near])[0]
    road = {s["shelter_id"]: m for s, m in zip(near, mins)}
    today = datetime.now(IST).date().isoformat()
    primary, backup = rules.pick_destination(case, near, road, today=today)
    pick = lambda sid: sid and {**{k: v for k, v in next(s for s in near if s["shelter_id"] == sid).items()
                                    if k in ("shelter_id", "name", "purpose", "spare_beds", "night_date", "lat", "lon")},
                                "road_minutes": road[sid]}
    S.enrich(cid, {"destination": pick(primary), "backup": pick(backup)}, actor=actor)
    return {"destination": pick(primary), "backup": pick(backup)}


def _route(crew, body):
    lat, lon, seats = body.get("lat"), body.get("lon"), body.get("seats", 6)
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (lat, lon, seats)) or seats < 1:
        raise ValueError("lat, lon and seats (>= 1) must be numbers")
    mine = [c for c in S.list_open() if c.get("crew_id") == crew and c["state"] in ("claimed", "en_route")]
    if not mine:
        return {"order": [], "left_for_another_van": [], "minutes": 0}
    pts = [(lat, lon)] + [(c["lat"], c["lon"]) for c in mine]
    m = roads.minutes_matrix(ROUTES, pts, pts)
    order, left = rules.order_stops([c["case_id"] for c in mine], m, [c.get("count") or 1 for c in mine], int(seats))
    idx = {c["case_id"]: i + 1 for i, c in enumerate(mine)}
    path = [0] + [idx[i] for i in order]
    return {"order": order, "left_for_another_van": left, "minutes": round(sum(m[a][b] for a, b in zip(path, path[1:])), 1)}


def handler(event, context):
    route = event.get("routeKey", "")
    cid = (event.get("pathParameters") or {}).get("id")
    try:
        body = json.loads(event.get("body") or "{}")
        if not isinstance(body, dict):
            raise ValueError("body must be a JSON object")
        actor = _actor(event, body)
        if route == "POST /cases":
            case = S.create_case({**_report(body), **_media(body)}, actor=actor)
            LAMBDA.invoke(FunctionName=os.environ["ENRICH_FUNCTION"], InvocationType="Event",
                          Payload=json.dumps({"case_id": case["case_id"]}).encode())
            return _resp(201, case)
        if route == "POST /cases/{id}/destination":
            out = _destination(cid, actor)
            return _resp(200, out) if out else _resp(404, {"error": "not found"})
        if route == "POST /crews/{crew}/route":
            return _resp(200, _route((event.get("pathParameters") or {}).get("crew", "")[:64], body))
        if route == "POST /uploads":
            return _resp(200, _upload(body))
        if route == "GET /shelters":
            return _resp(200, list(json.loads(S3.get_object(Bucket=BUCKET, Key="shelters.json")["Body"].read()).values()))
        if route == "GET /cases":
            return _resp(200, [_with_urls(c) for c in S.list_open()])
        if route == "GET /cases/{id}":
            case = S.get_case(cid)
            return _resp(200, {**_with_urls(case), "history": S.history(cid)}) if case else _resp(404, {"error": "not found"})
        if route == "POST /cases/{id}/claim":
            crew = body.get("crew_id")
            if not isinstance(crew, str) or not crew:
                raise ValueError("crew_id required")
            return _resp(200, S.claim_case(cid, crew_id=crew[:64]))
        if route == "POST /cases/{id}/transition":
            reason = body.get("reason")
            return _resp(200, S.transition(cid, str(body.get("to", "")), actor=actor,
                                           reason=str(reason)[:200] if reason else None))
        return _resp(404, {"error": f"no route {route}"})
    except ValueError as e:  # includes json.JSONDecodeError
        return _resp(400, {"error": str(e)})
    except store.InvalidTransition as e:
        return _resp(409, {"error": f"invalid transition: {e}"})
    except store.Conflict:
        return _resp(409, {"error": "case was changed by someone else; refresh"})
