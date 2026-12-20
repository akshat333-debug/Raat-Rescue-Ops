"""Coordinator assistant and morning report (D-18, D-34). Routes (coordinator login only):
POST /agent            {"question"} -> {"answer", "proposals"}; proposals are checked in code, a human confirms each
GET  /reports/latest   last morning report
POST /reports          make the report now (the 06:00 IST cron does the same)
The LLM reads case data through tools and writes text. It cannot change any case."""
import json
import os
from datetime import datetime, timedelta, timezone

import boto3

from shared import extract, ops, quota, store

BUCKET = os.environ["DATA_BUCKET"]
S3 = boto3.client("s3")
S = store.CaseStore(S3, BUCKET)
COGNITO = boto3.client("cognito-idp")
IST = timezone(timedelta(hours=5, minutes=30))
MODEL = None

AGENT_PROMPT = """Reasoning: low
You help the night coordinator of a cold-night rescue service in Delhi. Read cases only through your tools.
Answer in 2 to 5 short plain sentences, naming cases as # plus the first 6 characters of their id, copied
character by character from the tool output (for example #c23746); never retype an id from memory.
Plain text only: no markdown, no tables, no headings, no bullet points, no asterisks.
You cannot change anything. To suggest an action, call propose() once per case; the coordinator decides.
Actions you may propose: release (a van holds a claimed or en_route case with no progress: put it back in the queue),
cancel (a report that is not real or no longer needed), duplicate (same people as another open case; give its id in `of`).
Only propose with a clear reason from the data. Never invent cases or numbers.
Which van goes to which waiting case is decided by code, not by you: call list_vans; each free van shows the case code
picked for it in send_to (already offered to the coordinator as a button). Do not narrate van status or assignments. The app displays proposals separately.
Focus on the question, urgency and wait time. Never propose assign yourself.
States: reported/triaged = waiting for a van; claimed/en_route = a van has it; picked_up/rerouted = person is in the van;
refused = the person said no; recheck_scheduled = refused on a cold night, a timer puts it back in the queue by itself,
so it needs no action; denied_at_shelter = the shelter said no and no other suitable shelter was found."""

REPORT_PROMPT = """Reasoning: low
Write the morning report of a cold-night rescue service in Delhi in 4 to 6 plain sentences for the team.
You get one fact per line. Use only those facts and numbers, exactly as given. Each number counts its own thing:
never say one group is part of another (for example, do not say open cases include the medical ones) and never add,
subtract or estimate. Mention refusal and shelter-denial reasons if present. Cases are staged demo reports.
No headings, no bullet points."""

LABELS = {"reported": "cases reported since noon yesterday", "delivered": "cases delivered to a shelter",
          "cancelled": "cases cancelled", "duplicates": "cases closed as duplicates of another report",
          "still_open": "cases still open now", "medical": "cases flagged sick or injured (any state)",
          "rechecks_scheduled": "re-checks scheduled after a refusal on a cold night",
          "median_minutes_to_delivery": "median minutes from report to delivery"}


def facts(counts):
    lines = [f"{label}: {counts[k]}" for k, label in LABELS.items() if counts[k] is not None]
    lines += [f"refusals, reason '{r}': {n}" for r, n in counts["refusals"].items()]
    lines += [f"shelter said no, reason '{r}': {n}" for r, n in counts["shelter_denials"].items()]
    return "\n".join(lines)


def _model():
    global MODEL
    MODEL = MODEL or extract.make_model(extract.AGENT_MODEL_ID)
    return MODEL


def ask(question):
    from strands import Agent, tool

    cases = S.list_open()
    proposed = []
    vans = {u["Username"] for u in COGNITO.list_users_in_group(UserPoolId=os.environ["USER_POOL_ID"],
                                                                GroupName="crew")["Users"]}

    @tool
    def list_open_cases() -> list:
        """All open cases: id, state, priority, crew, flags, people count, text, destination, duplicate suggestions,
        and minutes since the case last changed."""
        return ops.rows(cases, datetime.now(timezone.utc))

    pairs = ops.van_pairs(cases, vans)
    send_to = {p["crew_id"]: "#" + p["case_id"][:6] for p in pairs}

    @tool
    def list_vans() -> list:
        """Every rescue van login, how many cases it holds now (going to a person or carrying one), and for a free
        van the waiting case code picked for it (send_to)."""
        busy = lambda v: sum(1 for c in cases if c.get("crew_id") == v and c["state"] in store.VAN_HOLDS)
        return [{"crew": v, "active_cases": busy(v), "send_to": send_to.get(v)} for v in sorted(vans, key=lambda v: (len(v), v))]

    @tool
    def propose(case_id: str, action: str, reason: str, of: str = "", crew: str = "") -> str:
        """Suggest one action for the coordinator to confirm. action: release, cancel or duplicate.
        case_id and of may be the full id or its first 6 characters."""
        proposed.append({"case_id": case_id, "action": action, "reason": reason, "of": of, "crew": crew})
        return "noted for the coordinator"

    agent = Agent(model=_model(), system_prompt=AGENT_PROMPT, tools=[list_open_cases, list_vans, propose], callback_handler=None)
    answer = str(agent(question[:500])).strip()
    own = [p for p in ops.valid_proposals(proposed, cases, vans) if p["action"] != "assign"]
    for p in own:
        p["reason"] = ops.board_answer(p["reason"], cases)
    return {"answer": ops.board_answer(answer, cases), "proposals": pairs + own}


def morning_report(now=None):
    from strands import Agent

    now = now or datetime.now(IST)
    since = (now - timedelta(days=1)).replace(hour=12, minute=0, second=0, microsecond=0)  # noon IST yesterday
    cut = since.astimezone(timezone.utc).isoformat()
    counts = ops.night_counts(S.all_cases(since=cut), cut)
    text = str(Agent(model=_model(), system_prompt=REPORT_PROMPT, callback_handler=None)(facts(counts))).strip()
    report = {"night_of": since.date().isoformat(), "made_at": now.isoformat(), "counts": counts, "narrative": text}
    S3.put_object(Bucket=BUCKET, Key="reports/latest.json", Body=json.dumps(report).encode(), ContentType="application/json")
    S3.put_object(Bucket=BUCKET, Key=f"reports/{report['night_of']}.json", Body=json.dumps(report).encode(),
                  ContentType="application/json")
    return report


def _resp(code, body):
    return {"statusCode": code, "headers": {"content-type": "application/json"}, "body": json.dumps(body, default=str)}


def email_team(report):
    """Send the report to the addresses in s3://DATA_BUCKET/config/report_emails.json (kept out of git).
    SES is in sandbox: every address must be verified, and the first one is also the sender."""
    try:
        raw = json.loads(S3.get_object(Bucket=BUCKET, Key="config/report_emails.json")["Body"].read())
    except S3.exceptions.NoSuchKey:
        return 0
    to = ops.report_recipients(raw)
    if not to:
        return 0
    subject, body = ops.report_email(report, os.environ.get("APP_URL", ""))
    boto3.client("sesv2").send_email(FromEmailAddress=to[0], Destination={"ToAddresses": to},
                                     Content={"Simple": {"Subject": {"Data": subject}, "Body": {"Text": {"Data": body}}}})
    return len(to)


def handler(event, context):
    if "routeKey" not in event:  # EventBridge cron: only the 06:00 run emails, so demo clicks never spam the team
        report = morning_report()
        try:
            sent = email_team(report)
        except Exception as e:  # the report is already saved; a mail failure must not hide it
            print(f"morning report email failed: {e!r}")
            sent = 0
        return {"night_of": report["night_of"], "emailed": sent}
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    if "coordinator" not in str(claims.get("cognito:groups", "")).strip("[]").replace(",", " ").split():
        return _resp(403, {"error": "coordinator login needed"})
    route = event["routeKey"]
    if route == "POST /agent":
        body = json.loads(event.get("body") or "{}")
        q = body.get("question") if isinstance(body, dict) else None
        if not isinstance(q, str) or not q.strip():
            return _resp(400, {"error": "question required"})
        if not quota.spend(S3, BUCKET, "agent"):
            return _resp(429, {"error": "today's demo limit for the assistant is used up; try again tomorrow"})
        return _resp(200, ask(q))
    if route == "POST /reports":
        if not quota.spend(S3, BUCKET, "morning_report"):
            return _resp(429, {"error": "today's demo limit for reports is used up; the 06:00 report still runs"})
        return _resp(200, morning_report())
    if route == "GET /reports/latest":
        try:
            return _resp(200, json.loads(S3.get_object(Bucket=BUCKET, Key="reports/latest.json")["Body"].read()))
        except S3.exceptions.NoSuchKey:
            return _resp(404, {"error": "no report yet"})
    return _resp(404, {"error": f"no route {route}"})
