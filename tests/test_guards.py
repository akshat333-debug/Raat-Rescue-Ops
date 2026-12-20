"""Guards for the public demo: daily spend caps, caretakers bound to their shelter, demo top-up, refusal note."""
import importlib
import json
import os
import sys
import unittest

import boto3
from moto import mock_aws

from tests.test_api_roles import REGION, ev


class FakeLambda:
    def __init__(self):
        self.calls = []

    def invoke(self, **kw):
        self.calls.append(kw)


@mock_aws
class GuardsTest(unittest.TestCase):
    def setUp(self):
        os.environ.update(DATA_BUCKET="rro-data", AWS_DEFAULT_REGION=REGION, ENRICH_FUNCTION="x")
        self.s3 = boto3.client("s3", region_name=REGION)
        self.s3.create_bucket(Bucket="rro-data", CreateBucketConfiguration={"LocationConstraint": REGION})
        self.s3.put_object(Bucket="rro-data", Key="shelters.json",
                           Body=json.dumps({"042": {"shelter_id": "042", "name": "A"}, "077": {"shelter_id": "077", "name": "B"}}).encode())
        sys.path[:0] = ["backend", "backend/functions/api"]
        sys.modules.pop("app", None)
        self.app = importlib.import_module("app")
        self.app.LAMBDA = self.lam = FakeLambda()
        self.geocode = self.app.geo.geocode
        self.app.geo.geocode = lambda *a, **k: (28.6, 77.2, "Somewhere, Delhi")

    def tearDown(self):
        self.app.geo.geocode = self.geocode
        del sys.path[:2]

    def call(self, *a, **k):
        r = self.app.handler(ev(*a, **k), None)
        return r["statusCode"], json.loads(r["body"])

    def heading_to(self, sid):
        S = self.app.S
        cid = S.create_case({"lat": 28.6, "lon": 77.2, "text": "t"}, actor="t")["case_id"]
        S.transition(cid, "triaged", actor="t")
        S.claim_case(cid, "van-7")
        for to in ("en_route", "picked_up"):
            S.transition(cid, to, actor="van-7")
        S.enrich(cid, {"destination": {"shelter_id": sid, "name": "X"}}, actor="rules")
        return cid

    def test_daily_cap_stops_public_reports(self):
        self.app.quota.LIMITS["public_report"] = 2
        body = {"lat": 28.6, "lon": 77.2, "text": "budhe baba"}
        codes = [self.call("POST /cases", body=body)[0] for _ in range(3)]
        self.assertEqual(codes, [201, 201, 429])

    def test_caretaker_acts_only_for_the_assigned_shelter(self):
        cid = self.heading_to("042")
        deliver = lambda: self.call("POST /cases/{id}/transition", "care-1", "[caretaker]", cid, {"to": "delivered"})[0]
        self.assertEqual(deliver(), 403)  # not assigned yet
        assign = lambda who, sid: self.app.handler({**ev("POST /staff/{user}/shelter", who, "[caretaker]" if who == "care-1" else "[coordinator]",
                                                         body={"shelter_id": sid}), "pathParameters": {"user": "care-1"}}, None)["statusCode"]
        self.assertEqual(assign("care-1", "042"), 403)  # a caretaker cannot assign themselves
        self.assertEqual(assign("coord-1", "999"), 400)  # unknown shelter
        self.assertEqual(assign("coord-1", "077"), 200)
        self.assertEqual(deliver(), 403)  # assigned elsewhere
        self.assertEqual(self.call("GET /me", "care-1", "[caretaker]")[1]["shelter_id"], "077")
        self.assertEqual(assign("coord-1", "042"), 200)
        self.assertEqual(deliver(), 200)

    def test_failed_invocation_recovers_once_even_if_claimed(self):
        from botocore.exceptions import EndpointConnectionError
        from unittest.mock import patch
        with patch.object(self.lam, "invoke", side_effect=EndpointConnectionError(endpoint_url="test")):
            code, c = self.call("POST /cases", body={"lat":28.6, "lon":77.2, "text":"sample"})
        self.assertEqual(code, 201)
        self.app.S.claim_case(c["case_id"], "van-7")
        self.app.handler({"repair":True}, None)
        self.app.handler({"repair":True}, None)
        self.assertEqual(len(self.lam.calls), 1)
        self.assertEqual(self.app.S.get_case(c["case_id"])["state"], "claimed")

    def test_top_up_keeps_two_staged_cases_waiting(self):
        self.assertEqual(self.app.handler({}, None), {"added": 2, "retired": 0})
        self.assertEqual(self.app.handler({}, None), {"added": 0, "retired": 0})
        waiting = [c for c in self.app.S.list_open() if c["text"].startswith("DEMO staged")]
        self.app.S.transition(waiting[0]["case_id"], "cancelled", actor="coord-1")
        self.assertEqual(self.app.handler({}, None), {"added": 1, "retired": 0})
        self.assertEqual(len(self.lam.calls), 3)  # each new case goes to enrichment

    def test_top_up_replaces_its_own_stale_cases_only(self):
        self.app.handler({}, None)
        judge = self.app.S.create_case({"lat": 28.6, "lon": 77.2, "text": "DEMO staged: judge"}, actor="spotter")
        self.app.DEMO_MAX_AGE_S = -1  # every case counts as stale
        self.assertEqual(self.app.handler({}, None), {"added": 2, "retired": 2})
        open_ids = {c["case_id"] for c in self.app.S.list_open()}
        self.assertIn(judge["case_id"], open_ids)  # a judge's own report is never retired
        self.assertEqual(len(open_ids), 3)

    def test_mild_night_refusal_says_why_there_is_no_recheck(self):
        S = self.app.S
        cid = S.create_case({"lat": 28.6, "lon": 77.2, "text": "t", "min_temp_c": 11.4}, actor="t")["case_id"]
        S.transition(cid, "triaged", actor="t")
        S.claim_case(cid, "van-7")
        _, out = self.call("POST /cases/{id}/transition", "van-7", "[crew]", cid, {"to": "refused", "blanket": True})
        self.assertEqual(out["state"], "refused")
        self.assertEqual(out["recheck_note"], "No re-check: tonight's low 11.4°C is not below 10°C")


if __name__ == "__main__":
    unittest.main()
