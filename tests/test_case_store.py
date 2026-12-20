from datetime import datetime, timedelta, timezone
import unittest

import boto3
from moto import mock_aws

from backend.shared import store

REGION = "ap-southeast-2"


@mock_aws
class CaseStoreTest(unittest.TestCase):
    def setUp(self):
        s3 = boto3.client("s3", region_name=REGION)
        s3.create_bucket(Bucket="rro-data", CreateBucketConfiguration={"LocationConstraint": REGION})
        self.s = store.CaseStore(s3, "rro-data")

    def report(self):
        return self.s.create_case({"lat": 28.5672, "lon": 77.2100, "text": "AIIMS gate 2, budhe baba"}, actor="spotter-1")

    def test_find_by_short_id_reads_open_and_closed_cases_with_history(self):
        a, b = self.report(), self.report()
        self.s.transition(b["case_id"], "cancelled", actor="coordinator-1", reason="test case")
        self.assertEqual([c["case_id"] for c in self.s.find(a["case_id"][:6])], [a["case_id"]])
        gone = self.s.find(b["case_id"][:8])
        self.assertEqual((gone[0]["state"], gone[0]["events"][-1]["reason"]), ("cancelled", "test case"))
        self.assertEqual(self.s.find("ffffffffffff"), [])

    def test_new_case_is_reported_and_readable(self):
        c = self.report()
        got = self.s.get_case(c["case_id"])
        self.assertEqual(got["state"], "reported")
        self.assertEqual(got["text"], "AIIMS gate 2, budhe baba")

    def test_second_crew_cannot_claim_a_claimed_case(self):
        c = self.report()
        self.s.claim_case(c["case_id"], crew_id="van-7")
        with self.assertRaises(store.Conflict):
            self.s.claim_case(c["case_id"], crew_id="van-3")
        got = self.s.get_case(c["case_id"])
        self.assertEqual((got["state"], got["crew_id"]), ("claimed", "van-7"))

    def test_case_runs_to_delivered_with_full_history(self):
        c = self.report()
        cid = c["case_id"]
        self.s.claim_case(cid, crew_id="van-7")
        self.s.transition(cid, "en_route", actor="van-7")
        self.s.transition(cid, "picked_up", actor="van-7")
        self.s.transition(cid, "delivered", actor="caretaker-054")
        self.assertEqual(self.s.get_case(cid)["state"], "delivered")
        self.assertEqual([e["to"] for e in self.s.history(cid)],
                         ["claimed", "en_route", "picked_up", "delivered"])

    def test_illegal_transition_is_rejected_and_not_logged(self):
        cid = self.report()["case_id"]
        with self.assertRaises(store.InvalidTransition):
            self.s.transition(cid, "delivered", actor="van-7")
        self.assertEqual(self.s.get_case(cid)["state"], "reported")
        self.assertEqual(self.s.history(cid), [])

    def test_refused_case_returns_to_queue_after_recheck(self):
        cid = self.report()["case_id"]
        self.s.claim_case(cid, crew_id="van-7")
        self.s.transition(cid, "refused", actor="van-7", reason="theft_fear")
        self.s.transition(cid, "recheck_scheduled", actor="system")
        self.s.transition(cid, "triaged", actor="system")
        self.s.claim_case(cid, crew_id="van-3")  # claimable again
        self.assertEqual(self.s.history(cid)[1]["reason"], "theft_fear")

    def test_open_cases_exclude_closed_ones(self):
        open_id = self.report()["case_id"]
        done_id = self.report()["case_id"]
        self.s.transition(done_id, "cancelled", actor="coordinator")
        self.assertEqual([c["case_id"] for c in self.s.list_open()], [open_id])

    def test_enrichment_triages_a_reported_case_and_is_logged(self):
        cid = self.report()["case_id"]
        self.s.enrich(cid, {"count": 1, "priority": "high"}, actor="enricher")
        got = self.s.get_case(cid)
        self.assertEqual((got["state"], got["count"], got["priority"]), ("triaged", 1, "high"))
        self.assertEqual([e["to"] for e in self.s.history(cid)], ["triaged"])

    def test_enrichment_of_an_already_claimed_case_keeps_its_state(self):
        cid = self.report()["case_id"]
        self.s.claim_case(cid, crew_id="van-7")
        self.s.enrich(cid, {"priority": "urgent"}, actor="enricher")
        got = self.s.get_case(cid)
        self.assertEqual((got["state"], got["priority"], got["crew_id"]), ("claimed", "urgent", "van-7"))
        self.assertEqual([e["to"] for e in self.s.history(cid)], ["claimed", "enriched"])

    def test_late_intake_invalidates_a_provisional_route_in_either_order(self):
        cid = self.report()["case_id"]
        self.s.claim_case(cid, "van-7")
        route = {"destination": {"name": "General"}, "backup": {"name": "Other"}}
        c = self.s.enrich(cid, route, "rules")
        updated = self.s.enrich(cid, {"gender": "female"}, "enricher")
        self.assertNotIn("destination", updated)
        self.assertNotIn("backup", updated)
        with self.assertRaises(store.Conflict):
            self.s.enrich(cid, route, "rules", expected_update=c["updated_at"])

    def test_repeat_enrichment_logs_what_actually_changed(self):
        cid = self.report()["case_id"]
        self.s.enrich(cid, {}, "enricher")
        self.s.enrich(cid, {}, "rules", note="shelter chosen")
        event = self.s.history(cid)[-1]
        self.assertEqual((event["from"], event["to"]), ("triaged", "shelter chosen"))

    def test_back_in_the_queue_forgets_the_van_and_shelter(self):
        cid = self.report()["case_id"]
        self.s.claim_case(cid, crew_id="van-7")
        self.s.enrich(cid, {"destination": {"shelter_id": "854"}, "backup": {"shelter_id": "161"}}, actor="rules")
        got = self.s.transition(cid, "triaged", actor="van-7", reason="van is full")
        self.assertEqual([got.get(k) for k in ("crew_id", "destination", "backup")], [None, None, None])
        self.assertNotIn("crew_id", self.s.get_case(cid))

    def test_closed_case_is_archived_but_still_readable(self):
        cid = self.report()["case_id"]
        self.s.transition(cid, "cancelled", actor="coordinator")
        keys = [o["Key"] for o in self.s.s3.list_objects_v2(Bucket="rro-data")["Contents"]]
        self.assertEqual(keys, [f"closed/{cid}.json"])
        self.assertEqual(self.s.get_case(cid)["state"], "cancelled")
        self.assertEqual([c["case_id"] for c in self.s.all_cases()], [cid])
        with self.assertRaises(store.InvalidTransition):
            self.s.add_note(cid, "x", actor="public:x")

    def test_morning_report_skips_archive_files_older_than_the_night(self):
        old, live = self.report()["case_id"], self.report()["case_id"]
        self.s.transition(old, "cancelled", actor="coordinator")
        later = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        self.assertEqual([c["case_id"] for c in self.s.all_cases(since=later)], [live])  # open cases always count


if __name__ == "__main__":
    unittest.main()
