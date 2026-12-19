"""Who may do what through the API (D-30). Calls the Lambda handler with the claims API Gateway would pass."""
import base64
import importlib
import json
import os
import sys
import unittest

import boto3
from moto import mock_aws

REGION = "ap-southeast-2"


def ev(route, user=None, groups="", cid=None, body=None):
    e = {"routeKey": route, "pathParameters": {"id": cid} if cid else {}, "body": json.dumps(body or {})}
    if user:
        e["requestContext"] = {"authorizer": {"jwt": {"claims": {"cognito:username": user, "cognito:groups": groups}}}}
    return e


@mock_aws
class RolesTest(unittest.TestCase):
    def setUp(self):
        os.environ.update(DATA_BUCKET="rro-data", AWS_DEFAULT_REGION=REGION, ENRICH_FUNCTION="x")
        boto3.client("s3", region_name=REGION).create_bucket(
            Bucket="rro-data", CreateBucketConfiguration={"LocationConstraint": REGION})
        sys.path[:0] = ["backend", "backend/functions/api"]
        sys.modules.pop("app", None)
        self.app = importlib.import_module("app")
        self.cid = self.app.S.create_case({"lat": 28.5672, "lon": 77.21, "text": "t"}, actor="public:x")["case_id"]
        self.app.S.transition(self.cid, "triaged", actor="t")

    def tearDown(self):
        del sys.path[:2]

    def call(self, *a, **k):
        return self.app.handler(ev(*a, **k), None)["statusCode"]

    def test_one_address_cannot_use_up_the_public_report_limit(self):
        e = lambda: {**ev("POST /cases", body={"lat": 28.5672, "lon": 77.21, "text": "x"}),
                     "requestContext": {"http": {"sourceIp": "203.0.113.9"}}}
        self.app.LAMBDA = type("L", (), {"invoke": staticmethod(lambda **k: None)})()
        codes = [self.app.handler(e(), None)["statusCode"] for _ in range(21)]
        self.assertEqual((codes[:20].count(201), codes[20]), (20, 429))
        bad = {**e(), "body": json.dumps({"lat": "x"})}
        self.assertEqual(self.app.handler(bad, None)["statusCode"], 400)  # rejected before any quota is spent

    def test_unknown_state_is_bad_input_and_base64_bodies_are_read(self):
        self.assertEqual(self.call("POST /cases/{id}/transition", "c-1", "[coordinator]", self.cid, {"to": "flying"}), 400)
        e = ev("POST /cases/{id}/transition", "c-1", "[coordinator]", self.cid)
        e.update(body=base64.b64encode(json.dumps({"to": "cancelled"}).encode()).decode(), isBase64Encoded=True)
        self.assertEqual(self.app.handler(e, None)["statusCode"], 200)

    def test_landmark_report_is_counted_before_the_paid_place_lookup(self):
        e = {**ev("POST /cases", body={"landmark": "x" * 201}), "requestContext": {"http": {"sourceIp": "203.0.113.7"}}}
        self.assertEqual(self.app.handler(e, None)["statusCode"], 400)
        self.assertFalse(self.app.quota.spend(self.app.S3, "rro-data", "ip-public_report-203.0.113.7", limit=1))

    def test_board_needs_a_staff_login(self):
        self.assertEqual(self.call("GET /cases"), 403)
        self.assertEqual(self.call("GET /cases", "van-7", "[crew]"), 200)

    def test_crew_claims_for_itself_whatever_the_body_says(self):
        self.call("POST /cases/{id}/claim", "van-7", "[crew]", self.cid, {"crew_id": "van-9"})
        self.assertEqual(self.app.S.get_case(self.cid)["crew_id"], "van-7")

    def test_caretaker_cannot_claim(self):
        self.assertEqual(self.call("POST /cases/{id}/claim", "care-1", "[caretaker]", self.cid), 403)

    def test_only_the_claiming_van_moves_its_case(self):
        self.call("POST /cases/{id}/claim", "van-7", "[crew]", self.cid)
        self.assertEqual(self.call("POST /cases/{id}/transition", "van-9", "[crew]", self.cid, {"to": "en_route"}), 403)
        self.assertEqual(self.call("POST /cases/{id}/transition", "van-7", "[crew]", self.cid, {"to": "en_route"}), 200)

    def test_crew_cannot_mark_delivered_but_caretaker_can(self):
        self.call("POST /cases/{id}/claim", "van-7", "[crew]", self.cid)
        for to in ("en_route", "picked_up"):
            self.call("POST /cases/{id}/transition", "van-7", "[crew]", self.cid, {"to": to})
        self.assertEqual(self.call("POST /cases/{id}/transition", "van-7", "[crew]", self.cid, {"to": "delivered"}), 403)
        self.app.S.enrich(self.cid, {"destination": {"shelter_id": "042", "name": "X"}}, actor="rules")
        self.app.S3.put_object(Bucket="rro-data", Key="staff/care-1.json", Body=b'{"shelter_id": "042"}')
        self.assertEqual(self.call("POST /cases/{id}/transition", "care-1", "[caretaker]", self.cid, {"to": "delivered"}), 200)

    def test_coordinator_can_cancel(self):
        self.assertEqual(self.call("POST /cases/{id}/transition", "coord-1", "[coordinator]", self.cid, {"to": "cancelled"}), 200)

    def test_another_van_cannot_set_the_destination(self):
        self.call("POST /cases/{id}/claim", "van-7", "[crew]", self.cid)
        self.assertEqual(self.call("POST /cases/{id}/destination", "van-9", "[crew]", self.cid), 403)

    def test_coordinator_can_cancel_a_refused_case(self):
        self.call("POST /cases/{id}/claim", "van-7", "[crew]", self.cid)
        self.app.S.enrich(self.cid, {"min_temp_c": 12.0}, actor="t")  # mild night: no re-check scheduled
        self.call("POST /cases/{id}/transition", "van-7", "[crew]", self.cid, {"to": "refused"})
        self.assertEqual(self.call("POST /cases/{id}/transition", "coord-1", "[coordinator]", self.cid, {"to": "cancelled"}), 200)

    def test_duplicate_must_point_at_another_open_case(self):
        other = self.app.S.create_case({"lat": 28.5672, "lon": 77.21, "text": "t2"}, actor="public:x")["case_id"]
        dup = lambda cid, of: self.call("POST /cases/{id}/transition", "coord-1", "[coordinator]", cid, {"to": "duplicate", "of": of})
        self.assertEqual(dup(self.cid, None), 400)
        self.assertEqual(dup(self.cid, self.cid), 400)
        self.assertEqual(dup(self.cid, other), 200)
        self.assertEqual(dup(other, self.cid), 400)  # the case it would point at is already closed
        self.assertIn(other, [e.get("reason", "") for e in self.app.S.history(self.cid)][-1])

    def test_report_from_outside_delhi_is_refused_with_a_hint(self):
        r = self.app.handler(ev("POST /cases", body={"lat": 22.72, "lon": 75.86, "text": "t"}), None)  # Indore
        self.assertEqual(r["statusCode"], 400)
        self.assertIn("landmark", r["body"])

    def test_van_can_give_back_or_close_not_found_only_while_on_its_way(self):
        t = lambda user, to, **b: self.call("POST /cases/{id}/transition", user, "[crew]", self.cid, {"to": to, **b})
        self.call("POST /cases/{id}/claim", "van-7", "[crew]", self.cid)
        self.assertEqual(t("van-9", "triaged"), 403)  # not their case
        self.assertEqual(t("van-7", "triaged", reason="van full"), 200)
        self.assertEqual(self.app.S.get_case(self.cid)["state"], "triaged")
        self.call("POST /cases/{id}/claim", "van-7", "[crew]", self.cid)
        t("van-7", "en_route")
        self.assertEqual(t("van-7", "cancelled", reason="not at the spot"), 200)

    def test_van_cannot_close_a_case_it_does_not_hold(self):
        # a waiting case: the van has not claimed it, so it may not close or re-queue it
        self.assertEqual(self.call("POST /cases/{id}/transition", "van-7", "[crew]", self.cid, {"to": "cancelled"}), 403)


if __name__ == "__main__":
    unittest.main()
