"""Tests voor GestureDetector (hysteresis, debouncing, vuist, schaal-invariantie)."""

import unittest

from hand_sandbox.gestures import (
    INDEX_MCP,
    INDEX_PIP,
    INDEX_TIP,
    MIDDLE_MCP,
    MIDDLE_PIP,
    MIDDLE_TIP,
    PINKY_PIP,
    PINKY_TIP,
    RING_PIP,
    RING_TIP,
    THUMB_TIP,
    WRIST,
    GestureDetector,
    GestureState,
    Point2D,
)


def _make_open_hand(pinch_gap: float = 0.25, scale: float = 1.0) -> list[Point2D]:
    """Maak 21 geldige landmarks met instelbare pinch-afstand en schaal."""
    pts = [Point2D(0.5, 0.5) for _ in range(21)]
    pts[WRIST] = Point2D(0.5, 0.8 * scale)
    pts[MIDDLE_MCP] = Point2D(0.5, 0.5 * scale)  # palm_size = 0.3 * scale

    # Vingers uitgestrekt (tip verder van pols dan PIP)
    pts[INDEX_PIP] = Point2D(0.45, 0.45 * scale)
    pts[INDEX_TIP] = Point2D(0.45, 0.30 * scale)
    pts[MIDDLE_PIP] = Point2D(0.50, 0.40 * scale)
    pts[MIDDLE_TIP] = Point2D(0.50, 0.25 * scale)
    pts[RING_PIP] = Point2D(0.55, 0.45 * scale)
    pts[RING_TIP] = Point2D(0.55, 0.30 * scale)
    pts[PINKY_PIP] = Point2D(0.60, 0.50 * scale)
    pts[PINKY_TIP] = Point2D(0.60, 0.35 * scale)

    pts[THUMB_TIP] = Point2D(0.45 + pinch_gap * scale, 0.30 * scale)
    return pts


class TestGestureDetector(unittest.TestCase):
    def test_no_hand_resets_to_no_hand(self) -> None:
        det = GestureDetector()
        self.assertEqual(det.update(None), GestureState.NO_HAND)

    def test_pinch_hysteresis_and_debounce(self) -> None:
        det = GestureDetector(pinch_start_ratio=0.35, pinch_release_ratio=0.50, debounce_frames=2)

        # Open hand -> HOVER
        self.assertEqual(det.update(_make_open_hand(pinch_gap=0.25)), GestureState.HOVER)

        # 1 frame pinch -> blijft HOVER door debounce=2
        self.assertEqual(det.update(_make_open_hand(pinch_gap=0.05)), GestureState.HOVER)
        # 2e frame pinch -> PINCH
        self.assertEqual(det.update(_make_open_hand(pinch_gap=0.05)), GestureState.PINCH)

        # Afstand in hysteresis-zone (ratio ~ 0.43, tussen 0.35 en 0.50) -> blijft PINCH
        self.assertEqual(det.update(_make_open_hand(pinch_gap=0.13)), GestureState.PINCH)
        self.assertEqual(det.update(_make_open_hand(pinch_gap=0.13)), GestureState.PINCH)

        # Boven release_ratio (ratio > 0.50) gedurende 2 frames -> terug naar HOVER
        self.assertEqual(det.update(_make_open_hand(pinch_gap=0.22)), GestureState.PINCH)
        self.assertEqual(det.update(_make_open_hand(pinch_gap=0.22)), GestureState.HOVER)

    def test_fist_triggers_paused(self) -> None:
        det = GestureDetector()
        pts = _make_open_hand()
        # Alle 4 vingertoppen dichter bij pols (0.8) dan PIP (0.45)
        for tip in (INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP):
            pts[tip] = Point2D(0.5, 0.7)
        self.assertEqual(det.update(pts), GestureState.PAUSED)

    def test_stable_pointer_position_ignores_pinch_finger_movement(self) -> None:
        pts_open = _make_open_hand(pinch_gap=0.25)
        pts_open[INDEX_MCP] = Point2D(0.46, 0.50)
        pts_open[MIDDLE_MCP] = Point2D(0.50, 0.50)

        pts_pinch = _make_open_hand(pinch_gap=0.01)
        pts_pinch[INDEX_MCP] = Point2D(0.46, 0.50)
        pts_pinch[MIDDLE_MCP] = Point2D(0.50, 0.50)

        self.assertEqual(
            GestureDetector.stable_pointer_position(pts_open),
            GestureDetector.stable_pointer_position(pts_pinch),
        )


if __name__ == "__main__":
    unittest.main()
