"""Shot detection and extraction on a synthetic three-shot clip with known cuts."""
from fractions import Fraction
from pathlib import Path
import sys
import tempfile
import unittest

import av
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import shots  # noqa: E402

W, H, FPS = 160, 96, 30
CUTS = (40, 75)          # first frames of shots 2 and 3
TOTAL = 110


def scene(index, rng):
    """Shot 1: panning warm texture. Shot 2: cool texture with a strobing light
    (large in-shot brightness swings that are not cuts). Shot 3: whip pan over stripes."""
    y, x = np.mgrid[0:H, 0:W]
    if index < CUTS[0]:
        base = np.sin((x+3*index)/9.)*40+np.cos(y/7.)*30
        frame = np.stack([150+base, 100+base*.6, 60+base*.3], -1)
    elif index < CUTS[1]:
        base = np.sin(x/5.+y/11.)*35
        strobe = 45 if (index//3) % 2 else 0
        frame = np.stack([40+base+strobe, 90+base+strobe, 170+base+strobe], -1)
    else:
        shift = (index-CUTS[1])**2*.6
        frame = np.repeat((((x+shift)//12) % 2*120+60)[..., None], 3, -1).astype(np.float64)
        frame[..., 1] *= .7
    frame = frame+rng.normal(0, 3, frame.shape)
    return np.clip(frame, 0, 255).astype(np.uint8)


def write_clip(path):
    rng = np.random.default_rng(7)
    with av.open(str(path), "w") as out:
        stream = out.add_stream("libx264", rate=Fraction(FPS), options={"crf": "16"})
        stream.width, stream.height, stream.pix_fmt = W, H, "yuv420p"
        for i in range(TOTAL):
            for packet in stream.encode(av.VideoFrame.from_ndarray(scene(i, rng), format="rgb24")):
                out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)


class ShotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.clip = Path(cls.directory.name)/"three.mp4"
        write_clip(cls.clip)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def test_finds_exactly_the_cuts(self):
        found = shots.detect(self.clip)
        starts = [shot["first_frame"] for shot in found["shots"]]
        self.assertEqual(starts, [0, *CUTS])
        self.assertEqual(found["shots"][-1]["last_frame"], TOTAL-1)
        self.assertAlmostEqual(found["shots"][1]["seconds"], (CUTS[1]-CUTS[0])/FPS, places=3)

    def test_close_weak_cuts_merge_but_hard_cuts_stay(self):
        distances = np.full(100, .05)
        distances[50], distances[53] = .4, .45  # two moderate jumps three frames apart: one cut
        self.assertEqual(shots.find_cuts(distances, 30., .25), [53])
        distances[50], distances[53] = .7, .6   # two unmistakable jumps: a one-frame montage shot
        self.assertEqual(shots.find_cuts(distances, 30., .25), [50, 53])

    def test_extract_keeps_the_span(self):
        output = Path(self.directory.name)/"middle.mp4"
        result = shots.extract(self.clip, CUTS[0]/FPS, CUTS[1]/FPS, output)
        self.assertEqual(result["frames"], CUTS[1]-CUTS[0])
        with av.open(str(output)) as movie:
            frames = [f for f in movie.decode(video=0)]
            self.assertEqual(len(frames), CUTS[1]-CUTS[0])
            self.assertAlmostEqual(float(frames[0].pts*frames[0].time_base), 0., places=6)
            # The first frame is the cool second shot, not the warm first one.
            mean = frames[0].to_ndarray(format="rgb24").reshape(-1, 3).mean(axis=0)
            self.assertGreater(mean[2], mean[0])

    def test_empty_span_is_rejected(self):
        with self.assertRaises(ValueError):
            shots.extract(self.clip, 50., 60., Path(self.directory.name)/"none.mp4")


if __name__ == "__main__":
    unittest.main()
