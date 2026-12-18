import unittest

from datetime import datetime, timezone

from backend.shared import rules


class PriorityTest(unittest.TestCase):
    def test_injured_person_is_urgent_and_shows_112(self):
        self.assertEqual(rules.priority(["injured"], min_temp_c=12), ("urgent", True))

    def test_sick_person_is_urgent_even_on_a_mild_night(self):
        self.assertEqual(rules.priority(["sick", "elderly"], min_temp_c=15), ("urgent", True))

    def test_elderly_person_is_high(self):
        self.assertEqual(rules.priority(["elderly"], min_temp_c=12), ("high", False))

    def test_child_or_intoxicated_is_high(self):
        self.assertEqual(rules.priority(["child"], min_temp_c=12), ("high", False))
        self.assertEqual(rules.priority(["intoxicated"], min_temp_c=12), ("high", False))

    def test_bitter_cold_night_raises_everyone_to_high(self):
        self.assertEqual(rules.priority([], min_temp_c=4.5), ("high", False))

    def test_no_flags_on_a_mild_night_is_normal(self):
        self.assertEqual(rules.priority([], min_temp_c=9), ("normal", False))

    def test_unknown_temperature_does_not_raise_priority(self):
        self.assertEqual(rules.priority([], min_temp_c=None), ("normal", False))

    def test_unknown_flags_are_ignored(self):
        self.assertEqual(rules.priority(["sleeping"], min_temp_c=9), ("normal", False))


def case(cid, lat, lon, at, count=1, gender="male", state="reported"):
    return {"case_id": cid, "lat": lat, "lon": lon, "created_at": at, "count": count, "gender": gender, "state": state}


NEW = case("new", 28.56720, 77.21000, "2026-12-17T22:00:00+05:30")


class DuplicateTest(unittest.TestCase):
    def test_only_earlier_reports_are_suggested_so_two_reports_never_point_at_each_other(self):
        later = case("later", 28.56720, 77.21000, "2026-12-17T22:30:00+05:30")
        self.assertEqual(rules.duplicate_suggestions(NEW, [later]), [])

    def test_same_person_reported_100m_away_an_hour_earlier_is_suggested(self):
        old = case("old", 28.56810, 77.21000, "2026-12-17T21:00:00+05:30")  # about 100 m north
        self.assertEqual(rules.duplicate_suggestions(NEW, [old]), ["old"])

    def test_case_300m_away_is_not_suggested(self):
        far = case("far", 28.56990, 77.21000, "2026-12-17T21:30:00+05:30")  # about 300 m
        self.assertEqual(rules.duplicate_suggestions(NEW, [far]), [])

    def test_case_three_hours_earlier_is_not_suggested(self):
        stale = case("stale", 28.56720, 77.21000, "2026-12-17T19:00:00+05:30")
        self.assertEqual(rules.duplicate_suggestions(NEW, [stale]), [])

    def test_different_count_or_gender_is_not_suggested(self):
        pair = case("pair", 28.56720, 77.21000, "2026-12-17T21:30:00+05:30", count=2)
        woman = case("woman", 28.56720, 77.21000, "2026-12-17T21:30:00+05:30", gender="female")
        self.assertEqual(rules.duplicate_suggestions(NEW, [pair, woman]), [])

    def test_unknown_count_or_gender_still_suggests_for_the_coordinator_to_decide(self):
        vague = case("vague", 28.56720, 77.21000, "2026-12-17T21:30:00+05:30", count=None, gender=None)
        self.assertEqual(rules.duplicate_suggestions(NEW, [vague]), ["vague"])

    def test_closed_cases_and_the_case_itself_are_ignored(self):
        done = case("done", 28.56720, 77.21000, "2026-12-17T21:30:00+05:30", state="delivered")
        self.assertEqual(rules.duplicate_suggestions(NEW, [done, NEW]), [])

    def test_nearest_suggestion_comes_first(self):
        a = case("a", 28.56810, 77.21000, "2026-12-17T21:30:00+05:30")
        b = case("b", 28.56730, 77.21000, "2026-12-17T21:30:00+05:30")
        self.assertEqual(rules.duplicate_suggestions(NEW, [a, b]), ["b", "a"])


def shelter(sid, purpose="General", spare=10, night="2026-12-16"):
    return {"shelter_id": sid, "purpose": purpose, "spare_beds": spare, "night_date": night}


TODAY = "2026-12-17"


class DestinationTest(unittest.TestCase):
    def pick(self, person, shelters, minutes):
        return rules.pick_destination(person, shelters, minutes, today=TODAY)

    def test_nearest_suitable_shelter_with_space_wins_and_next_is_backup(self):
        man = {"count": 1, "gender": "male", "age_group": "adult", "flags": []}
        got = self.pick(man, [shelter("A"), shelter("B"), shelter("C")], {"A": 12, "B": 5, "C": 20})
        self.assertEqual(got, ("B", "A"))

    def test_shelter_without_enough_beds_ranks_after_ones_with_space(self):
        pair = {"count": 2, "gender": "male", "age_group": "adult", "flags": []}
        got = self.pick(pair, [shelter("near", spare=1), shelter("far", spare=5)], {"near": 3, "far": 15})
        self.assertEqual(got, ("far", "near"))

    def test_stale_count_ranks_after_fresh_space(self):
        man = {"count": 1, "gender": "male", "age_group": "adult", "flags": []}
        got = self.pick(man, [shelter("old", night="2026-12-10"), shelter("fresh")], {"old": 3, "fresh": 10})
        self.assertEqual(got, ("fresh", "old"))

    def test_woman_goes_to_a_women_or_family_shelter_never_general(self):
        woman = {"count": 1, "gender": "female", "age_group": "adult", "flags": []}
        got = self.pick(woman, [shelter("gen"), shelter("w", "Women"), shelter("fam", "Families")],
                        {"gen": 2, "w": 10, "fam": 8})
        self.assertEqual(got, ("fam", "w"))

    def test_mother_with_child_goes_to_a_family_shelter(self):
        family = {"count": 2, "gender": "mixed", "age_group": "child", "flags": ["child"]}
        got = self.pick(family, [shelter("gen"), shelter("fam", "Families"), shelter("w", "Women")],
                        {"gen": 1, "fam": 9, "w": 4})
        self.assertEqual(got, ("fam", None))

    def test_child_alone_goes_to_a_children_shelter(self):
        kid = {"count": 1, "gender": "male", "age_group": "child", "flags": ["child"]}
        got = self.pick(kid, [shelter("gen"), shelter("kids", "Children")], {"gen": 1, "kids": 9})
        self.assertEqual(got, ("kids", None))

    def test_intoxicated_man_prefers_recovery_then_general(self):
        man = {"count": 1, "gender": "male", "age_group": "adult", "flags": ["intoxicated"]}
        got = self.pick(man, [shelter("gen"), shelter("rec", "Drug addicts")], {"gen": 2, "rec": 9})
        self.assertEqual(got, ("rec", "gen"))

    def test_equal_road_time_prefers_more_spare_beds(self):
        # DUSIB lists two "Sarai Kale Khan in Parking (Family)" shelters at one spot, with 2 and 16 beds free
        woman = {"count": 1, "gender": "female", "age_group": "elderly", "flags": ["elderly"]}
        got = self.pick(woman, [shelter("254", "Families", spare=2), shelter("255", "Families", spare=16)],
                        {"254": 2.9, "255": 2.9})
        self.assertEqual(got, ("255", "254"))

    def test_shelters_without_a_road_time_are_skipped(self):
        man = {"count": 1, "gender": "male", "age_group": "adult", "flags": []}
        self.assertEqual(self.pick(man, [shelter("A"), shelter("B")], {"A": 7}), ("A", None))

    def test_unknown_details_are_treated_as_one_adult_man(self):
        got = self.pick({}, [shelter("gen"), shelter("w", "Women")], {"gen": 5, "w": 2})
        self.assertEqual(got, ("gen", None))


def line_matrix(xs):
    """Road minutes between points on a straight road; index 0 is the van."""
    return [[abs(a - b) for b in xs] for a in xs]


class RouteTest(unittest.TestCase):
    def test_stops_along_one_road_are_visited_in_order(self):
        m = line_matrix([0, 2, 6, 4])
        self.assertEqual(rules.order_stops(["a", "b", "c"], m, [1, 1, 1], seats=6), (["a", "c", "b"], []))

    def test_two_opt_fixes_the_nearest_neighbour_trap(self):
        # nearest-neighbour: -1, 1, -5, -6 = 1+2+6+1 = 10 min; reversing the first two: 1, -1, -5, -6 = 8 min
        m = line_matrix([0, -6, -5, -1, 1])
        self.assertEqual(rules.order_stops(["m6", "m5", "m1", "p1"], m, [1, 1, 1, 1], seats=6),
                         (["p1", "m1", "m5", "m6"], []))

    def test_group_that_does_not_fit_the_seats_is_left_for_another_van(self):
        m = line_matrix([0, 1, 2, 3])
        self.assertEqual(rules.order_stops(["a", "b", "c"], m, [2, 3, 2], seats=4), (["a", "c"], ["b"]))

    def test_no_stops(self):
        self.assertEqual(rules.order_stops([], [[0]], [], seats=6), ([], []))



class RecheckTest(unittest.TestCase):  # D-21: below 10 C tonight, look again 2 hours after a refusal
    T = datetime(2026, 12, 17, 18, 0, tzinfo=timezone.utc)

    def test_cold_night_rechecks_two_hours_later(self):
        self.assertEqual(rules.recheck_at(8.0, self.T), datetime(2026, 12, 17, 20, 0, tzinfo=timezone.utc))

    def test_mild_night_has_no_recheck(self):
        self.assertIsNone(rules.recheck_at(10.0, self.T))

    def test_unknown_forecast_rechecks_to_be_safe(self):
        self.assertIsNotNone(rules.recheck_at(None, self.T))


if __name__ == "__main__":
    unittest.main()
