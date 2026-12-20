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
        os.environ.update(DATA_BUCKET="rro-data", AWS_DEFAULT_REGION=REGION, ENRICH_FUNCTION="x", USER_POOL_ID="pool")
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
        cap = self.app.PER_IP["public_report"]
        codes = [self.app.handler(e(), None)["statusCode"] for _ in range(cap + 1)]
        self.assertEqual((codes[:cap].count(201), codes[cap]), (cap, 429))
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

    def test_caretaker_sees_only_people_heading_to_their_shelter(self):
        other = self.app.S.create_case({"lat": 28.6, "lon": 77.2, "text": "u"}, actor="public:y")["case_id"]
        key = f"cases/{self.cid}.json"
        case = json.loads(self.app.S3.get_object(Bucket="rro-data", Key=key)["Body"].read())
        case["destination"] = {"shelter_id": "030", "name": "s"}
        self.app.S3.put_object(Bucket="rro-data", Key=key, Body=json.dumps(case).encode())
        self.app.S3.put_object(Bucket="rro-data", Key="staff/care-1.json", Body=json.dumps({"shelter_id": "030"}).encode())
        seen = json.loads(self.app.handler(ev("GET /cases", "care-1", "[caretaker]"), None)["body"])
        self.assertEqual([c["case_id"] for c in seen], [self.cid])
        self.assertEqual(self.call("GET /cases/{id}", "care-1", "[caretaker]", self.cid), 200)
        self.assertEqual(self.call("GET /cases/{id}", "care-1", "[caretaker]", other), 403)
        self.assertEqual(self.call("GET /cases", "care-2", "[caretaker]"), 200)  # not assigned yet: sees nobody
        self.assertEqual(self.call("GET /cases", "vol-1", "[spotter]"), 403)

    def test_coordinator_can_only_hand_a_case_to_a_real_van(self):
        self.app.COGNITO = type("C", (), {"list_users_in_group": staticmethod(
            lambda **k: {"Users": [{"Username": "van-9"}]})})()
        self.assertEqual(self.call("POST /cases/{id}/claim", "c-1", "[coordinator]", self.cid, {"crew_id": "van-99"}), 400)
        self.assertEqual(self.call("POST /cases/{id}/claim", "c-1", "[coordinator]", self.cid, {"crew_id": "van-9"}), 200)

    def vans(self, *names):
        self.app.COGNITO = type("C", (), {"list_users_in_group": staticmethod(
            lambda **k: {"Users": [{"Username": n} for n in names]})})()

    def test_control_room_sees_each_van_and_its_load(self):
        self.vans("van-7", "van-9")
        self.call("POST /cases/{id}/claim", "c-1", "[coordinator]", self.cid, {"crew_id": "van-9"})
        r = self.app.handler(ev("GET /vans", "c-1", "[coordinator]"), None)
        self.assertEqual(json.loads(r["body"]), [{"van": "van-7", "cases": 0}, {"van": "van-9", "cases": 1}])
        self.assertEqual(self.call("GET /vans", "van-7", "[crew]"), 403)

    def test_control_room_cannot_take_a_case_as_if_it_were_a_van(self):
        self.vans("van-7")
        self.assertEqual(self.call("POST /cases/{id}/claim", "c-1", "[coordinator]", self.cid, {"crew_id": "c-1"}), 400)

    def test_a_report_sent_again_after_a_dropped_connection_is_made_once(self):
        self.app.LAMBDA = type("L", (), {"invoke": staticmethod(lambda **k: None)})()
        ref = "ab" * 16
        e = lambda: {**ev("POST /cases", body={"lat": 28.5672, "lon": 77.21, "text": "x", "case_id": ref}),
                     "requestContext": {"http": {"sourceIp": "203.0.113.5"}}}
        codes = [self.app.handler(e(), None)["statusCode"] for _ in range(2)]
        self.assertEqual(codes, [201, 200])
        self.assertEqual(self.app.S.get_case(ref)["text"], "x")
        self.assertTrue(self.app.quota.spend(self.app.S3, "rro-data", "ip-public_report-203.0.113.5",
                                             limit=2))  # only one of the two was counted
        bad = {**e(), "body": json.dumps({"lat": 28.5672, "lon": 77.21, "text": "x", "case_id": "../x"})}
        self.assertEqual(self.app.handler(bad, None)["statusCode"], 400)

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

    def test_only_control_room_closes_a_case_whose_person_left_the_van(self):
        self.call("POST /cases/{id}/claim", "van-7", "[crew]", self.cid)
        for to in ("en_route", "picked_up"):
            self.call("POST /cases/{id}/transition", "van-7", "[crew]", self.cid, {"to": to})
        self.assertEqual(self.call("POST /cases/{id}/transition", "van-7", "[crew]", self.cid, {"to": "cancelled"}), 403)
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


@mock_aws
class AddStaffTest(unittest.TestCase):
    """The control room adds van and caretaker logins itself (D-65); nobody can sign themselves up as staff."""
    def setUp(self):
        idp = boto3.client("cognito-idp", region_name=REGION)
        self.pool = idp.create_user_pool(PoolName="p", Policies={"PasswordPolicy": {
            "MinimumLength": 10, "RequireLowercase": True, "RequireNumbers": True,
            "RequireUppercase": False, "RequireSymbols": False}})["UserPool"]["Id"]
        for g in ("crew", "caretaker", "coordinator"):
            idp.create_group(UserPoolId=self.pool, GroupName=g)
        self.idp = idp
        os.environ.update(DATA_BUCKET="rro-data", AWS_DEFAULT_REGION=REGION, ENRICH_FUNCTION="x", USER_POOL_ID=self.pool)
        boto3.client("s3", region_name=REGION).create_bucket(
            Bucket="rro-data", CreateBucketConfiguration={"LocationConstraint": REGION})
        sys.path[:0] = ["backend", "backend/functions/api"]
        sys.modules.pop("app", None)
        self.app = importlib.import_module("app")

    def tearDown(self):
        del sys.path[:2]

    def add(self, body, groups="[coordinator]"):
        r = self.app.handler(ev("POST /staff", "c-1", groups, body=body), None)
        return r["statusCode"], json.loads(r["body"])

    def test_control_room_adds_a_van_with_a_one_time_password(self):
        code, out = self.add({"username": "van-11", "role": "crew"})
        self.assertEqual(code, 201)
        self.assertEqual(out["username"], "van-11")
        pw = out["temp_password"]
        self.assertTrue(len(pw) >= 10 and any(c.isdigit() for c in pw) and any(c.islower() for c in pw))
        u = self.idp.admin_get_user(UserPoolId=self.pool, Username="van-11")
        self.assertEqual(u["UserStatus"], "FORCE_CHANGE_PASSWORD")  # they choose their own at first sign-in
        groups = self.idp.admin_list_groups_for_user(UserPoolId=self.pool, Username="van-11")["Groups"]
        self.assertEqual([g["GroupName"] for g in groups], ["crew"])

    def test_public_demo_coordinator_cannot_provision_staff(self):
        event = ev("POST /staff", "coordinator-1", "[coordinator]", body={"username": "van-99", "role": "crew"})
        self.assertEqual(self.app.handler(event, None)["statusCode"], 403)

    def test_only_the_control_room_adds_staff(self):
        self.assertEqual(self.add({"username": "van-12", "role": "crew"}, groups="[crew]")[0], 403)
        self.assertEqual(self.add({"username": "van-12", "role": "crew"}, groups="")[0], 403)

    def test_no_new_coordinators_odd_names_or_taken_names(self):
        self.assertEqual(self.add({"username": "boss", "role": "coordinator"})[0], 400)
        self.assertEqual(self.add({"username": "Van 11!", "role": "crew"})[0], 400)
        self.assertEqual(self.add({"username": "care-2", "role": "caretaker"})[0], 201)
        self.assertEqual(self.add({"username": "care-2", "role": "crew"})[0], 409)
