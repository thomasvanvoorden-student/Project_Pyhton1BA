"""Tests voor ActiveBoxMapper."""

import unittest

from hand_sandbox.mapping import ActiveBoxMapper


class TestActiveBoxMapper(unittest.TestCase):
    def test_center_maps_to_center(self) -> None:
        mapper = ActiveBoxMapper(width=1001, height=501, margin_x=0.2, margin_y=0.2, mirror_x=True)
        self.assertEqual(mapper.map_point(0.5, 0.5), (500, 250))

    def test_mirror_x_and_clamping(self) -> None:
        mapper = ActiveBoxMapper(width=1000, height=500, margin_x=0.2, margin_y=0.2, mirror_x=True)
        # norm_x = 0.0 -> gespiegeld 1.0 -> buiten actieve box -> clamped naar max x
        self.assertEqual(mapper.map_point(0.0, 0.0), (999, 0))
        # norm_x = 1.0 -> gespiegeld 0.0 -> clamped naar 0
        self.assertEqual(mapper.map_point(1.0, 1.0), (0, 499))

    def test_invalid_params_raise(self) -> None:
        with self.assertRaises(ValueError):
            ActiveBoxMapper(width=0, height=500)
        with self.assertRaises(ValueError):
            ActiveBoxMapper(width=100, height=100, margin_x=0.5)


if __name__ == "__main__":
    unittest.main()
