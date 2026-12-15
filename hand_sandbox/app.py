"""Visuele OpenCV-sandbox applicatie om handtracking en slepen te testen."""

from __future__ import annotations

import time
from typing import Any

from hand_sandbox.gestures import GestureDetector, GestureState
from hand_sandbox.mapping import ActiveBoxMapper
from hand_sandbox.smoothing import PointFilter2D
from hand_sandbox.tracker import HandTracker
from hand_sandbox.world import DraggableObject, SandboxWorld


_STATE_COLORS: dict[GestureState, tuple[int, int, int]] = {
    GestureState.NO_HAND: (150, 150, 150),
    GestureState.PAUSED: (0, 180, 255),
    GestureState.HOVER: (255, 200, 60),
    GestureState.PINCH: (80, 230, 80),
}


def _draw_object(cv2: Any, canvas: Any, obj: DraggableObject, is_hovered: bool, is_grabbed: bool) -> None:
    border_color = (255, 255, 255) if (is_hovered or is_grabbed) else (40, 40, 40)
    thickness = 4 if is_grabbed else (3 if is_hovered else 2)

    if obj.shape == "circle":
        radius = int(min(obj.width, obj.height) * 0.5)
        cx = int(obj.x + radius)
        cy = int(obj.y + radius)
        cv2.circle(canvas, (cx, cy), radius, obj.color, -1)
        cv2.circle(canvas, (cx, cy), radius, border_color, thickness)
        text_pos = (cx - 25, cy + 6)
    else:
        x1, y1 = int(obj.x), int(obj.y)
        x2, y2 = int(obj.x + obj.width), int(obj.y + obj.height)
        cv2.rectangle(canvas, (x1, y1), (x2, y2), obj.color, -1)
        cv2.rectangle(canvas, (x1, y1), (x2, y2), border_color, thickness)
        text_pos = (x1 + 14, y1 + int(obj.height * 0.55))

    cv2.putText(
        canvas,
        obj.label,
        text_pos,
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )


def run_sandbox(camera_index: int = 0, width: int = 1280, height: int = 720) -> None:
    """Start de interactieve hand-tracking sandbox."""
    import cv2  # type: ignore[import-not-found]
    import numpy as np  # type: ignore[import-not-found]

    world = SandboxWorld(width=width, height=height)
    mapper = ActiveBoxMapper(width=width, height=height, margin_x=0.18, margin_y=0.18, mirror_x=True)
    detector = GestureDetector()
    point_filter = PointFilter2D(min_cutoff=1.2, beta=0.04)

    show_camera = True
    show_skeleton = True
    cursor_x, cursor_y = width // 2, height // 2
    prev_time = time.monotonic()

    with HandTracker(camera_index=camera_index, width=width, height=height) as tracker:
        while True:
            result = tracker.read_and_detect()
            if result is None:
                break

            now = time.monotonic()
            dt = max(1e-6, now - prev_time)
            fps = 1.0 / dt
            prev_time = now

            state = detector.update(result.landmarks)
            if state in (GestureState.NO_HAND, GestureState.PAUSED):
                point_filter.reset()
                world.update_pointer(cursor_x, cursor_y, is_pinching=False, dt=dt)
            elif result.landmarks is not None:
                raw_pt = detector.pointer_position(result.landmarks)
                mapped_x, mapped_y = mapper.map_point(raw_pt.x, raw_pt.y)
                fx, fy = point_filter.filter(float(mapped_x), float(mapped_y), now)
                cursor_x, cursor_y = int(round(fx)), int(round(fy))
                world.update_pointer(
                    cursor_x,
                    cursor_y,
                    is_pinching=(state == GestureState.PINCH),
                    dt=dt,
                )

            if show_camera:
                raw_frame = result.frame_bgr
                if show_skeleton and result.raw_hand_landmarks is not None:
                    tracker.draw_skeleton(raw_frame, result.raw_hand_landmarks)
                frame = cv2.flip(raw_frame, 1)
                if frame.shape[1] != width or frame.shape[0] != height:
                    frame = cv2.resize(frame, (width, height))
                canvas = cv2.addWeighted(frame, 0.55, np.zeros_like(frame), 0.45, 0)
            else:
                canvas = np.full((height, width, 3), 30, dtype=np.uint8)

            # Actief kader tekenen
            ax1, ay1, ax2, ay2 = mapper.active_rect_pixels()
            cv2.rectangle(canvas, (ax1, ay1), (ax2, ay2), (90, 90, 90), 1)

            # Doelzone tekenen in mini-game modus
            if world.game_mode:
                tx1, ty1 = int(world.target.x), int(world.target.y)
                tx2, ty2 = int(world.target.x + world.target.width), int(world.target.y + world.target.height)
                target_color = (80, 230, 80) if world.flash_timer > 0.0 else (180, 95, 200)
                cv2.rectangle(canvas, (tx1, ty1), (tx2, ty2), target_color, 3)
                cv2.putText(
                    canvas,
                    "DOEL",
                    (tx1 + 45, ty1 + int(world.target.height * 0.55)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.75,
                    target_color,
                    2,
                    cv2.LINE_AA,
                )

            # Virtuele objecten tekenen
            for obj in world.objects:
                _draw_object(
                    cv2,
                    canvas,
                    obj,
                    is_hovered=(obj.obj_id == world.hovered_id),
                    is_grabbed=(obj.obj_id == world.grabbed_id),
                )

            # Cursor tekenen
            cursor_color = _STATE_COLORS[state]
            cursor_radius = 10 if state == GestureState.PINCH else 15
            cv2.circle(canvas, (cursor_x, cursor_y), cursor_radius, cursor_color, -1)
            cv2.circle(canvas, (cursor_x, cursor_y), cursor_radius + 3, (255, 255, 255), 2)

            # HUD
            mode_label = f"Score: {world.score} (Best: {world.high_score}) | Tijd: {world.time_left:.1f}s" if world.game_mode else "Vrije modus"
            hud_text = (
                f"{state.name} | {fps:.0f} FPS | {mode_label} | "
                "[Q] Stop  [R] Reset  [M] Modus  [C] Cam"
            )
            cv2.rectangle(canvas, (0, 0), (width, 40), (20, 20, 20), -1)
            cv2.putText(
                canvas,
                hud_text,
                (15, 27),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.58,
                (235, 235, 235),
                2,
                cv2.LINE_AA,
            )

            if world.game_mode and world.game_over:
                banner = f"TIJD OM! Score: {world.score} (Best: {world.high_score}) - Druk [R] voor nieuw potje"
                cv2.rectangle(canvas, (140, height // 2 - 40), (width - 140, height // 2 + 40), (20, 20, 20), -1)
                cv2.rectangle(canvas, (140, height // 2 - 40), (width - 140, height // 2 + 40), (80, 230, 80), 2)
                cv2.putText(
                    canvas,
                    banner,
                    (175, height // 2 + 8),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.75,
                    (255, 255, 255),
                    2,
                    cv2.LINE_AA,
                )

            cv2.imshow("HandGrab Sandbox", canvas)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("r"):
                world.reset()
            if key == ord("c"):
                show_camera = not show_camera
            if key == ord("h"):
                show_skeleton = not show_skeleton
            if key == ord("m"):
                world.game_mode = not world.game_mode
                world.reset()

    cv2.destroyAllWindows()
