import os
import sys
import time
import unittest
from unittest.mock import patch

from moto import mock_aws


@mock_aws
class AssistantTest(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, DATA_BUCKET="test", USER_POOL_ID="test", AWS_DEFAULT_REGION="ap-southeast-2")
        env.start()
        self.addCleanup(env.stop)

    def test_prompt_uses_fast_fresh_read_and_rejects_delayed_or_missing_data(self):
        with patch.dict(os.environ, DATA_BUCKET="test", USER_POOL_ID="test", AWS_DEFAULT_REGION="ap-southeast-2"), patch.object(sys, "path", ["backend", *sys.path]):
            from functions.coordinator import app
        c = dict(case_id="4e7b92", created_at="2026-12-20T01:00:00+00:00", updated_at="v1", state="reported")
        with patch.object(app, "COGNITO") as auth, patch.object(app.S, "list_open") as read, patch.object(app, "_suggest") as model, \
                patch.object(app.S, "find", return_value=[]):
            auth.get_paginator.return_value.paginate.return_value = [{"Users": [{"Username":"van-7"}]}]
            read.return_value = [c]
            question = "Which cases need attention right now?"
            start = time.monotonic()
            out = app.ask(question)
            self.assertLess(time.monotonic() - start, 1)
            model.assert_not_called()
            self.assertIn("1 waiting", out["answer"])
            self.assertEqual(out["proposals"][0]["action"], "assign")
            with patch.object(app, "monotonic", side_effect=[0, 17]), self.assertRaises(TimeoutError):
                app.ask(question)
            read.return_value = None
            with self.assertRaises(TimeoutError):
                app.ask(question)
            read.return_value = []
            model.return_value = ([{"case_id":"4e7b92","action":"cancel"}], {"4e7b92":"v1"})
            self.assertEqual(app.ask("cancel #4e7b92")["proposals"], [])

    def test_question_about_one_case_answers_it_and_offers_only_its_proposals(self):
        with patch.dict(os.environ, DATA_BUCKET="test", USER_POOL_ID="test", AWS_DEFAULT_REGION="ap-southeast-2"), patch.object(sys, "path", ["backend", *sys.path]):
            from functions.coordinator import app
        mine = dict(case_id="2aac78" + "0" * 26, created_at="2026-12-20T04:00:00+00:00", updated_at="2026-12-20T04:01:00+00:00", state="triaged",
                    landmark_match="Hazrat Nizamuddin Railway Station", text="DEMO staged: budhi aurat", count=1, events=[])
        other = dict(case_id="a896c8" + "0" * 26, created_at="2026-12-20T05:00:00+00:00", updated_at="2026-12-20T05:01:00+00:00", state="triaged",
                     landmark_match="Kashmere Gate", text="DEMO staged: do aadmi", count=2, events=[])
        with patch.object(app, "COGNITO") as auth, patch.object(app.S, "list_open", return_value=[mine, other]), \
                patch.object(app.S, "find", side_effect=lambda r: [c for c in (mine, other) if c["case_id"].startswith(r)]), \
                patch.object(app, "_suggest") as model:
            auth.get_paginator.return_value.paginate.return_value = [{"Users": [{"Username": "van-7"}, {"Username": "van-8"}]}]
            out = app.ask("What is the location and situation of #2aac78?")
            model.assert_not_called()
            self.assertIn("Hazrat Nizamuddin", out["answer"])
            self.assertNotIn("Kashmere", out["answer"])
            self.assertEqual(out["proposals"], [])  # read question: no buttons at all
            out = app.ask("Which van should go to #2aac78?")
            self.assertEqual({p["case_id"] for p in out["proposals"]}, {mine["case_id"]})
            self.assertIn("No case starting #ffffff", app.ask("send a van to #ffffff")["answer"])
            self.assertEqual(app.ask("send a van to #ffffff")["proposals"], [])

    def test_informational_board_questions_offer_no_actions(self):
        with patch.dict(os.environ, DATA_BUCKET="test", USER_POOL_ID="test", AWS_DEFAULT_REGION="ap-southeast-2"), patch.object(sys, "path", ["backend", *sys.path]):
            from functions.coordinator import app
        c = dict(case_id="2aac78" + "0" * 26, created_at="2026-12-20T04:00:00+00:00", updated_at="2026-12-20T04:01:00+00:00",
                 state="triaged", priority="urgent", duplicate_of=[], events=[])
        with patch.object(app, "COGNITO") as auth, patch.object(app.S, "list_open", return_value=[c]), \
                patch.object(app.S, "find", return_value=[]), patch.object(app, "_suggest") as model:
            auth.get_paginator.return_value.paginate.return_value = [{"Users": [{"Username": "van-7"}]}]
            self.assertEqual(app.ask("Any duplicates?")["proposals"], [])
            app.ask("Do not cancel #2aac78")
            model.assert_not_called()  # a negated request never reaches Bedrock
            self.assertEqual(app.ask("Is #4e7b92 closed?")["proposals"], [])  # archived elsewhere: no #2aac78 assignment
            self.assertTrue(app.ask("Which cases need attention right now?")["proposals"])
            # reviewer's exact live examples: correct status, never a button
            for q in ("Has a van been assigned to #2aac78?", "Do not send a van to #2aac78."):
                app.S.find.return_value = [c]
                out = app.ask(q)
                self.assertIn("waiting for a van", out["answer"], q)
                self.assertEqual(out["proposals"], [], q)
            self.assertEqual({p["case_id"] for p in app.ask("Send a van to #2aac78")["proposals"]}, {c["case_id"]})
            app.S.find.return_value = []
            self.assertEqual(app.ask("Send a van to #abcdef")["proposals"], [])  # unknown id: find() finds nothing

    def test_ambiguous_short_id_never_gets_proposals_even_beside_a_unique_one(self):
        with patch.dict(os.environ, DATA_BUCKET="test", USER_POOL_ID="test", AWS_DEFAULT_REGION="ap-southeast-2"), patch.object(sys, "path", ["backend", *sys.path]):
            from functions.coordinator import app
        mk = lambda cid, t: dict(case_id=cid, created_at=t, updated_at=t, state="triaged", priority="high", duplicate_of=[], events=[])
        twin_a = mk("abc123" + "a" * 26, "2026-12-20T04:00:00+00:00")
        twin_b = mk("abc123" + "b" * 26, "2026-12-20T04:05:00+00:00")
        solo = mk("def456" + "0" * 26, "2026-12-20T04:10:00+00:00")
        every = [twin_a, twin_b, solo]
        with patch.object(app, "COGNITO") as auth, patch.object(app.S, "list_open", return_value=every), \
                patch.object(app.S, "find", side_effect=lambda r: [c for c in every if c["case_id"].startswith(r)]), \
                patch.object(app, "_suggest"):
            auth.get_paginator.return_value.paginate.return_value = [{"Users": [{"Username": f"van-{i}"} for i in (7, 8, 9)]}]
            out = app.ask("send a van to #abc123")
            self.assertIn("matches 2 cases", out["answer"])
            self.assertEqual(out["proposals"], [])
            out = app.ask("send vans to #abc123 and #def456")
            self.assertEqual([p["case_id"] for p in out["proposals"]], [solo["case_id"]])
            self.assertTrue(all(p["action"] == "assign" and p["crew_id"] for p in out["proposals"]))  # still a proposal to confirm


@mock_aws
class NamedRequestTest(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, DATA_BUCKET="test", USER_POOL_ID="test", AWS_DEFAULT_REGION="ap-southeast-2")
        env.start()
        self.addCleanup(env.stop)

    def test_named_case_behind_the_queue_still_gets_the_free_van_and_wording_has_a_fallback(self):
        with patch.object(sys, "path", ["backend", *sys.path]):
            from functions.coordinator import app
        mk = lambda cid, p, t: dict(case_id=cid, created_at=t, updated_at=t, state="triaged", priority=p,
                                    duplicate_of=[], events=[], landmark_match="Staged spot")
        urgent = mk("111111" + "0" * 26, "urgent", "2026-12-20T04:00:00+00:00")
        later = mk("5c44db" + "0" * 26, "normal", "2026-12-20T05:00:00+00:00")
        busy = {**mk("222222" + "0" * 26, "high", "2026-12-20T03:00:00+00:00"), "state": "picked_up", "crew_id": "van-8"}
        every = [urgent, later, busy]
        with patch.object(app, "COGNITO") as auth, patch.object(app.S, "list_open", return_value=every), \
                patch.object(app.S, "find", side_effect=lambda r: [c for c in every if c["case_id"].startswith(r)]), \
                patch.object(app, "_suggest") as model:
            auth.get_paginator.return_value.paginate.return_value = [{"Users": [{"Username": "van-7"}, {"Username": "van-8"}]}]
            for q in ("Get #5c44db a van", "#5c44db ke liye van bhejo", "#5c44db के लिए वैन भेजो"):
                out = app.ask(q)
                self.assertEqual([(p["crew_id"], p["case_id"]) for p in out["proposals"]], [("van-7", later["case_id"])], q)
            out = app.ask("#5c44db needs a van")
            self.assertEqual(out["proposals"], [])
            self.assertIn("ask plainly", out["answer"])
            out = app.ask("If #5c44db is still waiting, send a van")
            self.assertEqual(out["proposals"], [])
            self.assertIn("Nothing was sent or changed", out["answer"])
            out = app.ask("Send a van to #222222")  # already in a van: nothing to assign, and it says so
            self.assertEqual(out["proposals"], [])
            self.assertIn("No action available now", out["answer"])
            model.assert_not_called()
