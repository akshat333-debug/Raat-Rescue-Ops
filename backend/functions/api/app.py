"""HTTP API for cases. Routes:
POST /cases                      create (spotter report)
GET  /cases                      open cases
GET  /cases/{id}                 one case + history
POST /cases/{id}/claim           {"crew_id"}
POST /cases/{id}/transition      {"to", "reason"?}
"""
import json
import os

import boto3

from shared import store

S = store.CaseStore(boto3.resource("dynamodb"), os.environ["CASES_TABLE"], os.environ["EVENTS_TABLE"])
MAX_TEXT = 1000


def _resp(code, body):
    return {"statusCode": code, "headers": {"content-type": "application/json"},
            "body": json.dumps(body, default=str)}


def _actor(event, body):
    # shortcut: actor comes from the request until Cognito is wired (tasklist Day 2); then use JWT claims
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    return claims.get("cognito:username") or str(body.get("actor", "anonymous"))[:64]


def _report(body):
    lat, lon = body.get("lat"), body.get("lon")
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (lat, lon)):
        raise ValueError("lat and lon must be numbers")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("lat/lon out of range")
    text = body.get("text", "")
    if not isinstance(text, str) or len(text) > MAX_TEXT:
        raise ValueError(f"text must be a string up to {MAX_TEXT} chars")
    return {"lat": float(lat), "lon": float(lon), "text": text}


def handler(event, context):
    route = event.get("routeKey", "")
    cid = (event.get("pathParameters") or {}).get("id")
    try:
        body = json.loads(event.get("body") or "{}")
        if not isinstance(body, dict):
            raise ValueError("body must be a JSON object")
        actor = _actor(event, body)
        if route == "POST /cases":
            return _resp(201, S.create_case(_report(body), actor=actor))
        if route == "GET /cases":
            return _resp(200, S.list_open())
        if route == "GET /cases/{id}":
            case = S.get_case(cid)
            return _resp(200, {**case, "history": S.history(cid)}) if case else _resp(404, {"error": "not found"})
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
