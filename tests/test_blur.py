"""Photos are checked for faces and blurred before any screen can show them (D-19, D-51)."""
import importlib
import io
import os
import sys
import unittest
from unittest.mock import patch

import boto3
from moto import mock_aws
from PIL import Image


class FakeRekognition:
    def __init__(self, faces):
        self.faces = faces

    def detect_faces(self, **kw):
        return {"FaceDetails": [{"BoundingBox": b} for b in self.faces]}


def jpeg(w=200, h=100):
    img = Image.new("RGB", (w, h), "white")
    for x in range(w):  # a sharp black-white stripe pattern a blur must wash out
        for y in range(h):
            if (x // 4) % 2:
                img.putpixel((x, y), (0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=95)
    return buf.getvalue()


def spread(img, box):
    px = [img.getpixel((x, y))[0] for x in range(box[0], box[2]) for y in range(box[1], box[3])]
    return max(px) - min(px)


@mock_aws
class BlurTest(unittest.TestCase):
    def setUp(self):
        os.environ.update(DATA_BUCKET="rro-data", AWS_DEFAULT_REGION="ap-southeast-2")
        self.s3 = boto3.client("s3")
        self.s3.create_bucket(Bucket="rro-data", CreateBucketConfiguration={"LocationConstraint": "ap-southeast-2"})
        self.s3.put_object(Bucket="rro-data", Key="uploads/photo/a.jpg", Body=jpeg(), ContentType="image/jpeg")
        sys.path[:0] = ["backend", "backend/functions/enrich"]
        sys.modules.pop("app", None)
        self.app = importlib.import_module("app")

    def tearDown(self):
        del sys.path[:2]

    def stored(self):
        return Image.open(io.BytesIO(self.s3.get_object(Bucket="rro-data", Key="uploads/photo/a.jpg")["Body"].read()))

    def test_transcribe_failure_still_processes_typed_report(self):
        app = self.app
        cid = app.S.create_case({"text": "injured", "audio_key": "sample", "landmark": "Test",
                                 "lat": 28.6, "lon": 77.2}, "t")["case_id"]
        with patch.object(app, "transcribe", side_effect=TimeoutError()), patch.object(app, "MODEL", object()), \
                patch.object(app, "tonight_min_c", return_value=12), patch.object(app.extract, "extract") as extract:
            extract.return_value = app.extract.Intake(flags=["injured"])
            app.handler({"case_id": cid}, None)
            extract.assert_called_once_with("injured", app.MODEL)
        case = app.S.get_case(cid)
        self.assertTrue(case["call_112"])
        self.assertTrue(case["enrich_error"])

    def test_a_face_is_blurred_in_place_and_the_rest_left_sharp(self):
        self.app.REKOGNITION = FakeRekognition([{"Left": 0.0, "Top": 0.0, "Width": 0.25, "Height": 0.5}])
        self.assertEqual(self.app.blur_faces("uploads/photo/a.jpg"), 1)
        img = self.stored()
        self.assertLess(spread(img, (10, 10, 40, 40)), 60)       # inside the face box: washed out
        self.assertGreater(spread(img, (150, 60, 190, 90)), 200)  # far from it: still sharp

    def test_no_face_leaves_the_photo_untouched(self):
        self.app.REKOGNITION = FakeRekognition([])
        before = self.s3.get_object(Bucket="rro-data", Key="uploads/photo/a.jpg")["ETag"]
        self.assertEqual(self.app.blur_faces("uploads/photo/a.jpg"), 0)
        self.assertEqual(self.s3.get_object(Bucket="rro-data", Key="uploads/photo/a.jpg")["ETag"], before)


if __name__ == "__main__":
    unittest.main()
