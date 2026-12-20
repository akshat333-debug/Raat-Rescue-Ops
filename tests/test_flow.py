"""Whole staged journey through the API handler, in an isolated moto bucket with fake road times:
report -> control room assigns a van -> crew holds space (app hold) -> pickup -> shelter says no ->
app suggests the next shelter (no hold yet) -> crew holds there -> that shelter's desk confirms arrival.
Checks every guard on the way and the bed ledger at the end."""
import json
import unittest
from unittest.mock import patch

from moto import mock_aws

from tests.test_api_roles import ev
from tests import test_reroute


@mock_aws
class FullJourneyTest(test_reroute.RerouteTest):  # reuses its isolated bucket, shelters and fake road times
    def call(self, route, user, groups, body=None, cid=None):
        r = self.app.handler(ev(route, user, groups, cid or self.case, body), None)
        return r["statusCode"], json.loads(r["body"])

    def desk(self, user, sid):
        self.app.S3.put_object(Bucket="rro-data", Key=f"staff/{user}.json", Body=json.dumps({"shelter_id": sid}).encode())

    def bed(self, sid):
        try:
            return json.loads(self.app.S3.get_object(Bucket="rro-data", Key=f"beds/{sid}.json")["Body"].read())
        except self.app.S3.exceptions.NoSuchKey:
            return {}

    def test_report_to_arrival_with_one_refusal(self):
        S, coord = self.app.S, ("coordinator-1", "[coordinator]")
        for sid in ("001", "002"):
            self.call("POST /shelters/{id}/beds", *coord, {"spare_beds": 3}, cid=sid)
        self.case = S.create_case({"lat": 28.60, "lon": 77.20, "text": "STAGED", "count": 1, "gender": "male"}, actor="t")["case_id"]
        S.transition(self.case, "triaged", actor="t")

        # control room assigns van-8; the server receipt is the claimed case itself
        with patch.object(self.app, "_vans", return_value={"van-7", "van-8"}):
            self.assertEqual(self.call("POST /cases/{id}/claim", *coord, {"crew_id": "van-9"})[0], 400)  # no such login
            code, claimed = self.call("POST /cases/{id}/claim", *coord, {"crew_id": "van-8"})
            self.assertEqual((code, claimed["state"], claimed["crew_id"]), (200, "claimed", "van-8"))
            self.assertEqual(self.call("POST /cases/{id}/claim", *coord, {"crew_id": "van-7"})[0], 409)  # no double claim

        van = ("van-8", "[crew]")
        code, c = self.call("POST /cases/{id}/destination", *van, {})
        first = c["destination"]["shelter_id"]
        self.assertEqual((code, first, c.get("hold")), (200, "001", None))
        hold = {"shelter_id": first, "count": 1, "purpose": "General"}
        self.assertEqual(self.call("POST /cases/{id}/confirm", "van-7", "[crew]", hold)[0], 403)  # not this van's case
        self.assertEqual(self.call("POST /cases/{id}/confirm", *van, {**hold, "shelter_id": "002"})[0], 409)  # stale shelter
        code, c = self.call("POST /cases/{id}/confirm", *van, hold)
        self.assertEqual((code, c["hold"]["count"], c["hold"]["shelter_id"]), (200, 1, "001"))
        self.assertIn(self.case, self.bed("001")["holds"])

        for to in ("en_route", "picked_up"):
            self.assertEqual(self.call("POST /cases/{id}/transition", *van, {"to": to})[0], 200)
        self.assertEqual(S.get_case(self.case)["hold"]["shelter_id"], "001")  # the hold rides along

        # the wrong desk cannot refuse; the right one can
        self.desk("care-2", "002")
        self.assertEqual(self.call("POST /cases/{id}/transition", "care-2", "[caretaker]", {"to": "denied_at_shelter"})[0], 403)
        self.desk("care-1", "001")
        code, c = self.call("POST /cases/{id}/transition", "care-1", "[caretaker]", {"to": "denied_at_shelter", "reason": "full"})
        self.assertEqual((code, c["state"], c["destination"]["shelter_id"], c.get("hold")), (200, "rerouted", "002", None))
        self.assertEqual(c["denied_shelters"], [{"shelter_id": "001", "name": "Near", "reason": "full"}])
        self.assertNotIn(self.case, self.bed("001").get("holds", {}))  # first hold released, not used
        self.assertEqual(self.bed("001").get("used", {}), {})

        # rerouted is only a suggestion: nobody can mark arrival until the crew holds space at 002
        self.desk("care-1", "001")
        self.assertEqual(self.call("POST /cases/{id}/transition", "care-1", "[caretaker]", {"to": "delivered"})[0], 403)  # old desk
        self.assertEqual(self.call("POST /cases/{id}/transition", *coord, {"to": "delivered"})[0], 409)  # no hold yet
        code, c = self.call("POST /cases/{id}/confirm", *van, {**hold, "shelter_id": "002"})
        self.assertEqual((code, c["hold"]["shelter_id"], c["state"]), (200, "002", "rerouted"))

        code, c = self.call("POST /cases/{id}/transition", "care-2", "[caretaker]", {"to": "delivered"})
        self.assertEqual((code, c["state"]), (200, "delivered"))
        self.assertEqual(self.bed("002")["holds"], {})
        self.assertEqual(sum(self.bed("002")["used"].values()), 1)  # one place used at the shelter that took them
        self.assertEqual(self.call("POST /cases/{id}/transition", *coord, {"to": "cancelled"})[0], 409)  # closed stays closed

        steps = [e["to"] for e in S.history(self.case)]
        for want in ("claimed", "crew confirmed 1 place(s) at 001", "picked_up", "denied_at_shelter", "rerouted",
                     "crew confirmed 1 place(s) at 002", "delivered"):
            self.assertIn(want, steps)
        self.assertLess(steps.index("denied_at_shelter"), steps.index("crew confirmed 1 place(s) at 002"))
        self.assertEqual(S.find(self.case[:6])[0]["state"], "delivered")  # the assistant's lookup sees the archive


    def test_confirmed_proposal_fails_if_the_case_changed_since_the_answer(self):
        S, coord = self.app.S, ("coordinator-1", "[coordinator]")
        seen = S.get_case(self.cid)["updated_at"]  # the version the assistant answered from (case is picked_up)
        S.add_note(self.cid, "moved to the bus stop", actor="public:reporter")  # changes after the answer
        code, body = self.call("POST /cases/{id}/transition", *coord, {"to": "cancelled", "expected_update": seen}, cid=self.cid)
        self.assertEqual((code, S.get_case(self.cid)["state"]), (409, "picked_up"))
        fresh = S.get_case(self.cid)["updated_at"]
        self.assertEqual(self.call("POST /cases/{id}/transition", *coord, {"to": "cancelled", "expected_update": fresh}, cid=self.cid)[0], 200)


def load_tests(loader, tests, pattern):  # only this journey; the inherited reroute tests run in their own module
    return unittest.TestSuite([FullJourneyTest("test_report_to_arrival_with_one_refusal"),
                               FullJourneyTest("test_confirmed_proposal_fails_if_the_case_changed_since_the_answer")])
