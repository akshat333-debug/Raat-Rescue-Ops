"""One-time EventBridge Scheduler target, 2 hours after a refusal on a cold night (D-21, D-33):
put the case back in the crews' queue. Does nothing if someone already moved or closed it."""
import os

import boto3

from shared import store

S = store.CaseStore(boto3.client("s3"), os.environ["DATA_BUCKET"])


def handler(event, context):
    cid = event["case_id"]
    case = S.get_case(cid)
    if not case or case["state"] != "recheck_scheduled" or (event.get("due") and event["due"] != case.get("recheck_due")):
        return {"case_id": cid, "skipped": case and case["state"]}
    try:
        S.transition(cid, "triaged", actor="rules", reason="2 h re-check after refusal", expected_update=case["updated_at"])
    except (store.Conflict, store.InvalidTransition):  # changed in between: the newer change wins
        return {"case_id": cid, "skipped": "changed"}
    return {"case_id": cid, "state": "triaged"}
