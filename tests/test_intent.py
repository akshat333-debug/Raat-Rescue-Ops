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
    "Get the van status for #5c44db",
    "Get me the location of #5c44db",
    "Does #5c44db need a van?",
    "#5c44db needs a van",                       # a statement, not a request: answered with a how-to-ask note
    "Kya #5c44db ke liye van bhej di?",
    "क्या #5c44db के लिए वैन भेजी गई?",
    "Van status for #5c44db",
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
    "If #5c44db is still waiting, send a van",
    "Send a van to #5c44db if it is still there",
    "Maybe send a van to #5c44db",
    "Get #5c44db a van unless it closed",
    "#5c44db ke liye van mat bhejo",
    "#5c44db ko van nahi bhejna",
    "Agar #5c44db wait kar raha hai to van bhejo",
    "#5c44db के लिए वैन मत भेजो",
    "#5c44db के लिए वैन नहीं भेजना",
    "Send a van to #5c44db? Actually no",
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
    "Get #5c44db a van",
    "Please get a van to #5c44db",
    "Can you get #5c44db a van?",
    "Need a van for #5c44db",
    "Dispatch van-7 to #5c44db",
    "#5c44db ke liye van bhejo",
    "Van bhejo #5c44db par",
    "Bhej do van #5c44db ke liye",
    "#5c44db के लिए वैन भेजो",
    "#5c44db के लिए गाड़ी भेजिए",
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


class ActionNoteTest(unittest.TestCase):
    def test_every_unoffered_action_wording_gets_a_plain_next_step(self):
        self.assertIn("ask plainly", ops.action_note("#5c44db needs a van", offered=False))
        self.assertIn("Nothing was sent", ops.action_note("Do not send a van to #5c44db", offered=False))
        self.assertIn("Nothing was sent", ops.action_note("#5c44db ke liye van mat bhejo", offered=False))
        self.assertIn("no van is free", ops.action_note("Send a van to #5c44db", offered=False))
        self.assertIsNone(ops.action_note("Send a van to #5c44db", offered=True))
        self.assertIsNone(ops.action_note("Where is #5c44db?", offered=False))


if __name__ == "__main__":
    unittest.main()
