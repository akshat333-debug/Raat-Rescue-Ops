"""Caretaker says "can't take": the case is re-routed to the next suitable shelter and the denial is logged (D-32)."""
import importlib
import json
import os
import sys
import unittest

import boto3
from moto import mock_aws

from tests.test_api_roles import ev

REGION = "ap-southeast-2"
SHELTERS = {  # three General shelters east of the case, nearest first
    "001": {"shelter_id": "001", "name": "Near", "purpose": "General", "lat": 28.60, "lon": 77.21, "spare_beds": 5, "night_date": "2026-12-16"},
    "002": {"shelter_id": "002", "name": "Middle", "purpose": "General", "lat": 28.60, "lon": 77.23, "spare_beds": 5, "night_date": "2026-12-16"},
    "003": {"shelter_id": "003", "name": "Far", "purpose": "General", "lat": 28.60, "lon": 77.25, "spare_beds": 5, "night_date": "2026-12-16"},
}


class FakeRoutes:  # stands in for Amazon Location: road minutes grow with longitude difference
    def calculate_route_matrix(self, Origins, Destinations, **_):
        row = lambda o: [{"Duration": abs(o["Position"][0] - d["Position"][0]) * 6000 + 60} for d in Destinations]
        return {"RouteMatrix": [row(o) for o in Origins]}


@mock_aws
class RerouteTest(unittest.TestCase):
    def setUp(self):
        os.environ.update(DATA_BUCKET="rro-data", AWS_DEFAULT_REGION=REGION, ENRICH_FUNCTION="x")
        s3 = boto3.client("s3", region_name=REGION)
        s3.create_bucket(Bucket="rro-data", CreateBucketConfiguration={"LocationConstraint": REGION})
        s3.put_object(Bucket="rro-data", Key="shelters.json", Body=json.dumps(SHELTERS).encode())
        sys.path[:0] = ["backend", "backend/functions/api"]
        sys.modules.pop("app", None)
        self.app = importlib.import_module("app")
        self.app.ROUTES = FakeRoutes()
        S = self.app.S
        self.cid = S.create_case({"lat": 28.60, "lon": 77.20, "text": "t", "count": 1, "gender": "male"}, actor="t")["case_id"]
        S.transition(self.cid, "triaged", actor="t")
        S.claim_case(self.cid, "van-7")
        self.app.handler(ev("POST /cases/{id}/destination", "van-7", "[crew]", self.cid), None)
        for to in ("en_route", "picked_up"):
            S.transition(self.cid, to, actor="van-7")

    def tearDown(self):
        del sys.path[:2]

    def deny(self, reason="full"):  # sent by the caretaker of the shelter the case is heading to
        sid = self.app.S.get_case(self.cid)["destination"]["shelter_id"]
        self.app.S3.put_object(Bucket="rro-data", Key="staff/care-1.json", Body=json.dumps({"shelter_id": sid}).encode())
        return self.app.handler(ev("POST /cases/{id}/transition", "care-1", "[caretaker]", self.cid,
                                   {"to": "denied_at_shelter", "reason": reason}), None)

    def test_first_pick_is_the_nearest_with_the_next_as_backup(self):
        c = self.app.S.get_case(self.cid)
        self.assertEqual((c["destination"]["name"], c["backup"]["name"]), ("Near", "Middle"))

    def test_cant_take_moves_the_case_to_the_backup(self):
        self.assertEqual(self.deny()["statusCode"], 200)
        c = self.app.S.get_case(self.cid)
        self.assertEqual(c["state"], "rerouted")
        self.assertEqual((c["destination"]["name"], c["backup"]["name"]), ("Middle", "Far"))
        self.assertEqual(c["denied_shelters"], [{"shelter_id": "001", "name": "Near", "reason": "full"}])

    def test_new_road_time_is_from_the_shelter_that_said_no(self):
        # the van is now at Near (lon 77.21), not at the pickup spot (77.20): Middle (77.23) is 3 min away, not 4
        self.deny()
        self.assertAlmostEqual(self.app.S.get_case(self.cid)["destination"]["road_minutes"], 3.0, places=1)

    def test_denial_and_reroute_are_in_the_history(self):
        self.deny("no ID")
        steps = [(e["to"], e.get("reason")) for e in self.app.S.history(self.cid)][-3:]
        self.assertEqual(steps[0], ("denied_at_shelter", "no ID"))
        self.assertEqual(steps[-1][0], "rerouted")

    def test_when_every_shelter_said_no_the_case_waits_for_the_coordinator(self):
        for _ in range(3):
            self.deny()
        c = self.app.S.get_case(self.cid)
        self.assertEqual(c["state"], "denied_at_shelter")
        self.assertEqual(len(c["denied_shelters"]), 3)


if __name__ == "__main__":
    unittest.main()
