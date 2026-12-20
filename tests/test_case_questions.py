"""Questions about one case (#id) are answered from that case's stored record only: requested fields, a timestamp,
honest gaps, real closed states. Never another case's details, never a state the record does not hold."""
import unittest
from datetime import datetime, timezone

from backend.shared import ops

NOW = datetime(2026, 12, 20, 5, 43, tzinfo=timezone.utc)  # 11:13 IST

A = {"case_id": "2aac7820b89e490883ebc8a61f2f79c0", "state": "triaged", "created_at": "2026-12-20T04:00:59+00:00",
     "updated_at": "2026-12-20T04:01:15+00:00", "text": "DEMO staged: ek budhi aurat, bukhar hai, kambal nahi hai",
     "landmark_match": "Hazrat Nizamuddin Railway Station", "location_source": "landmark", "lat": 28.5889, "lon": 77.25318,
     "count": 1, "gender": "female", "age_group": "elderly", "flags": ["elderly", "sick"], "min_temp_c": 13.8,
     "priority": "urgent", "duplicate_of": [], "events": [{"at": "2026-12-20T04:01:15+00:00", "to": "triaged", "from": "reported", "actor": "enricher"}]}
B = {"case_id": "a896c8aa00000000000000000000beef", "state": "triaged", "created_at": "2026-12-20T05:00:00+00:00",
     "updated_at": "2026-12-20T05:00:10+00:00", "text": "DEMO staged: do aadmi footpath pe so rahe hain",
     "landmark_match": "Kashmere Gate ISBT", "location_source": "landmark", "lat": 28.667, "lon": 77.228,
     "count": 2, "gender": "male", "age_group": "adult", "flags": [], "priority": "normal", "duplicate_of": [], "events": []}


def ask(q, *cases):
    return ops.case_answer(q, list(cases), "2aac78", NOW)


class CaseQuestionTest(unittest.TestCase):
    def test_status_and_why_names_state_and_the_rule_behind_priority(self):
        out = ask("What is the status of #2aac78 and why?", A)
        self.assertIn("#2aac78", out)
        self.assertIn("as of 11:13 IST", out)
        self.assertIn("waiting for a van", out)
        self.assertIn("urgent", out)
        self.assertIn("sick", out)  # medical flag is the rule that makes it urgent
        self.assertNotIn("cancel", out.lower())

    def test_location_and_situation_answer_those_fields(self):
        out = ask("What is the location and situation of #2aac78?", A)
        for want in ("Hazrat Nizamuddin Railway Station", "landmark", "ek budhi aurat", "1 person", "female", "elderly", "sick"):
            self.assertIn(want, out)
        self.assertNotIn("van-", out)  # no van list for a read question

    def test_never_mixes_in_another_case(self):
        out = ask("location and situation of #2aac78", A)
        self.assertNotIn("a896c8", out)
        self.assertNotIn("Kashmere", out)
        out_b = ops.case_answer("situation of #a896c8", [B], "a896c8", NOW)
        self.assertIn("do aadmi", out_b)
        self.assertNotIn("budhi", out_b)

    def test_missing_and_incomplete_data_is_said_not_guessed(self):
        bare = {"case_id": "c0ffee00000000000000000000000000", "state": "reported", "created_at": "2026-12-20T05:40:00+00:00",
                "updated_at": "2026-12-20T05:40:00+00:00", "intake_pending": True, "events": []}
        out = ops.case_answer("location and situation of #c0ffee", [bare], "c0ffee", NOW)
        self.assertIn("Location: not recorded", out)
        self.assertIn("not finished", out)
        self.assertNotIn("None", out)

    def test_in_van_states_show_crew_shelter_and_app_hold(self):
        moving = {**A, "state": "picked_up", "crew_id": "van-10", "updated_at": "2026-12-20T05:30:00+00:00",
                  "destination": {"shelter_id": "254", "name": "Sarai Kale Khan in Parking (Family)"},
                  "hold": {"count": 1, "until": int(datetime(2026, 12, 20, 6, 30, tzinfo=timezone.utc).timestamp())}}
        out = ask("status of #2aac78", moving)
        self.assertIn("van-10", out)
        self.assertIn("DUSIB 254", out)
        self.assertIn("app hold", out)
        self.assertIn("not a shelter acceptance", out)
        no_hold = ask("status of #2aac78", {**moving, "hold": None})
        self.assertIn("no active app hold", no_hold)

    def test_rerouted_is_a_suggestion_not_a_journey_or_acceptance(self):
        rerouted = {**A, "state": "rerouted", "crew_id": "van-10", "hold": None,
                    "destination": {"shelter_id": "254", "name": "Sarai Kale Khan in Parking (Family)"},
                    "denied_shelters": [{"shelter_id": "255", "name": "Sarai Kale Khan in Parking (Family)", "reason": "full"}]}
        out = ask("status of #2aac78", rerouted)
        self.assertIn("suggests another shelter", out)
        self.assertIn("no active app hold", out)
        self.assertIn("Said no: DUSIB 255", out)
        for wrong in ("going to", "on the way", "accepted at", "sent to"):
            self.assertNotIn(wrong, out)

    def test_closed_cases_report_their_real_closing_state(self):
        done = {**A, "state": "delivered", "destination": {"shelter_id": "254", "name": "Sarai Kale Khan"},
                "events": A["events"] + [{"at": "2026-12-20T05:05:00+00:00", "to": "delivered", "from": "rerouted", "actor": "coordinator-1"}]}
        out = ask("Is #2aac78 cancelled?", done)
        self.assertIn("closed: delivered at 10:35 IST", out)
        self.assertIn("Not cancelled", out)  # regression: an earlier answer called a live case cancelled
        gone = {**A, "state": "cancelled", "events": A["events"] + [
            {"at": "2026-12-20T05:10:00+00:00", "to": "cancelled", "from": "triaged", "actor": "coordinator-1", "reason": "test case"}]}
        out = ask("status of #2aac78", gone)
        self.assertIn("closed: cancelled at 10:40 IST", out)
        self.assertIn("test case", out)

    def test_open_case_is_never_called_cancelled(self):
        out = ask("Is #2aac78 cancelled?", A)
        self.assertIn("Not cancelled", out)
        self.assertNotIn("closed:", out)

    def test_unknown_and_ambiguous_ids(self):
        self.assertIn("No case starting #2aac78", ask("status of #2aac78"))
        twin = {**A, "case_id": "2aac78ff000000000000000000000000"}
        out = ask("status of #2aac78", A, twin)
        self.assertIn("matches 2 cases", out)
        self.assertIn("#2aac7820", out)
        self.assertIn("#2aac78ff", out)


if __name__ == "__main__":
    unittest.main()
