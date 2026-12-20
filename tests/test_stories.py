"""User stories added on Dec 19: a caretaker tells the system how many beds are free now; a reporter sends the van an update."""
import importlib
import json
import os
import sys
import unittest

import boto3
from moto import mock_aws

from tests.test_api_roles import ev

REGION = "ap-southeast-2"
SHELTERS = {"042": {"shelter_id": "042", "name": "A", "purpose": "General", "lat": 28.6, "lon": 77.2,
                    "spare_beds": 0, "night_date": "2026-12-10"}}


@mock_aws
class StoriesTest(unittest.TestCase):
    def setUp(self):
        os.environ.update(DATA_BUCKET="rro-data", AWS_DEFAULT_REGION=REGION, ENRICH_FUNCTION="x")
        s3 = boto3.client("s3", region_name=REGION)
        s3.create_bucket(Bucket="rro-data", CreateBucketConfiguration={"LocationConstraint": REGION})
        s3.put_object(Bucket="rro-data", Key="shelters.json", Body=json.dumps(SHELTERS).encode())
        s3.put_object(Bucket="rro-data", Key="staff/care-1.json", Body=b'{"shelter_id": "042"}')
        s3.put_object(Bucket="rro-data", Key="staff/care-2.json", Body=b'{"shelter_id": "099"}')
        sys.path[:0] = ["backend", "backend/functions/api"]
        sys.modules.pop("app", None)
        self.app = importlib.import_module("app")
        self.cid = self.app.S.create_case({"lat": 28.6, "lon": 77.2, "text": "t"}, actor="public:x")["case_id"]

    def tearDown(self):
        del sys.path[:2]

    def call(self, *a, **k):
        r = self.app.handler(ev(*a, **k), None)
        return r["statusCode"], json.loads(r["body"])

    def beds(self, user, groups, n, sid="042"):
        return self.call("POST /shelters/{id}/beds", user, groups, sid, {"spare_beds": n})[0]

    def test_old_bed_counts_are_unknown_on_the_public_screen(self):
        self.assertIsNone(self.call("GET /shelters")[1][0]["spare_beds"])

    def test_caretaker_sets_tonights_free_beds_for_own_shelter_only(self):
        self.assertEqual(self.beds("care-2", "[caretaker]", 5), 403)
        self.assertEqual(self.beds(None, "", 5), 403)
        self.assertEqual(self.beds("care-1", "[caretaker]", -1), 400)
        self.assertEqual(self.beds("care-1", "[caretaker]", 7), 200)
        s = next(x for x in self.call("GET /shelters")[1] if x["shelter_id"] == "042")
        self.assertEqual(s["spare_beds"], 7)
        self.assertEqual(s["beds_from"], "shelter")
        self.assertEqual(s["night_date"], self.app.datetime.now(self.app.IST).date().isoformat())  # fresh for the rules

    def test_reporter_note_reaches_the_crew_until_the_case_closes(self):
        note = lambda text: self.app.handler({"routeKey": "POST /track/{id}/note", "pathParameters": {"id": self.cid},
                                              "body": json.dumps({"text": text})}, None)["statusCode"]
        self.assertEqual(note("  "), 400)
        self.assertEqual(note("moved to the bus stop opposite"), 200)
        case = self.call("GET /cases/{id}", "van-7", "[crew]", self.cid)[1]
        self.assertEqual(case["notes"][0]["text"], "moved to the bus stop opposite")
        self.assertEqual(case["state"], "reported")  # a note does not triage the case
        for i in range(4):
            note(f"n{i}")
        self.assertEqual(note("one too many"), 400)
        self.app.S.transition(self.cid, "cancelled", actor="t")
        self.assertEqual(note("late"), 409)


if __name__ == "__main__":
    unittest.main()
