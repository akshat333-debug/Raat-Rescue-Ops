"""Picking a landmark: the spotter chooses from Delhi matches instead of trusting the top guess (D-45)."""
import importlib
import json
import os
import sys
import unittest

import boto3

from moto import mock_aws

sys.path.insert(0, "backend")
from shared import geo  # noqa: E402


class FakePlaces:
    def __init__(self, items):
        self.items, self.calls = items, []

    def search_text(self, **kw):
        self.calls.append(kw)
        return {"ResultItems": self.items}


def item(title, district, lon, lat, sub=None):
    return {"Title": title, "Position": [lon, lat], "Address": {"District": district, "SubDistrict": sub}}


class PlacesTest(unittest.TestCase):
    def test_lists_matches_with_their_area_and_drops_ones_outside_delhi(self):
        p = FakePlaces([item("Hanuman Mandir", "Vishnu Garden", 77.0985, 28.6528, "Block B1"),
                        item("Hanuman Mandir", "Rajouri Garden", 77.1135, 28.6400),
                        item("Hanuman Mandir", "Indore", 75.86, 22.72)])
        got = geo.places(p, "Hanuman Mandir")
        self.assertEqual(got, [
            {"name": "Hanuman Mandir", "area": "Vishnu Garden, Block B1", "lat": 28.6528, "lon": 77.0985},
            {"name": "Hanuman Mandir", "area": "Rajouri Garden", "lat": 28.64, "lon": 77.1135},
        ])
        self.assertEqual(p.calls[0]["Filter"]["BoundingBox"], [76.83, 28.40, 77.35, 28.89])

    def test_a_place_that_is_a_whole_area_does_not_repeat_its_name(self):
        got = geo.places(FakePlaces([item("Jama Masjid, Delhi, India", "Jama Masjid", 77.2349, 28.6461)]), "Jama Masjid")
        self.assertEqual(got[0]["area"], "")


@mock_aws
class ReportWithPickedPlaceTest(unittest.TestCase):
    def setUp(self):
        os.environ.update(DATA_BUCKET="rro-data", AWS_DEFAULT_REGION="ap-southeast-2", ENRICH_FUNCTION="x")
        boto3.client("s3").create_bucket(Bucket="rro-data", CreateBucketConfiguration={"LocationConstraint": "ap-southeast-2"})
        sys.path[:0] = ["backend", "backend/functions/api"]
        sys.modules.pop("app", None)
        self.app = importlib.import_module("app")

    def tearDown(self):
        del sys.path[:2]

    def test_picked_place_keeps_its_point_and_names(self):
        r = self.app._report({"lat": 28.6461, "lon": 77.2349, "text": "t", "landmark": "Jama Masjid",
                              "landmark_match": "Jama Masjid, Delhi, India"})
        self.assertEqual((r["lat"], r["lon"], r["location_source"]), (28.6461, 77.2349, "landmark"))
        self.assertEqual((r["landmark"], r["landmark_match"]), ("Jama Masjid", "Jama Masjid, Delhi, India"))

    def test_places_route_is_public_and_needs_a_query(self):
        self.app.PLACES = FakePlaces([item("Nizamuddin Station", "Nizamuddin", 77.2552, 28.5902)])
        r = self.app.handler({"routeKey": "GET /places", "queryStringParameters": {"q": "Nizamuddin station"}}, None)
        self.assertEqual(r["statusCode"], 200)
        self.assertEqual(json.loads(r["body"])[0]["name"], "Nizamuddin Station")
        r = self.app.handler({"routeKey": "GET /places", "queryStringParameters": {"q": " "}}, None)
        self.assertEqual(r["statusCode"], 400)

    def test_photo_check_reports_age_and_distance_from_the_photos_own_tags(self):
        now = self.app.datetime.now(self.app.timezone.utc)
        taken = (now - self.app.timedelta(hours=26)).isoformat()
        r = self.app._report({"lat": 28.6461, "lon": 77.2349, "text": "t",
                              "photo_taken_at": taken, "photo_lat": 28.6461, "photo_lon": 77.2449})
        self.assertEqual(r["photo_check"]["age_min"], 26 * 60)
        self.assertAlmostEqual(r["photo_check"]["km"], 0.98, places=1)
        self.assertTrue(r["photo_check"]["old"])

    def test_photo_without_tags_or_with_junk_tags_gets_no_check(self):
        r = self.app._report({"lat": 28.6461, "lon": 77.2349, "text": "t", "photo_taken_at": "yesterday", "photo_lat": "x"})
        self.assertNotIn("photo_check", r)


class NearTest(unittest.TestCase):
    def test_names_street_and_area(self):
        class C:
            def reverse_geocode(self, **kw):
                self.kw = kw
                return {"ResultItems": [{"Title": "Natyanand Marg", "PlaceType": "Street", "Address": {"District": "Kashmere Gate"}}]}
        c = C()
        self.assertEqual(geo.near(c, 28.6679, 77.2256), "Natyanand Marg, Kashmere Gate")
        self.assertEqual(c.kw["QueryPosition"], [77.2256, 28.6679])  # lon first

    def test_address_point_uses_area_not_full_address_line(self):
        class C:
            def reverse_geocode(self, **kw):
                return {"ResultItems": [{"Title": "400, Old Delhi, Pahar Ganj, Delhi 110055, India", "PlaceType": "PointAddress",
                                         "Address": {"District": "Pahar Ganj", "SubDistrict": "Old Delhi"}}]}
        self.assertEqual(geo.near(C(), 28.6448, 77.2167), "Old Delhi, Pahar Ganj")

    def test_nothing_found(self):
        class C:
            def reverse_geocode(self, **kw):
                return {"ResultItems": []}
        self.assertIsNone(geo.near(C(), 28.6, 77.2))


if __name__ == "__main__":
    unittest.main()
