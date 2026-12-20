"""Public tracking: the spotter who reported sees the case move, and nothing private about the person."""
import importlib
import json
import os
import sys
import unittest

import boto3
from moto import mock_aws


@mock_aws
class TrackTest(unittest.TestCase):
    def setUp(self):
        os.environ.update(DATA_BUCKET="rro-data", AWS_DEFAULT_REGION="ap-southeast-2", ENRICH_FUNCTION="x")
        boto3.client("s3").create_bucket(Bucket="rro-data", CreateBucketConfiguration={"LocationConstraint": "ap-southeast-2"})
        sys.path[:0] = ["backend", "backend/functions/api"]
        sys.modules.pop("app", None)
        self.app = importlib.import_module("app")

    def tearDown(self):
        del sys.path[:2]

    def track(self, cid):
        return self.app.handler({"routeKey": "GET /track/{id}", "pathParameters": {"id": cid}}, None)

    def test_shows_state_and_shelter_name_only(self):
        c = self.app.S.create_case({"lat": 28.6, "lon": 77.2, "text": "budhe baba", "location_source": "gps"}, actor="public:x")
        self.app.S.enrich(c["case_id"], {"destination": {"name": "Raza Bazar", "lat": 28.62, "lon": 77.2}}, actor="rules")
        r = self.track(c["case_id"])
        self.assertEqual(r["statusCode"], 200)
        body = json.loads(r["body"])
        self.assertEqual(body["state"], "triaged")
        self.assertEqual(body["shelter"], "Raza Bazar")
        self.assertEqual(set(body), {"state", "shelter", "updated_at", "times", "held"})  # no text, place, photo or crew
        self.assertIs(body["held"], False)

    def test_held_is_true_only_while_an_app_hold_is_active(self):
        import time
        S = self.app.S
        cid = S.create_case({"lat": 28.6, "lon": 77.2}, actor="public:x")["case_id"]
        S.enrich(cid, {"destination": {"shelter_id": "741", "name": "Test"}, "hold": {"until": int(time.time()) + 600, "count": 1}}, actor="rules")
        self.assertIs(json.loads(self.track(cid)["body"])["held"], True)
        S.enrich(cid, {"hold": {"until": int(time.time()) - 1, "count": 1}}, actor="rules")
        self.assertIs(json.loads(self.track(cid)["body"])["held"], False)

    def test_public_times_exclude_private_notes_and_reset_on_release(self):
        S = self.app.S
        cid = S.create_case({}, "t")["case_id"]
        S.claim_case(cid, "van-7")
        S.add_note(cid, "sample", "t")
        self.assertEqual(set(json.loads(self.track(cid)["body"])["times"]), {"reported", "claimed"})
        S.transition(cid, "triaged", "t")
        self.assertEqual(set(json.loads(self.track(cid)["body"])["times"]), {"reported", "triaged"})

    def test_unknown_or_malformed_id_is_404(self):
        self.assertEqual(self.track("0" * 32)["statusCode"], 404)
        self.assertEqual(self.track("../shelters")["statusCode"], 404)

    def withdraw(self, cid, reason="they left"):
        return self.app.handler({"routeKey": "POST /track/{id}/withdraw", "pathParameters": {"id": cid},
                                 "body": json.dumps({"reason": reason})}, None)

    def test_reporter_can_withdraw_before_a_van_takes_it(self):
        c = self.app.S.create_case({"lat": 28.6, "lon": 77.2, "text": "t"}, actor="public:x")
        self.assertEqual(self.withdraw(c["case_id"])["statusCode"], 200)
        case = self.app.S.get_case(c["case_id"])
        self.assertEqual(case["state"], "cancelled")
        self.assertIn("reporter", self.app.S.history(c["case_id"])[-1]["reason"])

    def test_reporter_cannot_withdraw_once_a_van_is_on_it(self):
        c = self.app.S.create_case({"lat": 28.6, "lon": 77.2, "text": "t"}, actor="public:x")
        self.app.S.claim_case(c["case_id"], crew_id="van-7")
        self.assertEqual(self.withdraw(c["case_id"])["statusCode"], 409)
        self.assertEqual(self.withdraw("0" * 32)["statusCode"], 404)


if __name__ == "__main__":
    unittest.main()
