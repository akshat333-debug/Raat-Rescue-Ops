"""Case store: every case change is a conditional write plus an audit event, in one transaction."""
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from boto3.dynamodb.conditions import Attr, Key

def now():
    return datetime.now(timezone.utc).isoformat()


def _ddb_safe(d):
    # DynamoDB rejects floats
    return {k: Decimal(str(v)) if isinstance(v, float) else v for k, v in d.items()}


def create_tables(ddb, cases_table, events_table):
    """Same key schema as backend/template.yaml (used by tests and local runs)."""
    ddb.create_table(TableName=cases_table, BillingMode="PAY_PER_REQUEST",
                     KeySchema=[{"AttributeName": "case_id", "KeyType": "HASH"}],
                     AttributeDefinitions=[{"AttributeName": "case_id", "AttributeType": "S"}])
    ddb.create_table(TableName=events_table, BillingMode="PAY_PER_REQUEST",
                     KeySchema=[{"AttributeName": "case_id", "KeyType": "HASH"},
                                {"AttributeName": "at", "KeyType": "RANGE"}],
                     AttributeDefinitions=[{"AttributeName": "case_id", "AttributeType": "S"},
                                           {"AttributeName": "at", "AttributeType": "S"}])


class Conflict(Exception):
    """The case was not in the expected state (someone else changed it first)."""


class InvalidTransition(Exception):
    """The requested state change is not allowed by the case state machine."""


CLAIMABLE = ("reported", "triaged")
CLOSED = ("delivered", "duplicate", "cancelled")

# to_state -> states it may come from (project.md section 5). Claim goes through claim_case.
ALLOWED_FROM = {
    "triaged": ("reported", "recheck_scheduled"),
    "en_route": ("claimed",),
    "picked_up": ("en_route",),
    "delivered": ("picked_up", "rerouted"),
    "refused": ("claimed", "en_route"),
    "recheck_scheduled": ("refused",),
    "denied_at_shelter": ("picked_up", "rerouted"),
    "rerouted": ("denied_at_shelter",),
    "duplicate": ("reported", "triaged"),
    "cancelled": ("reported", "triaged", "claimed", "en_route"),
}


class CaseStore:
    def __init__(self, ddb, cases_table, events_table):
        self.cases = ddb.Table(cases_table)
        self.events = ddb.Table(events_table)
        self.client = ddb.meta.client  # resource client: takes plain Python values, serializes itself

    def _move(self, case_id, from_states, to_state, actor, extra=None, reason=None):
        """Atomically: case state must be one of from_states -> set to_state (+extra), and log an event."""
        at = now()
        sets = {"state": to_state, "updated_at": at, **(extra or {})}
        names = {f"#{k}": k for k in sets}
        values = {f":{k}": v for k, v in sets.items()}
        values.update({f":from{i}": s for i, s in enumerate(from_states)})
        cond = " OR ".join(f"#state = :from{i}" for i in range(len(from_states)))
        names["#state"] = "state"
        event = {"case_id": case_id, "at": f"{at}#{uuid.uuid4().hex[:6]}", "to": to_state,
                 "from": "|".join(from_states), "actor": actor, **({"reason": reason} if reason else {})}
        try:
            self.client.transact_write_items(TransactItems=[
                {"Update": {"TableName": self.cases.name, "Key": {"case_id": case_id},
                            "UpdateExpression": "SET " + ", ".join(f"#{k} = :{k}" for k in sets),
                            "ConditionExpression": cond, "ExpressionAttributeNames": names,
                            "ExpressionAttributeValues": values}},
                {"Put": {"TableName": self.events.name,
                         "Item": event}},
            ])
        except self.client.exceptions.TransactionCanceledException as e:
            raise Conflict(f"{case_id}: not in {from_states}") from e
        return self.get_case(case_id)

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

    def history(self, case_id):
        return self.events.query(KeyConditionExpression=Key("case_id").eq(case_id))["Items"]

    def list_open(self):
        # shortcut: full scan, fine for a few hundred cases a night; add a state GSI if it grows
        items, kw = [], {"FilterExpression": ~Attr("state").is_in(list(CLOSED))}
        while True:
            page = self.cases.scan(**kw)
            items += page["Items"]
            if "LastEvaluatedKey" not in page:
                return items
            kw["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def create_case(self, report, actor):
        case = _ddb_safe({**report, "case_id": uuid.uuid4().hex, "state": "reported",
                          "created_at": now(), "updated_at": now(), "created_by": actor})
        self.cases.put_item(Item=case, ConditionExpression="attribute_not_exists(case_id)")
        return case

    def get_case(self, case_id):
        return self.cases.get_item(Key={"case_id": case_id}).get("Item")
