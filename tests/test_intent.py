"""Proposal buttons only for an explicit request for an action. Mentioning an action word is not a request;
negated or unclear wording fails closed (no buttons)."""
import unittest

from backend.shared import ops

READ_ONLY = [
    "Has a van been assigned to #2aac78?",
    "Was #4e7b92 cancelled?",
    "Is #55b03a cancelled?",
    "What is the location and situation of #2aac78?",
    "What is the status of #2aac78 and why?",
    "Any duplicates?",
    "Which cases have waited too long?",
    "Which vans are free?",
    "Did the crew release #2aac78?",
    "Was it merged?",
]
NEGATED = [
    "Do not send a van to #2aac78.",
    "Don't send a van to #2aac78",
    "dont assign van-7",
    "Never cancel #2aac78",
    "No need to send a van to #2aac78",
    "Stop: do not dispatch anyone",
    "Send nobody to #2aac78 yet, wait",
    "Should we not send a van to #2aac78?",
]
REQUESTS = [
    "Send a van to #2aac78",
    "Please send a van to #2aac78.",
    "Assign a van to #2aac78",
    "Which van should go to #2aac78?",
    "Which cases need attention right now?",
    "Cancel #4e7b92",
    "Can you send vans to #abc123 and #def456?",
    "Suggest a van for #2aac78",
]


class IntentTest(unittest.TestCase):
    def test_read_only_questions_get_no_actions(self):
        for q in READ_ONLY:
            self.assertFalse(ops.wants_action(q), q)

    def test_negated_or_hedged_requests_fail_closed(self):
        for q in NEGATED:
            self.assertFalse(ops.wants_action(q), q)

    def test_explicit_requests_keep_their_proposals(self):
        for q in REQUESTS:
            self.assertTrue(ops.wants_action(q), q)


if __name__ == "__main__":
    unittest.main()
