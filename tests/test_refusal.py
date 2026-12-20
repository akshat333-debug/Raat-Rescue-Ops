"""Refusal: reason and blanket are logged; on a cold night a one-time re-check puts the case back in the queue (D-21, D-33)."""
import importlib
import importlib.util
import json
import os
import sys
import unittest

import boto3
from moto import mock_aws

from tests.test_api_roles import ev

REGION = "ap-southeast-2"


class FakeScheduler:  # stands in for EventBridge Scheduler; records what would be scheduled
    def __init__(self):
        self.made = []

    def create_schedule(self, **kw):
        self.made.append(kw)


@mock_aws
class RefusalTest(unittest.TestCase):
    def setUp(self):
        os.environ.update(DATA_BUCKET="rro-data", AWS_DEFAULT_REGION=REGION, ENRICH_FUNCTION="x",
                          RECHECK_FUNCTION_ARN="arn:fn", SCHEDULER_ROLE_ARN="arn:role")
        boto3.client("s3", region_name=REGION).create_bucket(
            Bucket="rro-data", CreateBucketConfiguration={"LocationConstraint": REGION})
        sys.path[:0] = ["backend", "backend/functions/api"]
        sys.modules.pop("app", None)
        self.app = importlib.import_module("app")
        self.app.SCHEDULER = self.sched = FakeScheduler()

    def tearDown(self):
        del sys.path[:2]

    def claimed_case(self, min_temp_c):
        S = self.app.S
        cid = S.create_case({"lat": 28.6, "lon": 77.2, "text": "t", "min_temp_c": min_temp_c}, actor="t")["case_id"]
        S.transition(cid, "triaged", actor="t")
        S.claim_case(cid, "van-7")
        return cid

    def recheck(self, cid):
        spec = importlib.util.spec_from_file_location("recheck", "backend/functions/recheck/app.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.S = self.app.S
        return mod.handler({"case_id": cid}, None)

    def refuse(self, cid):
        return self.app.handler(ev("POST /cases/{id}/transition", "van-7", "[crew]", cid,
                                   {"to": "refused", "reason": "afraid of theft", "blanket": True}), None)

    def test_scheduler_outage_retries_the_original_deadline(self):
        from botocore.exceptions import EndpointConnectionError
        from unittest.mock import patch
        cid = self.claimed_case(6)
        with patch.object(self.sched, "create_schedule", side_effect=EndpointConnectionError(endpoint_url="test")):
            self.assertEqual(self.refuse(cid)["statusCode"], 200)
        c = self.app.S.get_case(cid)
        self.assertTrue(c["recheck_due"])
        self.assertTrue(c["blanket_given"])
        self.app.handler({"repair": True}, None)
        self.assertEqual(self.app.S.get_case(cid)["state"], "recheck_scheduled")
        self.assertIn(c["recheck_due"][:19], self.sched.made[0]["ScheduleExpression"])
        self.app.handler({"repair": True}, None)
        self.assertEqual(len(self.sched.made), 1)

    def test_overdue_timer_is_recovered_once(self):
        cid = self.claimed_case(6)
        self.refuse(cid)
        self.app.S.enrich(cid, {"recheck_due": "2020-01-01T00:00:00+00:00"}, "rules")
        self.app.handler({"repair": True}, None)
        self.assertEqual(self.app.S.get_case(cid)["state"], "triaged")
        self.assertEqual(self.recheck(cid)["skipped"], "triaged")

    def test_cold_night_schedules_a_recheck(self):
        cid = self.claimed_case(7.5)
        self.assertEqual(self.refuse(cid)["statusCode"], 200)
        c = self.app.S.get_case(cid)
        self.assertEqual(c["state"], "recheck_scheduled")
        self.assertTrue(c["blanket_given"])
        self.assertEqual(len(self.sched.made), 1)
        self.assertEqual(json.loads(self.sched.made[0]["Target"]["Input"]), {"case_id": cid, "due": c["recheck_due"]})
        self.assertTrue(self.sched.made[0]["ScheduleExpression"].startswith("at("))

    def test_mild_night_leaves_it_refused(self):
        cid = self.claimed_case(12.0)
        self.refuse(cid)
        self.assertEqual(self.app.S.get_case(cid)["state"], "refused")
        self.assertEqual(self.sched.made, [])

    def test_refusal_reason_is_in_the_history(self):
        cid = self.claimed_case(7.5)
        self.refuse(cid)
        refused = [e for e in self.app.S.history(cid) if e["to"] == "refused"]
        self.assertEqual(refused[0]["reason"], "afraid of theft")

    def test_recheck_puts_the_case_back_in_the_queue(self):
        cid = self.claimed_case(7.5)
        self.refuse(cid)
        self.recheck(cid)
        self.assertEqual(self.app.S.get_case(cid)["state"], "triaged")

    def test_recheck_of_a_case_someone_already_closed_does_nothing(self):
        cid = self.claimed_case(7.5)
        self.refuse(cid)
        self.app.S.transition(cid, "triaged", actor="coord-1")
        self.app.S.transition(cid, "cancelled", actor="coord-1")
        self.recheck(cid)
        self.assertEqual(self.app.S.get_case(cid)["state"], "cancelled")


if __name__ == "__main__":
    unittest.main()
