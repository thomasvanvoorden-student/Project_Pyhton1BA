"""Tests voor OneEuroFilter en PointFilter2D."""

import unittest

from hand_sandbox.smoothing import DeadzoneFilter2D, OneEuroFilter, PointFilter2D


class TestOneEuroFilter(unittest.TestCase):
    def test_first_sample_returns_raw_and_handles_zero_dt(self) -> None:
        flt = OneEuroFilter()
        self.assertEqual(flt.filter(100.0, 1.0), 100.0)
        # Identieke timestamp mag geen deling door nul geven
        self.assertEqual(flt.filter(200.0, 1.0), 100.0)

    def test_smoothing_reduces_small_jitter(self) -> None:
        flt = OneEuroFilter(min_cutoff=1.0, beta=0.01)
        flt.filter(100.0, 0.0)
        out = flt.filter(110.0, 0.016)
        self.assertGreater(out, 100.0)
        self.assertLess(out, 110.0)

    def test_reset_clears_previous_state(self) -> None:
        pf = PointFilter2D()
        pf.filter(10.0, 20.0, 0.0)
        pf.reset()
        self.assertEqual(pf.filter(500.0, 600.0, 1.0), (500.0, 600.0))


class TestDeadzoneFilter2D(unittest.TestCase):
    def test_ignores_small_jitter_inside_radius(self) -> None:
        dz = DeadzoneFilter2D(radius=4.0)
        self.assertEqual(dz.filter(100.0, 100.0), (100.0, 100.0))
        # Binnen straal 4.0 -> blijft op (100, 100)
        self.assertEqual(dz.filter(102.0, 101.0), (100.0, 100.0))
        # Buiten straal 4.0 -> springt naar nieuw anker
        self.assertEqual(dz.filter(105.0, 100.0), (105.0, 100.0))


if __name__ == "__main__":
    unittest.main()
