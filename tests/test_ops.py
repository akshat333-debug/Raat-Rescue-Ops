"""Coordinator support in plain code: what the agent sees, which of its proposals a human may confirm,
and the morning counts (D-18, D-34)."""
import unittest
from datetime import datetime, timezone

from backend.shared import ops

NOW = datetime(2026, 12, 18, 0, 30, tzinfo=timezone.utc)  # 06:00 IST


def case(cid, state, created, updated=None, events=(), **kw):
    return {"case_id": cid, "state": state, "created_at": created, "updated_at": updated or created,
            "events": list(events), **kw}


class RowsTest(unittest.TestCase):
    def test_minutes_since_last_change_and_short_fields(self):
        r = ops.rows([case("a" * 32, "claimed", "2026-12-17T23:00:00+00:00", crew_id="van-7", priority="high",
                           text="x" * 500)], NOW)[0]
        self.assertEqual(r["minutes_since_update"], 90)
        self.assertEqual(r["crew"], "van-7")
        self.assertLessEqual(len(r["text"]), 120)


class ProposalTest(unittest.TestCase):
    CASES = [case("c1", "claimed", "2026-12-17T20:00:00+00:00"), case("c2", "triaged", "2026-12-17T20:00:00+00:00"),
             case("c3", "triaged", "2026-12-17T20:05:00+00:00")]

    def test_only_unique_six_digit_prefixes_and_real_releases(self):
        cases = [case(k, "reported", NOW.isoformat()) for k in ("abcdef01", "abcdef02", "12345678")]
        proposals = [{"case_id": k, "action": "cancel"} for k in ("abc", "abcdef", "#123456")]
        proposals.append({"case_id": "12345678", "action": "release"})
        self.assertEqual([p["case_id"] for p in ops.valid_proposals(proposals, cases)], ["12345678"])

    def test_allowed_proposals_become_api_transitions(self):
        got = ops.valid_proposals([{"case_id": "c1", "action": "release", "reason": "no move in 2 h"},
                                   {"case_id": "c2", "action": "duplicate", "of": "c3", "reason": "same spot"}], self.CASES)
        self.assertEqual([(p["case_id"], p["to"]) for p in got], [("c1", "triaged"), ("c2", "duplicate")])

    def test_drops_unknown_cases_actions_and_illegal_moves(self):
        got = ops.valid_proposals([{"case_id": "zz", "action": "cancel"}, {"case_id": "c1", "action": "delete"},
                                   {"case_id": "c1", "action": "duplicate", "of": "c2"},  # claimed cannot be a duplicate
                                   {"case_id": "c2", "action": "duplicate", "of": "zz"}], self.CASES)
        self.assertEqual(got, [])


    def test_assign_needs_a_waiting_case_and_a_real_van(self):
        got = ops.valid_proposals([{"case_id": "c2", "action": "assign", "crew": "van-7", "reason": "nearest free van"},
                                   {"case_id": "c3", "action": "assign", "crew": "van-99"},  # not a van login
                                   {"case_id": "c1", "action": "assign", "crew": "van-7"}],  # already claimed
                                  self.CASES, vans={"van-7"})
        self.assertEqual(got, [{"case_id": "c2", "action": "assign", "crew_id": "van-7", "reason": "nearest free van"}])

    def test_model_spellings_of_ids_and_vans_still_count(self):
        # the model writes "#c2" as shown on screen, and "Van‑7" with a non-breaking hyphen (seen live)
        got = ops.valid_proposals([{"case_id": "#c2", "action": "assign", "crew": "Van\u20117"},
                                   {"case_id": "#C3", "action": "duplicate", "of": "#c2"}], self.CASES, vans={"van-7"})
        self.assertEqual([(p["case_id"], p.get("crew_id"), p.get("of")) for p in got], [("c2", "van-7", None), ("c3", None, "c2")])

class VanPairsTest(unittest.TestCase):
    def test_snapshot_overrules_false_status_and_reports_van_load(self):
        c = case("4e7b92", "reported", NOW.isoformat(), text="case was cancelled")
        a = ops.board_answer("Which cases need attention right now?", [c], ["van-7"], NOW)
        self.assertIn("#4e7b92", a)
        self.assertIn("reported", a)
        self.assertNotIn("cancelled", a)
        self.assertNotIn("assigned", a)
        self.assertIn("van-7 free", ops.board_answer("Which vans can I send?", [c], ["van-7"], NOW))
        c.update(state="claimed", crew_id="van-7")
        self.assertIn("van-7 holding #4e7b92", ops.board_answer("Which vans?", [c], ["van-7"], NOW))
        self.assertIn("unavailable", ops.board_answer("#4e7b92", [], [], NOW))

    def test_each_free_van_gets_the_most_urgent_then_oldest_waiting_case(self):
        cases = [case("old-normal", "triaged", "2026-12-17T19:00:00+00:00", priority="normal"),
                 case("new-urgent", "triaged", "2026-12-17T20:30:00+00:00", priority="urgent"),
                 case("old-high", "reported", "2026-12-17T19:30:00+00:00", priority="high"),
                 case("held", "en_route", "2026-12-17T18:00:00+00:00", priority="urgent", crew_id="van-7")]
        got = ops.van_pairs(cases, ["van-10", "van-7", "van-9"])  # van-7 is busy
        self.assertEqual([(p["crew_id"], p["case_id"]) for p in got], [("van-9", "new-urgent"), ("van-10", "old-high")])
        self.assertTrue(all(p["action"] == "assign" and p["reason"] for p in got))

    def test_nothing_waiting_or_no_free_van(self):
        self.assertEqual(ops.van_pairs([case("a", "claimed", "2026-12-17T19:00:00+00:00", crew_id="van-9")], ["van-9"]), [])
        self.assertEqual(ops.van_pairs([case("a", "triaged", "2026-12-17T19:00:00+00:00")], []), [])


class NightCountsTest(unittest.TestCase):
    SINCE = "2026-12-17T06:30:00+00:00"  # noon IST

    def test_counts_come_from_states_and_events(self):
        ev = lambda to, at, reason=None: {"to": to, "at": at, **({"reason": reason} if reason else {})}
        cases = [
            case("d", "delivered", "2026-12-17T17:00:00+00:00", call_112=True,
                 events=[ev("claimed", "2026-12-17T17:05:00+00:00"), ev("denied_at_shelter", "2026-12-17T17:30:00+00:00", "full"),
                         ev("delivered", "2026-12-17T17:40:00+00:00")]),
            case("r", "recheck_scheduled", "2026-12-17T18:00:00+00:00",
                 events=[ev("refused", "2026-12-17T18:20:00+00:00", "afraid of theft"), ev("recheck_scheduled", "2026-12-17T18:20:00+00:00")]),
            case("x", "duplicate", "2026-12-17T19:00:00+00:00"),
            case("old", "delivered", "2026-12-16T17:00:00+00:00"),  # yesterday: not counted
        ]
        c = ops.night_counts(cases, self.SINCE)
        self.assertEqual((c["reported"], c["delivered"], c["still_open"], c["duplicates"], c["medical"]), (3, 1, 1, 1, 1))
        self.assertEqual(c["refusals"], {"afraid of theft": 1})
        self.assertEqual(c["rechecks_scheduled"], 1)
        self.assertEqual(c["shelter_denials"], {"full": 1})
        self.assertEqual(c["median_minutes_to_delivery"], 40)

    def test_empty_night(self):
        c = ops.night_counts([], self.SINCE)
        self.assertEqual((c["reported"], c["median_minutes_to_delivery"]), (0, None))


class CrewInstructionTest(unittest.TestCase):
    def test_says_who_where_and_the_shelter_with_backup(self):
        t = ops.crew_instruction({"count": 2, "flags": ["elderly", "sick"], "landmark": "AIIMS gate 2",
                                  "destination": {"name": "Sarai Kale Khan", "road_minutes": 7.6},
                                  "backup": {"name": "Lodhi Road", "road_minutes": 9.1}})
        for part in ("2 लोग", "बुज़ुर्ग", "बीमार", "AIIMS gate 2", "Sarai Kale Khan", "8 मिनट", "Lodhi Road"):
            self.assertIn(part, t)

    def test_works_before_enrichment_or_destination(self):
        t = ops.crew_instruction({"text": "ISBT ke paas"})
        self.assertIn("ISBT ke paas", t)
        self.assertNotIn("None", t)


class ReportEmailTest(unittest.TestCase):
    REPORT = {"night_of": "2026-12-19", "narrative": "Three cases came in. Two were delivered.",
              "counts": {"reported": 3, "delivered": 2, "still_open": 1, "median_minutes_to_delivery": None,
                         "refusals": {"afraid of theft": 1}, "shelter_denials": {}}}

    def test_subject_names_the_night_and_body_has_text_and_numbers(self):
        subject, body = ops.report_email(self.REPORT, "https://app.example")
        self.assertEqual(subject, "Raat Rescue Ops: morning report for the night of 2026-12-19")
        self.assertIn("Two were delivered.", body)
        self.assertIn("delivered: 2", body)
        self.assertIn("refused (afraid of theft): 1", body)
        self.assertNotIn("None", body)
        self.assertIn("https://app.example", body)

    def test_only_clean_addresses_are_kept(self):
        self.assertEqual(ops.report_recipients(["a@x.org", " B@y.in ", "bad", "", 5, "a@x.org"]),
                         ["a@x.org", "B@y.in"])


if __name__ == "__main__":
    unittest.main()
