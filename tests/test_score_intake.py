"""Intake scorer (D-20): compares one extractor's output with the hand labels, field by field."""
import unittest

from eval.score_intake import score


def label(**kw):
    row = {"id": "n1", "count": "", "gender": "unknown", "age_group": "unknown", "flags": "", "landmark": "",
           "landmark_lat": "", "landmark_lon": ""}
    row.update(kw)
    return row


def pred(**kw):
    out = {"count": None, "gender": None, "age_group": None, "flags": [], "landmark": None}
    out.update(kw)
    return out


class ScoreTest(unittest.TestCase):
    def test_exact_fields_count_each_note_once(self):
        labels = [label(id="a", count="2", gender="male", age_group="elderly"),
                  label(id="b", count="1", gender="female", age_group="adult")]
        preds = {"a": pred(count=2, gender="male", age_group="adult"), "b": pred(count=3, gender="female", age_group="adult")}
        s = score(labels, preds)
        self.assertEqual(s["count"], (1, 2))
        self.assertEqual(s["gender"], (2, 2))
        self.assertEqual(s["age_group"], (1, 2))

    def test_unsaid_label_matches_null_prediction(self):
        s = score([label(id="a")], {"a": pred()})
        self.assertEqual((s["count"], s["gender"], s["age_group"]), ((1, 1), (1, 1), (1, 1)))

    def test_flags_scored_per_flag_with_precision_and_recall(self):
        labels = [label(id="a", flags="elderly;sick"), label(id="b", flags="")]
        preds = {"a": pred(flags=["sick", "injured"]), "b": pred(flags=["intoxicated"])}
        s = score(labels, preds)
        # true: elderly, sick. predicted: sick, injured, intoxicated. hit: sick
        self.assertEqual(s["flags_tp_fp_fn"], (1, 2, 1))
        self.assertEqual(s["flags_exact"], (0, 2))

    def test_landmark_within_300_m_of_true_place(self):
        labels = [label(id="a", landmark="AIIMS gate 2", landmark_lat="28.5672", landmark_lon="77.2100"),
                  label(id="b", landmark="ISBT", landmark_lat="28.6670", landmark_lon="77.2280"),
                  label(id="c", landmark="Nizamuddin", landmark_lat="28.5880", landmark_lon="77.2530")]
        preds = {"a": pred(landmark="AIIMS"), "b": pred(landmark="ISBT"), "c": pred(landmark=None)}
        places = {"AIIMS": (28.5680, 77.2105), "ISBT": (28.6800, 77.2280)}  # b is about 1.4 km off
        s = score(labels, preds, geocode=places.get)
        self.assertEqual(s["landmark_300m"], (1, 3))

    def test_note_with_no_landmark_is_not_scored_for_landmark(self):
        s = score([label(id="a")], {"a": pred(landmark="somewhere")}, geocode=lambda _: (28.6, 77.2))
        self.assertEqual(s["landmark_300m"], (0, 0))

    def test_missing_prediction_counts_as_wrong_not_skipped(self):
        s = score([label(id="a", count="1", gender="male")], {})
        self.assertEqual(s["count"], (0, 1))
        self.assertEqual(s["gender"], (0, 1))
