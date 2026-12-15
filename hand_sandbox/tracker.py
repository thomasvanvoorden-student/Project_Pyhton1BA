"""Webcam- en MediaPipe HandLandmarker-wrapper (Tasks API) met nette resource-afhandeling."""

from __future__ import annotations

import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hand_sandbox.gestures import Point2D

_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)
_DEFAULT_MODEL_PATH = Path(__file__).resolve().parent.parent / "models" / "hand_landmarker.task"

# Standaard MediaPipe 21-landmark handverbindingen
_HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),        # Duim
    (0, 5), (5, 6), (6, 7), (7, 8),        # Wijsvinger
    (5, 9), (9, 10), (10, 11), (11, 12),   # Middelvinger
    (9, 13), (13, 14), (14, 15), (15, 16), # Ringvinger
    (13, 17), (17, 18), (18, 19), (19, 20),# Pink
    (0, 17),                               # Handpalm-basis
)


def ensure_hand_model(model_path: Path = _DEFAULT_MODEL_PATH) -> Path:
    """Zorg dat het MediaPipe hand_landmarker.task model lokaal aanwezig is."""
    if model_path.is_file() and model_path.stat().st_size > 0:
        return model_path

    model_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = model_path.with_suffix(".task.tmp")
    print(f"[HandTracker] Model wordt gedownload naar {model_path}...")
    try:
        urllib.request.urlretrieve(_MODEL_URL, tmp_path)
        tmp_path.replace(model_path)
    except (urllib.error.URLError, OSError) as exc:
        if tmp_path.exists():
            tmp_path.unlink()
        raise RuntimeError(
            f"Kon het MediaPipe-handmodel niet downloaden van {_MODEL_URL}.\n"
            f"Controleer je internetverbinding of plaats 'hand_landmarker.task' handmatig in {model_path.parent}."
        ) from exc
    return model_path


@dataclass
class HandFrameResult:
    """Resultaat van één verwerkt webcamframe."""

    frame_bgr: Any
    landmarks: list[Point2D] | None
    raw_hand_landmarks: Any = None


class HandTracker:
    """Leest webcamframes en detecteert één hand met MediaPipe HandLandmarker (Tasks API)."""

    def __init__(
        self,
        camera_index: int = 0,
        width: int = 1280,
        height: int = 720,
        min_detection_confidence: float = 0.7,
        min_tracking_confidence: float = 0.6,
        model_path: Path = _DEFAULT_MODEL_PATH,
    ) -> None:
        try:
            import cv2  # type: ignore[import-not-found]
            import mediapipe as mp  # type: ignore[import-not-found]
            from mediapipe.tasks.python import BaseOptions, vision  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "Benodigde packages ontbreken (opencv-python en/of mediapipe).\n"
                "Installeer ze eerst in een virtual environment:\n"
                "  pip install -r requirements.txt"
            ) from exc

        self._cv2 = cv2
        self._mp = mp

        resolved_model = ensure_hand_model(model_path)

        self._cap = cv2.VideoCapture(camera_index)
        if not self._cap.isOpened():
            raise RuntimeError(
                f"Kon webcam (index {camera_index}) niet openen. "
                "Controleer of de camera vrij is en /dev/video0 toegankelijk is."
            )

        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(resolved_model)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=min_detection_confidence,
            min_hand_presence_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self._landmarker = vision.HandLandmarker.create_from_options(options)
        self._last_ts_ms: int = 0

    def read_and_detect(self) -> HandFrameResult | None:
        """Lees één frame uit de webcam en detecteer handlandmarks."""
        ok, frame = self._cap.read()
        if not ok:
            return None

        rgb = self._cv2.cvtColor(frame, self._cv2.COLOR_BGR2RGB)
        mp_image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)

        # MediaPipe VIDEO-modus vereist strikt oplopende timestamps in ms
        ts_ms = int(time.monotonic() * 1000)
        if ts_ms <= self._last_ts_ms:
            ts_ms = self._last_ts_ms + 1
        self._last_ts_ms = ts_ms

        results = self._landmarker.detect_for_video(mp_image, ts_ms)

        landmarks: list[Point2D] | None = None
        if results.hand_landmarks:
            raw = results.hand_landmarks[0]
            landmarks = [Point2D(x=lm.x, y=lm.y) for lm in raw]

        return HandFrameResult(
            frame_bgr=frame,
            landmarks=landmarks,
            raw_hand_landmarks=landmarks,
        )

    def draw_skeleton(self, frame_bgr: Any, landmarks: list[Point2D] | None) -> None:
        """Teken het 21-punts handskelet rechtstreeks met OpenCV."""
        if not landmarks or len(landmarks) < 21:
            return

        h, w = frame_bgr.shape[:2]
        pixel_pts = [(int(lm.x * w), int(lm.y * h)) for lm in landmarks]

        for a, b in _HAND_CONNECTIONS:
            self._cv2.line(frame_bgr, pixel_pts[a], pixel_pts[b], (200, 200, 200), 2, self._cv2.LINE_AA)

        for px, py in pixel_pts:
            self._cv2.circle(frame_bgr, (px, py), 4, (0, 220, 255), -1, self._cv2.LINE_AA)

    def close(self) -> None:
        """Geef camera en MediaPipe-resources vrij."""
        self._landmarker.close()
        self._cap.release()

    def __enter__(self) -> HandTracker:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()
