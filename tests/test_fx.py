import unittest

import numpy as np

from sbo_studio.config import Fx
from sbo_studio.fx import (apply_color, apply_geometry, apply_opacity, crop_box, cropped_size,
                           trim_black)


class FxTests(unittest.TestCase):
    def test_crop_and_flip(self):
        f = Fx()
        f.crop = [10, 20, 30, 40]
        img = np.zeros((200, 300, 3), np.uint8)
        img[:, 10] = 255
        out = apply_geometry(img, f)
        self.assertEqual(out.shape[:2], (140, 260))
        self.assertEqual(cropped_size(img.shape, f.crop), (260, 140))
        self.assertTrue((out[:, 0] == 255).all())
        f.flip_h = True
        self.assertTrue((apply_geometry(img, f)[:, -1] == 255).all())

    def test_crop_never_empty(self):
        x0, y0, x1, y1 = crop_box((50, 50, 3), [100, 100, 100, 100])
        self.assertGreaterEqual(x1 - x0, 2)
        self.assertGreaterEqual(y1 - y0, 2)

    def test_trim_black(self):
        img = np.zeros((400, 600, 3), np.uint8)
        img[40:360, 60:540] = 200
        out = trim_black(img)
        self.assertEqual(out.shape[:2], (320, 480))
        self.assertIs(trim_black(np.zeros((40, 40, 3), np.uint8)).shape[0], 40)

    def test_color_neutral_is_noop(self):
        img = np.random.randint(0, 255, (20, 20, 3), np.uint8)
        self.assertIs(apply_color(img, Fx()), img)

    def test_color_changes(self):
        img = np.full((20, 20, 3), 100, np.uint8)
        f = Fx()
        f.brightness = 50
        self.assertGreater(int(apply_color(img, f).mean()), 100)
        f = Fx()
        f.saturation = 0
        col = np.zeros((4, 4, 3), np.uint8)
        col[..., 2] = 255
        out = apply_color(col, f)
        self.assertTrue((out[..., 0] == out[..., 2]).all())

    def test_opacity(self):
        img = np.full((8, 8, 3), 90, np.uint8)
        out = apply_opacity(img, 50)
        self.assertEqual(out.shape[2], 4)
        self.assertAlmostEqual(int(out[0, 0, 3]), 128, delta=1)
        bgra = np.dstack((img, np.full((8, 8), 200, np.uint8)))
        self.assertEqual(int(apply_opacity(bgra, 50)[0, 0, 3]), 100)


if __name__ == "__main__":
    unittest.main()
