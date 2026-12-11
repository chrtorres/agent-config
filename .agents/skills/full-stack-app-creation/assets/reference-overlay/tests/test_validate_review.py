"""Contract tests for tools/validate_review.py (standard library only).
python3 -m unittest discover -s tests -p test_validate_review.py"""
import json, os, struct, sys, tempfile, unittest, zlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from validate_review import validate


def png(path, w, h):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\x00" * w for _ in range(h))
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class ValidateReview(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        png(os.path.join(self.d, "ref.png"), 40, 30)
        png(os.path.join(self.d, "mask.png"), 40, 30)
        open(os.path.join(self.d, "a.glb"), "wb").write(b"glTF" + b"\x00" * 16)
        self.r = {"schema": "reference-overlay/1",
                  "reference": {"image": "ref.png", "width": 40, "height": 30, "mask": "mask.png"},
                  "camera": {"position": [0, 1, 3], "quaternion_xyzw": [0, 0, 0, 1], "yfov_deg": 40},
                  "landmarks": [{"name": "a", "x": 10, "y": 5, "role": "fit"}, {"name": "b", "x": 20, "y": 25, "role": "holdout"}],
                  "models": [{"label": "v1", "glb": "a.glb"}], "default_model": "v1"}

    def run_with(self, **changes):
        r = json.loads(json.dumps(self.r))
        for path, value in changes.items():
            obj = r
            keys = path.split("__")
            for k in keys[:-1]:
                obj = obj[int(k)] if isinstance(obj, list) else obj[k]
            last = keys[-1]
            if value is KeyError:
                del obj[last]
            else:
                obj[int(last) if isinstance(obj, list) else last] = value
        p = os.path.join(self.d, "review.json")
        json.dump(r, open(p, "w"))
        return validate(p)

    def test_good_review_passes(self):
        self.assertEqual(self.run_with(), [])

    def test_wrong_schema(self):
        self.assertTrue(any("schema" in m for m in self.run_with(schema="x")))

    def test_image_size_mismatch(self):
        self.assertTrue(any("40x30" in m for m in self.run_with(reference__width=41)))

    def test_mask_is_optional(self):
        self.assertEqual(self.run_with(reference__mask=KeyError), [])

    def test_non_unit_quaternion(self):
        self.assertTrue(any("unit length" in m for m in self.run_with(camera__quaternion_xyzw=[0, 0, 0, 2])))

    def test_landmark_outside_image(self):
        self.assertTrue(any("inside" in m for m in self.run_with(landmarks__0__x=99)))

    def test_bad_role(self):
        self.assertTrue(any("role" in m for m in self.run_with(landmarks__0__role="guess")))

    def test_holdout_required(self):
        self.assertTrue(any("holdout" in m for m in self.run_with(landmarks__1__role="fit")))

    def test_missing_glb(self):
        self.assertTrue(any("v1" in m for m in self.run_with(models__0__glb="nope.glb")))

    def test_not_a_glb(self):
        open(os.path.join(self.d, "fake.glb"), "wb").write(b"<html>")
        self.assertTrue(any("binary glTF" in m for m in self.run_with(models__0__glb="fake.glb")))

    def test_default_must_exist(self):
        self.assertTrue(any("default_model" in m for m in self.run_with(default_model="v9")))


if __name__ == "__main__":
    unittest.main()
