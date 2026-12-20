import os
import sys
import time
import unittest
from unittest.mock import patch

from moto import mock_aws


@mock_aws
class AssistantTest(unittest.TestCase):
    def test_prompt_uses_fast_fresh_read_and_rejects_delayed_or_missing_data(self):
        with patch.dict(os.environ, DATA_BUCKET="test", USER_POOL_ID="test", AWS_DEFAULT_REGION="ap-southeast-2"), patch.object(sys, "path", ["backend", *sys.path]):
            from functions.coordinator import app
        c = dict(case_id="4e7b92", created_at="2026-12-20T01:00:00+00:00", updated_at="v1", state="reported")
        with patch.object(app, "COGNITO") as auth, patch.object(app.S, "list_open") as read, patch.object(app, "_suggest") as model:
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
