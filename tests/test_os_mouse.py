"""Tests voor OS-muisbesturing (UInputMouse, schermdetectie en BackgroundMouseController)."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from hand_sandbox.background_app import BackgroundMouseController
from hand_sandbox.gestures import (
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
from hand_sandbox.mapping import ActiveBoxMapper
from hand_sandbox.os_mouse import (
    ABS_X,
    ABS_Y,
    BTN_LEFT,
    EV_ABS,
    EV_KEY,
    EV_REL,
    EV_SYN,
    REL_X,
    REL_Y,
    SYN_REPORT,
    UI_DEV_CREATE,
    UI_DEV_DESTROY,
    UInputMouse,
    _STRUCT_INPUT_EVENT,
    detect_screen_resolution,
)


def _make_hand(cx: float = 0.5, cy: float = 0.5, pinch_gap: float = 0.20, fist: bool = False) -> list[Point2D]:
    """Maak 21 geldige landmarks rond (cx, cy)."""
    pts = [Point2D(cx, cy) for _ in range(21)]
    pts[WRIST] = Point2D(cx, cy + 0.3)
    pts[MIDDLE_MCP] = Point2D(cx, cy)  # palm_size = 0.3

    if fist:
        for tip, pip in (
            (INDEX_TIP, INDEX_PIP),
            (MIDDLE_TIP, MIDDLE_PIP),
            (RING_TIP, RING_PIP),
            (PINKY_TIP, PINKY_PIP),
        ):
            pts[pip] = Point2D(cx, cy)
            pts[tip] = Point2D(cx, cy + 0.2)
    else:
        pts[INDEX_PIP] = Point2D(cx, cy - 0.05)
        pts[INDEX_TIP] = Point2D(cx, cy - 0.15)
        pts[MIDDLE_PIP] = Point2D(cx + 0.05, cy - 0.05)
        pts[MIDDLE_TIP] = Point2D(cx + 0.05, cy - 0.15)
        pts[RING_PIP] = Point2D(cx + 0.10, cy - 0.05)
        pts[RING_TIP] = Point2D(cx + 0.10, cy - 0.15)
        pts[PINKY_PIP] = Point2D(cx + 0.15, cy - 0.05)
        pts[PINKY_TIP] = Point2D(cx + 0.15, cy - 0.15)

    pts[THUMB_TIP] = Point2D(cx + pinch_gap, cy - 0.15)
    return pts


class _FakeMouseBackend:
    def __init__(self) -> None:
        self.abs_moves: list[tuple[int, int]] = []
        self.rel_moves: list[tuple[int, int]] = []
        self.button_events: list[bool] = []
        self.closed = False

    def move_abs(self, x: int, y: int) -> None:
        self.abs_moves.append((x, y))

    def move_rel(self, dx: int, dy: int) -> None:
        self.rel_moves.append((dx, dy))

    def set_left_button(self, pressed: bool) -> None:
        if not self.button_events or self.button_events[-1] != pressed:
            self.button_events.append(pressed)

    def close(self) -> None:
        self.closed = True


class TestScreenResolution(unittest.TestCase):
    def test_parses_xrandr_output_when_sysfs_unavailable(self) -> None:
        sample = "Screen 0: minimum 16 x 16, current 2560 x 1440, maximum 32767 x 32767\n"
        with (
            patch("hand_sandbox.os_mouse._detect_resolution_sysfs", return_value=None),
            patch("hand_sandbox.os_mouse.subprocess.check_output", return_value=sample),
        ):
            self.assertEqual(detect_screen_resolution(), (2560, 1440))

    def test_falls_back_when_sysfs_and_xrandr_missing(self) -> None:
        with (
            patch("hand_sandbox.os_mouse._detect_resolution_sysfs", return_value=None),
            patch("hand_sandbox.os_mouse.subprocess.check_output", side_effect=OSError("missing")),
        ):
            self.assertEqual(detect_screen_resolution(default=(1920, 1080)), (1920, 1080))


class TestUInputMouse(unittest.TestCase):
    def test_setup_move_click_and_close(self) -> None:
        ioctls: list[int] = []
        writes: list[bytes] = []

        def fake_ioctl(fd: int, req: int, arg: object = 0) -> int:
            ioctls.append(req)
            return 0

        def fake_write(fd: int, data: bytes) -> int:
            writes.append(data)
            return len(data)

        with (
            patch("hand_sandbox.os_mouse.os.open", return_value=42),
            patch("hand_sandbox.os_mouse.fcntl.ioctl", side_effect=fake_ioctl),
            patch("hand_sandbox.os_mouse.os.write", side_effect=fake_write),
            patch("hand_sandbox.os_mouse.os.close") as mock_close,
        ):
            with UInputMouse(screen_width=1920, screen_height=1080) as mouse:
                self.assertIn(UI_DEV_CREATE, ioctls)
                mouse.move_abs(5000, -10)  # wordt geclampt naar (1919, 0)
                mouse.set_left_button(True)
                mouse.set_left_button(True)  # duplicaat wordt genegeerd
                mouse.move_rel(12, -8)

            self.assertIn(UI_DEV_DESTROY, ioctls)
            mock_close.assert_called_once_with(42)

        # Controleer event-packets: move_abs, btn_press, move_rel, btn_release bij close()
        self.assertEqual(len(writes), 4)

        def unpack_events(packet: bytes) -> list[tuple[int, int, int]]:
            size = _STRUCT_INPUT_EVENT.size
            return [
                _STRUCT_INPUT_EVENT.unpack(packet[i : i + size])[2:]
                for i in range(0, len(packet), size)
            ]

        self.assertEqual(
            unpack_events(writes[0]),
            [(EV_ABS, ABS_X, 1919), (EV_ABS, ABS_Y, 0), (EV_SYN, SYN_REPORT, 0)],
        )
        self.assertEqual(
            unpack_events(writes[1]),
            [(EV_KEY, BTN_LEFT, 1), (EV_SYN, SYN_REPORT, 0)],
        )
        self.assertEqual(
            unpack_events(writes[2]),
            [(EV_REL, REL_X, 12), (EV_REL, REL_Y, -8), (EV_SYN, SYN_REPORT, 0)],
        )
        self.assertEqual(
            unpack_events(writes[3]),
            [(EV_KEY, BTN_LEFT, 0), (EV_SYN, SYN_REPORT, 0)],
        )

    def test_permission_error_gives_helpful_message(self) -> None:
        with patch("hand_sandbox.os_mouse.os.open", side_effect=PermissionError("denied")):
            with self.assertRaises(RuntimeError) as ctx:
                UInputMouse(1920, 1080)
            self.assertIn("/dev/uinput", str(ctx.exception))


class TestBackgroundMouseController(unittest.TestCase):
    def test_abs_hover_pinch_and_safe_release_on_fist(self) -> None:
        backend = _FakeMouseBackend()
        mapper = ActiveBoxMapper(width=1920, height=1080, margin_x=0.18, margin_y=0.18, mirror_x=True)
        detector = GestureDetector(debounce_frames=1)
        ctrl = BackgroundMouseController(backend=backend, mapper=mapper, detector=detector, mode="abs")

        # Open hand -> HOVER + move_abs
        state = ctrl.process_frame(_make_hand(cx=0.5, cy=0.5, pinch_gap=0.20), timestamp=1.0)
        self.assertEqual(state, GestureState.HOVER)
        self.assertEqual(len(backend.abs_moves), 1)
        self.assertEqual(backend.button_events, [False])

        # Pinch -> PINCH + left button pressed
        state = ctrl.process_frame(_make_hand(cx=0.4, cy=0.5, pinch_gap=0.02), timestamp=1.03)
        self.assertEqual(state, GestureState.PINCH)
        self.assertEqual(backend.button_events, [False, True])

        # Vuist -> PAUSED + left button veilig losgelaten
        state = ctrl.process_frame(_make_hand(cx=0.4, cy=0.5, fist=True), timestamp=1.06)
        self.assertEqual(state, GestureState.PAUSED)
        self.assertEqual(backend.button_events, [False, True, False])

    def test_rel_mode_emits_deltas_after_first_frame(self) -> None:
        backend = _FakeMouseBackend()
        mapper = ActiveBoxMapper(width=1920, height=1080, margin_x=0.18, margin_y=0.18, mirror_x=True)
        detector = GestureDetector(debounce_frames=1)
        ctrl = BackgroundMouseController(
            backend=backend,
            mapper=mapper,
            detector=detector,
            mode="rel",
            sensitivity=1.0,
        )

        # Eerste frame zet anker zonder sprong
        ctrl.process_frame(_make_hand(cx=0.5, cy=0.5, pinch_gap=0.20), timestamp=1.0)
        self.assertEqual(backend.rel_moves, [])

        # Tweede frame verplaatst relatief
        ctrl.process_frame(_make_hand(cx=0.45, cy=0.5, pinch_gap=0.20), timestamp=1.03)
        self.assertEqual(len(backend.rel_moves), 1)
        dx, _dy = backend.rel_moves[0]
        self.assertGreater(dx, 0)  # mirror_x=True: hand naar links in camera -> cursor naar rechts

    def test_pinch_click_locks_cursor_until_drag_threshold(self) -> None:
        backend = _FakeMouseBackend()
        mapper = ActiveBoxMapper(width=1920, height=1080, margin_x=0.18, margin_y=0.18, mirror_x=True)
        detector = GestureDetector(debounce_frames=1)
        ctrl = BackgroundMouseController(
            backend=backend,
            mapper=mapper,
            detector=detector,
            mode="abs",
            deadzone_px=0.0,
            pinch_drag_threshold_px=20.0,
        )

        # Hover op (0.5, 0.5)
        ctrl.process_frame(_make_hand(cx=0.5, cy=0.5, pinch_gap=0.20), timestamp=1.0)
        hover_pos = backend.abs_moves[-1]

        # Pinch met kleine verschuiving (< 20 px) -> cursor blijft op anker staan
        ctrl.process_frame(_make_hand(cx=0.501, cy=0.501, pinch_gap=0.02), timestamp=1.03)
        self.assertEqual(backend.abs_moves[-1], hover_pos)
        self.assertEqual(backend.button_events, [False, True])


if __name__ == "__main__":
    unittest.main()
