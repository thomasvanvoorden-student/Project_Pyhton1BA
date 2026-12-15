"""Achtergrond-muisbesturing via webcam handtracking (zonder focus te stelen)."""

from __future__ import annotations

import math
import signal
import time
from typing import Literal, Sequence

from hand_sandbox.gestures import GestureDetector, GestureState, Point2D
from hand_sandbox.mapping import ActiveBoxMapper
from hand_sandbox.os_mouse import MouseBackend, UInputMouse, detect_screen_resolution
from hand_sandbox.smoothing import DeadzoneFilter2D, PointFilter2D
from hand_sandbox.tracker import HandTracker

MouseMode = Literal["abs", "rel"]


class BackgroundMouseController:
    """Vertaalt handtracking-frames naar echte OS-muisbewegingen en klikken."""

    def __init__(
        self,
        backend: MouseBackend,
        mapper: ActiveBoxMapper,
        detector: GestureDetector | None = None,
        point_filter: PointFilter2D | None = None,
        mode: MouseMode = "abs",
        sensitivity: float = 1.5,
        deadzone_px: float = 3.0,
        pinch_drag_threshold_px: float = 12.0,
    ) -> None:
        if mode not in ("abs", "rel"):
            raise ValueError("mode moet 'abs' of 'rel' zijn.")
        if sensitivity <= 0.0:
            raise ValueError("sensitivity moet groter dan 0 zijn.")
        if deadzone_px < 0.0:
            raise ValueError("deadzone_px mag niet negatief zijn.")
        if pinch_drag_threshold_px < 0.0:
            raise ValueError("pinch_drag_threshold_px mag niet negatief zijn.")

        self.backend = backend
        self.mapper = mapper
        self.detector = detector or GestureDetector()
        # Filter op genormaliseerde [0, 1]-coördinaten (resolutie-onafhankelijk, minder jitter)
        self.point_filter = point_filter or PointFilter2D(min_cutoff=0.55, beta=1.2, d_cutoff=1.0)
        self.deadzone = DeadzoneFilter2D(radius=deadzone_px)
        self.mode = mode
        self.sensitivity = sensitivity
        self.pinch_drag_threshold_px = pinch_drag_threshold_px

        self.last_state: GestureState = GestureState.NO_HAND
        self._prev_rel_point: tuple[float, float] | None = None
        self._pinch_anchor: tuple[float, float] | None = None
        self._pinch_dragging: bool = False
        self._last_hover_pos: tuple[float, float] | None = None
        self._last_abs_pos: tuple[int, int] | None = None

    def process_frame(self, landmarks: Sequence[Point2D] | None, timestamp: float) -> GestureState:
        """Verwerk één set landmarks en stuur de OS-muis aan."""
        state = self.detector.update(landmarks)
        self.last_state = state

        if state in (GestureState.NO_HAND, GestureState.PAUSED) or landmarks is None:
            # Veilig loslaten zodat de muisknop nooit blijft hangen
            self.backend.set_left_button(False)
            self.point_filter.reset()
            self.deadzone.reset()
            self._prev_rel_point = None
            self._pinch_anchor = None
            self._pinch_dragging = False
            self._last_hover_pos = None
            self._last_abs_pos = None
            return state

        raw_pt = self.detector.stable_pointer_position(landmarks)
        fx_norm, fy_norm = self.point_filter.filter(raw_pt.x, raw_pt.y, timestamp)
        mapped_x, mapped_y = self.mapper.map_point_float(fx_norm, fy_norm)
        zx, zy = self.deadzone.filter(mapped_x, mapped_y)

        if self.mode == "abs":
            if state == GestureState.PINCH:
                if self._pinch_anchor is None:
                    self._pinch_anchor = self._last_hover_pos if self._last_hover_pos is not None else (zx, zy)
                    self._pinch_dragging = False
                if not self._pinch_dragging:
                    dist = math.hypot(zx - self._pinch_anchor[0], zy - self._pinch_anchor[1])
                    if dist >= self.pinch_drag_threshold_px:
                        self._pinch_dragging = True
                    else:
                        zx, zy = self._pinch_anchor
            else:
                self._pinch_anchor = None
                self._pinch_dragging = False
                self._last_hover_pos = (zx, zy)

            px, py = int(round(zx)), int(round(zy))
            if (px, py) != self._last_abs_pos:
                self.backend.move_abs(px, py)
                self._last_abs_pos = (px, py)
        else:
            if self._prev_rel_point is not None:
                dx = int(round((zx - self._prev_rel_point[0]) * self.sensitivity))
                dy = int(round((zy - self._prev_rel_point[1]) * self.sensitivity))
                if dx != 0 or dy != 0:
                    self.backend.move_rel(dx, dy)
            self._prev_rel_point = (zx, zy)

        self.backend.set_left_button(state == GestureState.PINCH)
        return state


def run_background_mouse(
    camera_index: int = 0,
    cam_width: int = 640,
    cam_height: int = 480,
    screen_width: int | None = None,
    screen_height: int | None = None,
    mode: MouseMode = "abs",
    sensitivity: float = 1.5,
    margin_x: float = 0.18,
    margin_y: float = 0.18,
    deadzone_px: float = 3.0,
    min_cutoff: float = 0.55,
    beta: float = 1.2,
    preview: bool = False,
    verbose: bool = False,
) -> None:
    """Start de headless achtergrond-muisbesturing (of met kleine --preview)."""
    detected_w, detected_h = detect_screen_resolution()
    target_w = screen_width if screen_width is not None else detected_w
    target_h = screen_height if screen_height is not None else detected_h

    mapper = ActiveBoxMapper(
        width=target_w,
        height=target_h,
        margin_x=margin_x,
        margin_y=margin_y,
        mirror_x=True,
    )

    stop_requested = False

    def _handle_signal(signum: int, frame: object) -> None:
        nonlocal stop_requested
        stop_requested = True

    prev_sigint = signal.signal(signal.SIGINT, _handle_signal)
    prev_sigterm = signal.signal(signal.SIGTERM, _handle_signal)

    cv2 = None
    if preview:
        import cv2 as _cv2  # type: ignore[import-not-found]
        cv2 = _cv2

    print(
        f"[HandMouse] Gestart in '{mode}'-modus | Scherm: {target_w}x{target_h} | "
        f"Camera: {camera_index} ({cam_width}x{cam_height})"
    )
    print("[HandMouse] Open hand = bewegen | Pinch = klikken/slepen | Vuist = pauze | Ctrl+C = stoppen")

    last_printed_state: GestureState | None = None

    try:
        with UInputMouse(screen_width=target_w, screen_height=target_h) as mouse:
            controller = BackgroundMouseController(
                backend=mouse,
                mapper=mapper,
                point_filter=PointFilter2D(min_cutoff=min_cutoff, beta=beta, d_cutoff=1.0),
                mode=mode,
                sensitivity=sensitivity,
                deadzone_px=deadzone_px,
            )
            with HandTracker(camera_index=camera_index, width=cam_width, height=cam_height) as tracker:
                while not stop_requested:
                    result = tracker.read_and_detect()
                    if result is None:
                        break

                    now = time.monotonic()
                    state = controller.process_frame(result.landmarks, now)

                    if verbose and state != last_printed_state:
                        print(f"[HandMouse] Status -> {state.name}")
                        last_printed_state = state

                    if preview and cv2 is not None:
                        frame = cv2.flip(result.frame_bgr, 1)
                        small = cv2.resize(frame, (320, 180))
                        cv2.putText(
                            small,
                            f"{state.name} ({mode})",
                            (10, 24),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.65,
                            (80, 230, 80) if state == GestureState.PINCH else (255, 255, 255),
                            2,
                            cv2.LINE_AA,
                        )
                        cv2.imshow("HandMouse Preview (Q om te sluiten)", small)
                        if (cv2.waitKey(1) & 0xFF) in (ord("q"), ord("Q"), 27):
                            break
    finally:
        if preview and cv2 is not None:
            cv2.destroyAllWindows()
        signal.signal(signal.SIGINT, prev_sigint)
        signal.signal(signal.SIGTERM, prev_sigterm)
        print("\n[HandMouse] Netjes gestopt.")
