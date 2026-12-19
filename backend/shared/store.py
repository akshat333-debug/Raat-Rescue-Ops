"""Case store on S3: one JSON object per case, holding its state and its event log.

Every change is a compare-and-swap: read the object, check the state, append an event, and
put it back with If-Match on the ETag we read. If anyone wrote in between, S3 answers 412 and
we raise Conflict, so a state change and its audit entry always land together (D-25).
"""
import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from botocore.exceptions import ClientError

PREFIX = "cases/"
PROTECTED = {"case_id", "state", "events", "notes", "crew_id", "created_at", "created_by", "updated_at"}


def now():
    return datetime.now(timezone.utc).isoformat()


class Conflict(Exception):
    """The case was not in the expected state (someone else changed it first)."""


class InvalidTransition(Exception):
    """The requested state change is not allowed by the case state machine."""


CLAIMABLE = ("reported", "triaged")
CLOSED = ("delivered", "duplicate", "cancelled")

# to_state -> states it may come from (project.md section 5). Claim goes through claim_case.
ALLOWED_FROM = {
    "triaged": ("reported", "recheck_scheduled", "claimed", "en_route"),  # from claimed/en_route: coordinator releases it
    "en_route": ("claimed",),
    "picked_up": ("en_route",),
    "delivered": ("picked_up", "rerouted"),
    "refused": ("claimed", "en_route"),
    "recheck_scheduled": ("refused",),
    "denied_at_shelter": ("picked_up", "rerouted"),
    "rerouted": ("denied_at_shelter",),
    "duplicate": ("reported", "triaged"),
    "cancelled": ("reported", "triaged", "claimed", "en_route", "refused", "recheck_scheduled", "denied_at_shelter"),
}


def _precondition_failed(e):
    return e.response["Error"]["Code"] in ("PreconditionFailed", "412", "ConditionalRequestConflict")


class CaseStore:
    def __init__(self, s3, bucket):
        self.s3, self.bucket = s3, bucket

    def _key(self, case_id):
        return f"{PREFIX}{case_id}.json"

    def _read(self, case_id):
        """(case, etag), or (None, None) if there is no such case."""
        try:
            obj = self.s3.get_object(Bucket=self.bucket, Key=self._key(case_id))
        except ClientError as e:
            if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
                return None, None
            raise
        return json.loads(obj["Body"].read()), obj["ETag"]

    def _write(self, case, **cond):
        try:
            self.s3.put_object(Bucket=self.bucket, Key=self._key(case["case_id"]),
                               Body=json.dumps(case).encode(), ContentType="application/json", **cond)
        except ClientError as e:
            if _precondition_failed(e):
                raise Conflict(case["case_id"]) from e
            raise

    def _move(self, case_id, from_states, to_state, actor, extra=None, reason=None):
        case, etag = self._read(case_id)
        if case is None or case["state"] not in from_states:
            raise Conflict(f"{case_id}: not in {from_states}")
        at = now()
        event = {"at": at, "to": to_state, "from": case["state"], "actor": actor,
                 **({"reason": reason} if reason else {})}
        case.update({"state": to_state, "updated_at": at, **(extra or {})})
        case["events"].append(event)
        self._write(case, IfMatch=etag)
        return self._public(case)

    @staticmethod
    def _public(case):
        return {k: v for k, v in case.items() if k != "events"}

    def claim_case(self, case_id, crew_id):
        return self._move(case_id, CLAIMABLE, "claimed", actor=crew_id, extra={"crew_id": crew_id})

    def transition(self, case_id, to_state, actor, reason=None):
        if to_state not in ALLOWED_FROM:
            raise InvalidTransition(f"unknown or claim-only state: {to_state}")
        case = self.get_case(case_id)
        if case is None or case["state"] not in ALLOWED_FROM[to_state]:
            raise InvalidTransition(f"{case and case['state']} -> {to_state}")
        # condition on the state we just read, so a concurrent change raises Conflict
        return self._move(case_id, (case["state"],), to_state, actor, reason=reason)

    def enrich(self, case_id, fields, actor, tries=3, note="enriched"):
        """Add extracted/derived fields. A reported case becomes triaged; any other state is kept
        (a crew may have claimed it already). Retries if a crew wrote in between."""
        fields = {k: v for k, v in fields.items() if k not in PROTECTED}
        for _ in range(tries):
            case, etag = self._read(case_id)
            if case is None:
                raise InvalidTransition(f"no case {case_id}")
            at = now()
            to = "triaged" if case["state"] == "reported" else case["state"]
            case.update({**fields, "state": to, "updated_at": at})
            case["events"].append({"at": at, "to": to if to == "triaged" else note,
                                   "from": "reported" if to == "triaged" else to, "actor": actor})
            try:
                self._write(case, IfMatch=etag)
                return self._public(case)
            except Conflict:
                continue
        raise Conflict(case_id)

    def add_note(self, case_id, text, actor, limit=5, tries=3):
        """Reporter's update for the crew ("moved to the bus stop"). Keeps the state; refused once the case is closed."""
        for _ in range(tries):
            case, etag = self._read(case_id)
            if case is None or case["state"] in CLOSED:
                raise InvalidTransition(f"{case and case['state']}: no notes on a closed case")
            notes = case.get("notes", [])
            if len(notes) >= limit:
                raise ValueError(f"at most {limit} updates per report")
            at = now()
            case.update(notes=notes + [{"at": at, "text": text}], updated_at=at)
            case["events"].append({"at": at, "to": "reporter note", "from": case["state"], "actor": actor})
            try:
                self._write(case, IfMatch=etag)
                return self._public(case)
            except Conflict:
                continue
        raise Conflict(case_id)

    def history(self, case_id):
        case, _ = self._read(case_id)
        return case["events"] if case else []

    def _read_all(self):
        """Every stored case, read in parallel (boto3 clients are thread-safe)."""
        ids = [obj["Key"][len(PREFIX):-len(".json")]
               for page in self.s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=PREFIX)
               for obj in page.get("Contents", [])]
        with ThreadPoolExecutor(16) as pool:
            return [case for case, _ in pool.map(self._read, ids) if case]

    def list_open(self):
        # shortcut: one GET per stored case (in parallel), fine for a few thousand; keep an index object if it grows
        return [self._public(c) for c in self._read_all() if c["state"] not in CLOSED]

    def all_cases(self):
        """Every case with its event log (morning report)."""
        return self._read_all()

    def create_case(self, report, actor):
        at = now()
        case = {**report, "case_id": uuid.uuid4().hex, "state": "reported",
                "created_at": at, "updated_at": at, "created_by": actor, "events": []}
        self._write(case, IfNoneMatch="*")
        return self._public(case)

    def get_case(self, case_id):
        case, _ = self._read(case_id)
        return self._public(case) if case else None
