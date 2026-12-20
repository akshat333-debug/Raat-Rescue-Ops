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

    def test_unreachable_roads_do_not_become_destinations(self):
        self.app.ROUTES.calculate_route_matrix = lambda **kw: {
            "RouteMatrix": [[{"Error": "NoRoute", "Duration": 0}, {}, {"Duration": 300}]]}
        pick = self.app._pick(self.app.S.get_case(self.cid))
        self.assertEqual(pick["destination"]["name"], "Far")
        self.assertIsNone(pick["backup"])
        self.app.ROUTES.calculate_route_matrix = lambda **kw: {"RouteMatrix": [[{}, {}]]}
        self.deny()
        self.assertEqual(self.app.S.get_case(self.cid)["state"], "denied_at_shelter")

    def test_no_seats_reused_after_denial(self):
        for _ in range(3):
            self.deny()
        s = self.app.S
        cid = s.create_case({"lat": 28.6, "lon": 77.22, "count": 6}, "t")["case_id"]
        self.assertEqual(self.app.ops.van_pairs(s.list_open(), ["van-7"]), [])
        s.claim_case(cid, "van-7")
        route = self.app._route("van-7", {"lat": 28.6, "lon": 77.2})
        self.assertEqual(route["left_for_another_van"], [cid])
        self.assertEqual(route["order"], [])

    def test_known_full_shelter_excluded_before_distance_cutoff(self):
        self.app.NEAREST = 1
        self.app.handler(ev("POST /shelters/{id}/beds", "c", "[coordinator]", "001", {"spare_beds": 0}), None)
        self.assertEqual(self.app._pick(self.app.S.get_case(self.cid))["destination"]["name"], "Middle")

    def confirm(self, cid, count=1):
        return self.app.handler(ev("POST /cases/{id}/confirm", "van-7", "[crew]", cid,
                                   {"shelter_id": "001", "count": count, "purpose": "General"}), None)

    def test_last_bed_is_exclusive_and_released_on_denial(self):
        S = self.app.S
        self.app.handler(ev("POST /shelters/{id}/beds", "c", "[coordinator]", "001", {"spare_beds": 1}), None)
        other = S.create_case({"lat": 28.6, "lon": 77.2}, "t")["case_id"]
        S.claim_case(other, "van-7")
        self.app._destination(other, "van-7")
        self.assertEqual(self.confirm(self.cid)["statusCode"], 200)
        self.assertEqual(self.confirm(other)["statusCode"], 409)
        self.deny()
        self.assertEqual(self.confirm(other)["statusCode"], 200)
        self.app.handler(ev("POST /cases/{id}/transition", "van-7", "[crew]", other, {"to":"triaged"}), None)
        self.assertEqual(self.app._shelters()[0]["spare_beds"], 1)

    def test_hold_expires_and_delivery_consumes_space(self):
        from unittest.mock import patch
        self.app.handler(ev("POST /shelters/{id}/beds", "c", "[coordinator]", "001", {"spare_beds": 2}), None)
        self.assertEqual(self.confirm(self.cid, 2)["statusCode"], 200)
        self.assertEqual(self.app._shelters()[0]["spare_beds"], 0)
        with patch.object(self.app.beds, "clock", return_value=9999999999):
            self.assertEqual(self.app._shelters()[0]["spare_beds"], 2)
        r = self.app.handler(ev("POST /cases/{id}/transition", "c", "[coordinator]", self.cid, {"to":"delivered"}), None)
        self.assertEqual(r["statusCode"], 200)
        self.assertEqual(self.app._shelters()[0]["spare_beds"], 0)

    def test_confirm_requires_correct_shelter_and_crew(self):
        self.assertEqual(self.confirm(self.cid, 0)["statusCode"], 400)
        self.assertEqual(self.app.handler(ev("POST /cases/{id}/confirm", "van-9", "[crew]", self.cid), None)["statusCode"], 403)
        self.assertEqual(self.app.handler(ev("POST /cases/{id}/confirm", "van-7", "[crew]", self.cid,
                         {"shelter_id":"001","count":1,"purpose":"Families"}), None)["statusCode"], 409)

    def test_recount_keeps_existing_holds_and_cancellation_releases_them(self):
        def recount(n):
            return self.app.handler(ev("POST /shelters/{id}/beds", "c", "[coordinator]", "001", {"spare_beds": n}), None)
        recount(2)
        self.assertEqual(self.confirm(self.cid, 2)["statusCode"], 200)
        self.assertEqual(json.loads(recount(3)["body"])["spare_beds"], 1)
        self.assertEqual(self.app._shelters()[0]["spare_beds"], 1)
        self.app.handler(ev("POST /cases/{id}/transition", "c", "[coordinator]", self.cid, {"to":"cancelled"}), None)
        self.assertEqual(self.app._shelters()[0]["spare_beds"], 3)

    def test_search_expands_when_first_batch_unreachable(self):
        self.app.NEAREST = 1
        self.app.ROUTES.calculate_route_matrix = lambda **kw: {
            "RouteMatrix": [[{} if kw["Destinations"][0]["Position"][0] == 77.21 else {"Duration": 120}]]}
        self.assertEqual(self.app._pick(self.app.S.get_case(self.cid))["destination"]["name"], "Middle")

    def test_first_pick_is_the_nearest_with_the_next_as_backup(self):
        c = self.app.S.get_case(self.cid)
        self.assertEqual((c["destination"]["name"], c["backup"]["name"]), ("Near", "Middle"))

    def test_same_name_reroute_changes_tracker_and_history_by_id(self):
        catalog = {**SHELTERS, "002": {**SHELTERS["002"], "name": "Near"}}
        self.app.S3.put_object(Bucket="rro-data", Key="shelters.json", Body=json.dumps(catalog).encode())
        store = self.app.S
        self.assertEqual(store.tracking(self.cid)["shelter"], "DUSIB 001 · Near")
        self.assertEqual(self.deny()["statusCode"], 200)
        self.assertEqual(store.get_case(self.cid)["denied_shelters"][0]["shelter_id"], "001")
        self.assertEqual(store.tracking(self.cid)["shelter"], "DUSIB 002 · Near")
        self.assertIn("shelter chosen: DUSIB 002 · Near", [e["to"] for e in store.history(self.cid)])

    def test_cant_take_moves_the_case_to_the_backup(self):
        self.assertEqual(self.deny()["statusCode"], 200)
        c = self.app.S.get_case(self.cid)
        self.assertEqual(c["state"], "rerouted")
        self.assertEqual((c["destination"]["name"], c["backup"]["name"]), ("Middle", "Far"))
        self.assertEqual(c["denied_shelters"], [{"shelter_id": "001", "name": "Near", "reason": "full"}])

    def test_routing_outage_keeps_denial_and_allows_retry_from_that_shelter(self):
        from botocore.exceptions import EndpointConnectionError
        def unavailable(**kw):
            raise EndpointConnectionError(endpoint_url="test")
        self.app.ROUTES.calculate_route_matrix = unavailable
        self.assertEqual(self.deny()["statusCode"], 200)
        c = self.app.S.get_case(self.cid)
        self.assertEqual(c["state"], "denied_at_shelter")
        self.assertIsNone(c.get("destination"))
        self.assertEqual(c["denied_shelters"][0]["shelter_id"], "001")
        self.app.ROUTES = FakeRoutes()
        result = self.app.handler(ev("POST /cases/{id}/destination", "van-7", "[crew]", self.cid), None)
        self.assertEqual(result["statusCode"], 200)
        c = self.app.S.get_case(self.cid)
        self.assertEqual((c["state"], c["destination"]["name"], c["destination"]["road_minutes"]),
                         ("rerouted", "Middle", 3.0))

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
