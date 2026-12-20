"""Live pings must never carry the reporter's secret case id, and must be a no-op when AppSync is not set up."""
import hashlib
import os
import unittest
from unittest import mock

from backend.shared import live


class LiveTest(unittest.TestCase):
    def test_tracker_topic_is_a_hash_not_the_case_id(self):
        cid = "0123456789abcdef0123456789abcdef"
        self.assertEqual(live.topics(cid), ["board", hashlib.sha256(cid.encode()).hexdigest()])
        self.assertNotIn(cid, live.topics(cid))

    def test_no_url_means_no_ping(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(live.ping("abc"))

    def test_a_failed_ping_does_not_raise(self):
        with mock.patch.dict(os.environ, {"APPSYNC_URL": "https://127.0.0.1:9/graphql", "AWS_REGION": "ap-southeast-2",
                                          "AWS_ACCESS_KEY_ID": "x", "AWS_SECRET_ACCESS_KEY": "y"}):
            self.assertFalse(live.ping("abc"))


if __name__ == "__main__":
    unittest.main()
