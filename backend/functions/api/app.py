"""HTTP API for cases. Routes:
POST /cases                      create (spotter report); optional "case_id" (32 hex, chosen by the phone) makes a re-send safe
GET  /cases                      open cases
GET  /cases/{id}                 one case + history
POST /cases/{id}/claim           {"crew_id"}
POST /cases/{id}/transition      {"to", "reason"?}
GET  /shelters                   all shelters with latest reported spare beds
POST /uploads                    {"kind": photo|audio, "content_type"} -> presigned S3 POST for the browser
POST /cases/{id}/destination     pick shelter + backup by rules on real road times; saved on the case
POST /crews/{crew}/route         {"lat", "lon", "seats"} -> pickup order for this van's claimed cases
GET  /cases/{id}/audio           Hindi voice instruction for the crew (Polly Kajal), text built in code
GET  /track/{id}                 public: the reporter follows their case (state + shelter name only)
POST /track/{id}/withdraw        public: the reporter withdraws (they left, got help) before a van takes it
POST /track/{id}/note            public: the reporter adds an update for the crew {"text"} (up to 5, until closed)
POST /shelters/{id}/beds         caretaker of that shelter: free beds now {"spare_beds"}; routing uses it tonight
GET  /me                         who is signed in, and the shelter a caretaker is assigned to
POST /staff                      coordinator adds a van or caretaker login {"username", "role": crew|caretaker}
                                 -> {"username", "temp_password"}; they choose their own password at first sign-in
POST /staff/{user}/shelter       coordinator assigns a caretaker to a shelter {"shelter_id"}
GET  /vans                       coordinator: van logins and how many cases each holds now
(scheduled, no route)            keep a few staged demo cases waiting on the board
"""
import base64
import json
from collections import Counter
import math
import os
import re
import secrets
import string
import uuid

import boto3
from botocore.config import Config

from datetime import datetime, timedelta, timezone

from shared import demo, geo, ops, quota, roads, rules, store

BUCKET = os.environ["DATA_BUCKET"]
S3 = boto3.client("s3", config=Config(max_pool_connections=16))  # matches the store's 16 parallel reads
S = store.CaseStore(S3, BUCKET)
PLACES = boto3.client("geo-places")
LAMBDA = boto3.client("lambda")
ROUTES = boto3.client("geo-routes")
SCHEDULER = boto3.client("scheduler")
POLLY = boto3.client("polly")
COGNITO = boto3.client("cognito-idp")
NEAREST = 8  # shelters sent to the route matrix after a straight-line pre-filter
IST = timezone(timedelta(hours=5, minutes=30))
UPLOAD_TYPES = {
    "photo": {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"},
    "audio": {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/mpeg": "mp3", "audio/wav": "wav"},
}
MAX_UPLOAD = 10 * 1024 * 1024
ID_RE = re.compile(r"^[0-9a-f]{32}$")
KEY_RE = re.compile(r"^uploads/(photo|audio)/[0-9a-f]{32}\.[a-z0-9]{3,4}$")
MAX_TEXT = 1000
USER_RE = re.compile(r"^[A-Za-z0-9_.@-]{1,64}$")
NEW_STAFF_RE = re.compile(r"^[a-z][a-z0-9-]{2,23}$")  # van-11, care-mehrauli: easy to read out over the phone
STAFF_ROLES = ("crew", "caretaker")  # the control room cannot make more coordinators
DEMO_WAITING = 2  # staged cases kept waiting for a van (D-48)
DEMO_MAX_AGE_S = 2 * 3600  # older staged cases are retired and re-posted, so the board never shows a 20-hour wait (D-50)


def _resp(code, body):
    return {"statusCode": code, "headers": {"content-type": "application/json"},
            "body": json.dumps(body, default=str)}


class Forbidden(Exception):
    pass


class OverQuota(Exception):
    pass


def _spend(name):
    if not quota.spend(S3, BUCKET, name):
        raise OverQuota(name)


# one phone or script can't use up everyone's daily limit; high enough that phones sharing one mobile-carrier
# address (CGNAT) in a busy area are not blocked
PER_IP = {"public_report": 50, "uploads": 100}


def _spend_public(name, event):
    ip = event.get("requestContext", {}).get("http", {}).get("sourceIp", "unknown")
    if not quota.spend(S3, BUCKET, f"ip-{name}-{ip}", limit=PER_IP[name]):
        raise OverQuota(name)
    _spend(name)




def _vans():
    """Van logins: members of the Cognito crew group."""
    return {u["Username"] for u in COGNITO.list_users_in_group(UserPoolId=os.environ["USER_POOL_ID"],
                                                              GroupName="crew")["Users"]}


def _assigned(user):
    """Shelter id a coordinator assigned this caretaker to, or None."""
    try:
        return json.loads(S3.get_object(Bucket=BUCKET, Key=f"staff/{user}.json")["Body"].read())["shelter_id"]
    except S3.exceptions.NoSuchKey:
        return None


# Who may move a case to which state (plain code, D-30). Coordinators may do everything.
# crew "triaged" = give the case back to the queue; crew "cancelled" = nobody there. Both only while the van holds it.
MOVES = {"crew": {"en_route", "picked_up", "refused", "triaged", "cancelled"}, "caretaker": {"delivered", "denied_at_shelter", "rerouted"}}


def _identity(event):
    """(username, groups) from the Cognito ID token checked by API Gateway; (None, set()) on public routes."""
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    raw = claims.get("cognito:groups", "")  # HTTP API passes list claims as a string like "[crew coordinator]"
    groups = set(raw if isinstance(raw, list) else raw.strip("[]").replace(",", " ").split())
    return claims.get("cognito:username"), groups


def _actor(event, body):
    user, _ = _identity(event)
    # public spotter reports carry an unverified name, marked as such
    return user or f"public:{str(body.get('actor', 'anonymous'))[:48]}"


def _require(groups, *allowed):
    if not groups & {*allowed, "coordinator"}:
        raise Forbidden(f"needs one of: {', '.join(allowed + ('coordinator',))}")


def _own_case(cid, user, groups):
    if "coordinator" not in groups:
        case = S.get_case(cid)
        if case and case.get("crew_id") != user:
            raise Forbidden("only the van that claimed this case can do that")


def _check_move(cid, to, user, groups):
    if "coordinator" in groups:
        return
    role = next((g for g, moves in MOVES.items() if to in moves and g in groups), None)
    if role is None:
        raise Forbidden(f"your role cannot move a case to {to}")
    if role == "crew":
        _own_case(cid, user, groups)
        if to in ("triaged", "cancelled") and (S.get_case(cid) or {}).get("state") not in ("claimed", "en_route"):
            raise Forbidden("a van can give back or close only a case it has taken and not yet picked up")
    if role == "caretaker":  # only the caretaker of the shelter the person is heading to
        mine, case = _assigned(user), S.get_case(cid)
        if not mine or (case and (case.get("destination") or {}).get("shelter_id") != mine):
            raise Forbidden("only the caretaker of the shelter this person is heading to can do that")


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
    if not geo.in_delhi(lat, lon):  # also rejects NaN; shelters and routing cover Delhi only
        raise ValueError("your location is outside Delhi; type the nearest landmark instead")
    out = {"lat": float(lat), "lon": float(lon), "text": text, "location_source": "gps"}
    named = {k: body.get(k) for k in ("landmark", "landmark_match")}
    if all(isinstance(v, str) and v.strip() and len(v) <= 200 for v in named.values()):  # a place picked from GET /places
        out.update({k: v.strip() for k, v in named.items()}, location_source="landmark")
    check = _photo_check(body, out["lat"], out["lon"])
    if check:
        out["photo_check"] = check
    return out


PHOTO_OLD_MIN = 60  # a photo taken over an hour before the report is shown to crews as old


def _photo_check(body, lat, lon):
    """Age and distance from the photo's own EXIF tags, read on the phone before they are stripped.
    A hint for crews, not proof: a client can send anything here."""
    out = {}
    try:
        taken = datetime.fromisoformat(body["photo_taken_at"])
        if taken.tzinfo is None:
            taken = taken.replace(tzinfo=IST)  # EXIF time has no zone; phones here are on IST
        out["age_min"] = max(0, round((datetime.now(timezone.utc) - taken).total_seconds() / 60))
        out["old"] = out["age_min"] > PHOTO_OLD_MIN
    except (KeyError, TypeError, ValueError):
        pass
    plat, plon = body.get("photo_lat"), body.get("photo_lon")
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in (plat, plon)):
        out["km"] = round(rules.metres(lat, lon, plat, plon) / 1000, 2)
    return out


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
    if case.get("photo_key") and "faces_blurred" in case:  # only once faces are blurred; short-lived link, private bucket
        case["photo_url"] = S3.generate_presigned_url("get_object", Params={"Bucket": BUCKET, "Key": case["photo_key"]},
                                                      ExpiresIn=3600)
    return case


def _shelters():
    """DUSIB shelters, with tonight's free beds from the shelter's own caretaker where one has said (beds/{id}.json)."""
    out = json.loads(S3.get_object(Bucket=BUCKET, Key="shelters.json")["Body"].read())
    today = datetime.now(IST).date().isoformat()
    for o in S3.list_objects_v2(Bucket=BUCKET, Prefix="beds/").get("Contents", []):
        sid, b = o["Key"][5:-5], json.loads(S3.get_object(Bucket=BUCKET, Key=o["Key"])["Body"].read())
        if sid in out and b["night_date"] == today:  # yesterday's word from the caretaker is stale: DUSIB's count stands
            out[sid].update(spare_beds=b["spare_beds"], night_date=today, beds_from="shelter", beds_at=b["at"])
    return list(out.values())


def _pick(case, start=None):
    """{"destination", "backup"} by the rules on real road times from `start` (default: where the person was found),
    skipping shelters that already said no."""
    lat, lon = start or (case["lat"], case["lon"])
    purposes = {p for tier in rules.suitable_purposes(case) for p in tier}
    denied = {d["shelter_id"] for d in case.get("denied_shelters", [])}
    near = sorted((s for s in _shelters() if s.get("purpose") in purposes and s["shelter_id"] not in denied),
                  key=lambda s: rules.metres(lat, lon, s["lat"], s["lon"]))[:NEAREST]
    if not near:
        raise ValueError("no suitable shelter found")
    mins = roads.minutes_matrix(ROUTES, [(lat, lon)], [(s["lat"], s["lon"]) for s in near])[0]
    road = {s["shelter_id"]: m for s, m in zip(near, mins)}
    today = datetime.now(IST).date().isoformat()
    primary, backup = rules.pick_destination(case, near, road, today=today)
    pick = lambda sid: sid and {**{k: v for k, v in next(s for s in near if s["shelter_id"] == sid).items()
                                    if k in ("shelter_id", "name", "purpose", "spare_beds", "night_date", "lat", "lon")},
                                "road_minutes": road[sid]}
    return {"destination": pick(primary), "backup": pick(backup)}


def _chosen(pick):
    d = pick.get("destination")
    return f"shelter chosen: {d['name']} (no. {d['shelter_id']})" if d else "no shelter with a road time found"


def _destination(cid, actor):
    case = S.get_case(cid)
    if case is None:
        return None
    out = _pick(case)
    S.enrich(cid, out, actor=actor, note=_chosen(out))
    return out


def _reroute(cid, reason):
    """After a shelter says no (D-32): log which shelter and why, then send the case to the next suitable one.
    If none is left the case stays denied_at_shelter for the coordinator."""
    case = S.get_case(cid)
    dest = case.get("destination")
    denied = case.get("denied_shelters", []) + ([{"shelter_id": dest["shelter_id"], "name": dest.get("name"), "reason": reason}]
                                               if dest else [])
    try:
        # the van is at the shelter that said no, so road times start there
        nxt = _pick({**case, "denied_shelters": denied}, start=dest and (dest["lat"], dest["lon"]))
    except ValueError:
        nxt = {"destination": None, "backup": None}
    S.enrich(cid, {"denied_shelters": denied, **nxt}, actor="rules", note=_chosen(nxt))
    return S.transition(cid, "rerouted", actor="rules") if nxt["destination"] else S.get_case(cid)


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


def _after_refusal(cid, blanket):
    """Log the blanket; on a cold night schedule a one-time re-check that puts the case back in the queue (D-21, D-33).
    The schedule is made first: if the state change then fails, the re-check finds the case moved and does nothing."""
    t = S.get_case(cid).get("min_temp_c")
    when = rules.recheck_at(t, datetime.now(timezone.utc))
    note = (f"Re-check at {when.astimezone(IST).strftime('%H:%M')} IST" if when else
            f"No re-check: tonight's low {t:.1f}°C is not below {rules.RECHECK_BELOW_C}°C")
    case = S.enrich(cid, {"blanket_given": bool(blanket), "recheck_note": note}, actor="rules",
                    note="blanket given" if blanket else "refusal noted")
    if when is None:
        return case
    SCHEDULER.create_schedule(
        Name=f"rro-recheck-{cid}-{int(when.timestamp())}", GroupName="default",
        ScheduleExpression=f"at({when.strftime('%Y-%m-%dT%H:%M:%S')})", ScheduleExpressionTimezone="UTC",
        FlexibleTimeWindow={"Mode": "OFF"}, ActionAfterCompletion="DELETE",
        Target={"Arn": os.environ["RECHECK_FUNCTION_ARN"], "RoleArn": os.environ["SCHEDULER_ROLE_ARN"],
                "Input": json.dumps({"case_id": cid})})
    return S.transition(cid, "recheck_scheduled", actor="rules",
                        reason=f"re-check at {when.astimezone(IST).strftime('%H:%M')} IST")


def _top_up():
    """Scheduled: keep DEMO_WAITING staged cases waiting, so a judge always finds work even after others
    took or closed them. Goes through the same report path as a spotter (real geocode and triage).
    Its own cases left waiting longer than DEMO_MAX_AGE_S are cancelled first; nobody else's case is touched."""
    now = datetime.now(timezone.utc)
    retired = 0
    for c in S.list_open():
        if (c.get("created_by") == "demo-seed" and c["state"] in store.CLAIMABLE
                and (now - datetime.fromisoformat(c["created_at"])).total_seconds() > DEMO_MAX_AGE_S):
            S.transition(c["case_id"], "cancelled", actor="demo-seed", reason="staged case refreshed")
            retired += 1
    waiting = {c.get("text") for c in S.list_open() if c["state"] in store.CLAIMABLE}
    missing = [(t, lm) for t, lm in demo.CASES if t not in waiting]
    added = 0
    for text, landmark in missing[:max(0, DEMO_WAITING - (len(demo.CASES) - len(missing)))]:
        case = S.create_case(_report({"text": text, "landmark": landmark}), actor="demo-seed")
        LAMBDA.invoke(FunctionName=os.environ["ENRICH_FUNCTION"], InvocationType="Event",
                      Payload=json.dumps({"case_id": case["case_id"]}).encode())
        added += 1
    return {"added": added, "retired": retired}


def handler(event, context):
    if "routeKey" not in event:  # EventBridge schedule
        return _top_up()
    route = event.get("routeKey", "")
    cid = (event.get("pathParameters") or {}).get("id")
    try:
        raw = event.get("body") or "{}"
        if event.get("isBase64Encoded"):  # API Gateway encodes bodies sent without a JSON content type
            raw = base64.b64decode(raw).decode()
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError("body must be a JSON object")
        actor = _actor(event, body)
        user, groups = _identity(event)
        if route == "POST /cases":
            ref = body.get("case_id")  # chosen by the phone: a report re-sent after a dropped connection is made once
            if ref is not None and not (isinstance(ref, str) and ID_RE.match(ref)):
                raise ValueError("case_id must be 32 hex characters")
            sent = ref and S.get_case(ref)
            if sent:  # already made: answer as the first time did, without counting it again
                return _resp(200, {"case_id": ref, "state": sent["state"]})
            by_landmark = body.get("lat") is None and body.get("lon") is None  # this path pays for a place lookup
            if by_landmark:
                _spend_public("public_report", event)
            report = {**_report(body), **_media(body)}  # GPS reports: validate first, rejected ones cost no quota
            if not by_landmark:
                _spend_public("public_report", event)
            try:
                case = S.create_case(report, actor=actor, case_id=ref)
            except store.Conflict:  # the same report raced in twice
                return _resp(200, {"case_id": ref, "state": "reported"})
            LAMBDA.invoke(FunctionName=os.environ["ENRICH_FUNCTION"], InvocationType="Event",
                          Payload=json.dumps({"case_id": case["case_id"]}).encode())
            return _resp(201, case)
        if route == "POST /cases/{id}/destination":
            _require(groups, "crew")
            _own_case(cid, user, groups)
            _spend("staff_paid")
            out = _destination(cid, actor)
            return _resp(200, out) if out else _resp(404, {"error": "not found"})
        if route == "POST /crews/{crew}/route":
            crew = (event.get("pathParameters") or {}).get("crew", "")[:64]
            _require(groups, "crew")
            if "coordinator" not in groups and crew != user:
                raise Forbidden("crews can only plan their own route")
            _spend("staff_paid")
            return _resp(200, _route(crew, body))
        if route == "GET /cases/{id}/audio":
            _require(groups, "crew")
            _own_case(cid, user, groups)
            case = S.get_case(cid)
            if not case:
                return _resp(404, {"error": "not found"})
            _spend("staff_paid")
            text = ops.crew_instruction(case)
            mp3 = POLLY.synthesize_speech(Text=text, VoiceId="Kajal", Engine="neural", LanguageCode="hi-IN",
                                          OutputFormat="mp3")["AudioStream"].read()
            return _resp(200, {"text": text, "mp3_base64": base64.b64encode(mp3).decode()})
        if route == "POST /uploads":
            post = _upload(body)  # validates kind and type before any quota is spent
            _spend_public("uploads", event)
            return _resp(200, post)
        if route == "GET /places":  # public: spotters pick their landmark before sending
            q = ((event.get("queryStringParameters") or {}).get("q") or "").strip()
            if not q or len(q) > 200:
                raise ValueError("q must be 1 to 200 chars")
            _spend("places")
            return _resp(200, geo.places(PLACES, q))
        if route == "GET /shelters":
            return _resp(200, _shelters())
        if route == "GET /track/{id}":  # the 32-hex id is only known to whoever sent the report
            case = S.get_case(cid) if ID_RE.match(cid or "") else None
            if not case:
                return _resp(404, {"error": "not found"})
            return _resp(200, {"state": case["state"], "updated_at": case["updated_at"],
                               "shelter": (case.get("destination") or {}).get("name")})
        if route == "POST /track/{id}/withdraw":  # the reporter: "they left / got help", before any van takes it
            case = S.get_case(cid) if ID_RE.match(cid or "") else None
            if not case:
                return _resp(404, {"error": "not found"})
            if case["state"] not in store.CLAIMABLE:
                why = "already closed" if case["state"] in store.CLOSED else "a van is already on it"
                raise store.InvalidTransition(f"{case['state']} -> cancelled ({why})")
            S.transition(cid, "cancelled", actor="public:reporter", reason=f"reporter: {str(body.get('reason') or 'withdrawn')[:100]}")
            return _resp(200, {"state": "cancelled"})
        if route == "POST /track/{id}/note":  # the reporter tells the van what changed ("moved to the bus stop")
            text = str(body.get("text") or "").strip()[:200]
            if not ID_RE.match(cid or "") or not S.get_case(cid):
                return _resp(404, {"error": "not found"})
            if not text:
                raise ValueError("text required")
            S.add_note(cid, text, actor="public:reporter")
            return _resp(200, {"ok": True})
        if route == "POST /shelters/{id}/beds":  # the caretaker knows tonight's free beds better than DUSIB's daily count
            _require(groups, "caretaker")
            if cid not in {s["shelter_id"] for s in _shelters()}:
                return _resp(404, {"error": "no such shelter"})
            if "coordinator" not in groups and _assigned(user) != cid:
                raise Forbidden("only this shelter's caretaker can set its beds")
            n = body.get("spare_beds")
            if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n <= 500:
                raise ValueError("spare_beds must be a whole number from 0 to 500")
            rec = {"spare_beds": n, "night_date": datetime.now(IST).date().isoformat(), "at": store.now(), "by": user}
            S3.put_object(Bucket=BUCKET, Key=f"beds/{cid}.json", Body=json.dumps(rec).encode())
            return _resp(200, rec)
        if route == "GET /me":
            return _resp(200, {"user": user, "groups": sorted(groups), "shelter_id": _assigned(user) if user else None})
        if route == "POST /staff":  # the control room adds a login; nobody signs themselves up as staff
            _require(groups)  # coordinator only
            name, role = str(body.get("username", "")).strip().lower(), body.get("role")
            if not NEW_STAFF_RE.match(name) or role not in STAFF_ROLES:
                raise ValueError("username: 3-24 lowercase letters, digits or '-', starting with a letter; role: crew or caretaker")
            # one-time password, shown once to the coordinator; Cognito makes the person replace it at first sign-in
            temp = "".join(secrets.choice(string.ascii_lowercase) for _ in range(8)) + "".join(secrets.choice(string.digits) for _ in range(4))
            pool = os.environ["USER_POOL_ID"]
            try:
                COGNITO.admin_create_user(UserPoolId=pool, Username=name, TemporaryPassword=temp, MessageAction="SUPPRESS")
            except COGNITO.exceptions.UsernameExistsException:
                return _resp(409, {"error": f"{name} already exists"})
            COGNITO.admin_add_user_to_group(UserPoolId=pool, Username=name, GroupName=role)
            print(json.dumps({"staff_added": name, "role": role, "by": user}))
            return _resp(201, {"username": name, "role": role, "temp_password": temp})
        if route == "POST /staff/{user}/shelter":
            _require(groups)  # coordinator only
            who, sid = (event.get("pathParameters") or {}).get("user", ""), body.get("shelter_id")
            if not USER_RE.match(who) or sid not in {s["shelter_id"] for s in _shelters()}:
                raise ValueError("need a username and a known shelter_id")
            S3.put_object(Bucket=BUCKET, Key=f"staff/{who}.json", ContentType="application/json",
                          Body=json.dumps({"shelter_id": sid, "by": user, "at": store.now()}).encode())
            return _resp(200, {"user": who, "shelter_id": sid})
        if route == "GET /vans":  # the control room picks which van to send
            _require(groups)
            held = Counter(c.get("crew_id") for c in S.list_open() if c["state"] in store.VAN_HOLDS)
            return _resp(200, [{"van": v, "cases": held[v]} for v in sorted(_vans(), key=lambda v: (len(v), v))])  # van-7 before van-10
        if route in ("GET /cases", "GET /cases/{id}"):
            _require(groups, "crew", "caretaker")
        # a caretaker sees only the people heading to their own shelter; vans and the control room see all
        only = None if groups & {"crew", "coordinator"} else (_assigned(user) or "")  # "" = not assigned: nobody
        heading = lambda c: only is None or (c.get("destination") or {}).get("shelter_id") == only
        if route == "GET /cases":
            return _resp(200, [_with_urls(c) for c in S.list_open() if heading(c)])
        if route == "GET /cases/{id}":
            case = S.get_case(cid)
            if case and not heading(case):
                raise Forbidden("only cases heading to your shelter")
            return _resp(200, {**_with_urls(case), "history": S.history(cid)}) if case else _resp(404, {"error": "not found"})
        if route == "POST /cases/{id}/claim":
            _require(groups, "crew")
            crew = user if "coordinator" not in groups else body.get("crew_id")  # crews claim for themselves
            if not isinstance(crew, str) or not crew:
                raise ValueError("crew_id required")
            if not ("crew" in groups and crew == user) and crew not in _vans():
                raise ValueError(f"no van login called {crew[:40]}")
            return _resp(200, S.claim_case(cid, crew_id=crew[:64]))
        if route == "POST /cases/{id}/transition":
            to, reason = str(body.get("to", "")), body.get("reason")
            if to not in store.ALLOWED_FROM:
                raise ValueError(f"unknown state: {to[:40]}")
            _check_move(cid, to, user, groups)
            reason = str(reason)[:200] if reason else None
            if to == "duplicate":  # must point at another case that stays open, so the people are never lost
                of = body.get("of")
                target = S.get_case(of) if isinstance(of, str) and ID_RE.match(of) and of != cid else None
                if not target or target["state"] in store.CLOSED:
                    raise ValueError("duplicate needs `of`: another open case")
                reason = f"same as {of}. {reason or ''}".strip()[:200]
            out = S.transition(cid, to, actor=actor, reason=reason)
            if to == "denied_at_shelter":
                out = _reroute(cid, reason)
            if to == "refused":
                out = _after_refusal(cid, body.get("blanket"))
            return _resp(200, out)
        return _resp(404, {"error": f"no route {route}"})
    except ValueError as e:  # includes json.JSONDecodeError
        return _resp(400, {"error": str(e)})
    except store.InvalidTransition as e:
        return _resp(409, {"error": f"invalid transition: {e}"})
    except Forbidden as e:
        return _resp(403, {"error": str(e)})
    except OverQuota as e:
        return _resp(429, {"error": f"today's demo limit for {e} is used up; try again tomorrow. "
                                    "In an emergency call 112."})
    except store.Conflict:
        return _resp(409, {"error": "case was changed by someone else; refresh"})
