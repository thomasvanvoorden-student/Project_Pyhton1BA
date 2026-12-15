"""Gebarenherkenning en state machine met hysteresis en debouncing."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum, auto
from typing import Sequence


@dataclass(frozen=True)
class Point2D:
    """Genormaliseerd 2D-landmarkpunt in [0.0, 1.0]."""

    x: float
    y: float


class GestureState(Enum):
    """Mogelijke toestanden van de hand-besturing."""

    NO_HAND = auto()
    PAUSED = auto()
    HOVER = auto()
    PINCH = auto()


# MediaPipe hand-landmark indexen
WRIST = 0
THUMB_TIP = 4
INDEX_MCP = 5
INDEX_PIP = 6
INDEX_TIP = 8
MIDDLE_MCP = 9
MIDDLE_PIP = 10
MIDDLE_TIP = 12
RING_PIP = 14
RING_TIP = 16
PINKY_PIP = 18
PINKY_TIP = 20

_FINGER_PAIRS = (
    (INDEX_TIP, INDEX_PIP),
    (MIDDLE_TIP, MIDDLE_PIP),
    (RING_TIP, RING_PIP),
    (PINKY_TIP, PINKY_PIP),
)


def distance_2d(a: Point2D, b: Point2D) -> float:
    """Euclidische afstand tussen twee 2D-punten."""
    return math.hypot(a.x - b.x, a.y - b.y)


class GestureDetector:
    """Vertaalt 21 handlandmarks naar een stabiele GestureState.

    Gebruikt:
    - Schaal-invariante pinch-ratio (afstand duim-wijsvinger / handpalmgrootte)
    - Hysteresis (verschillende drempels voor vastpakken vs. loslaten)
    - Debouncing (minimaal N opeenvolgende frames voor toestandswissel)
    - Vuist-detectie om de besturing veilig te pauzeren
    """

    def __init__(
        self,
        pinch_start_ratio: float = 0.35,
        pinch_release_ratio: float = 0.50,
        debounce_frames: int = 2,
    ) -> None:
        if pinch_start_ratio >= pinch_release_ratio:
            raise ValueError("pinch_start_ratio moet kleiner zijn dan pinch_release_ratio.")
        if debounce_frames < 1:
            raise ValueError("debounce_frames moet minimaal 1 zijn.")

        self.pinch_start_ratio = pinch_start_ratio
        self.pinch_release_ratio = pinch_release_ratio
        self.debounce_frames = debounce_frames

        self.state: GestureState = GestureState.NO_HAND
        self._pending_pinch_frames: int = 0
        self._pending_release_frames: int = 0

    @staticmethod
    def is_fist(landmarks: Sequence[Point2D]) -> bool:
        """Detecteer een gesloten vuist (alle 4 vingers dichter bij pols dan PIP)."""
        wrist = landmarks[WRIST]
        for tip_idx, pip_idx in _FINGER_PAIRS:
            if distance_2d(landmarks[tip_idx], wrist) >= distance_2d(landmarks[pip_idx], wrist):
                return False
        return True

    @staticmethod
    def pointer_position(landmarks: Sequence[Point2D]) -> Point2D:
        """Geef het besturingspunt terug (midden tussen duimtop en wijsvingertop)."""
        thumb = landmarks[THUMB_TIP]
        index = landmarks[INDEX_TIP]
        return Point2D(x=(thumb.x + index.x) * 0.5, y=(thumb.y + index.y) * 0.5)

    @staticmethod
    def stable_pointer_position(landmarks: Sequence[Point2D]) -> Point2D:
        """Stabiel besturingspunt op de knokkels (midden van INDEX_MCP en MIDDLE_MCP).

        Beweegt nauwelijks mee wanneer je duim en wijsvinger naar elkaar knijpt,
        waardoor de cursor tijdens het klikken op zijn doel blijft staan.
        """
        index_mcp = landmarks[INDEX_MCP]
        middle_mcp = landmarks[MIDDLE_MCP]
        return Point2D(
            x=(index_mcp.x + middle_mcp.x) * 0.5,
            y=(index_mcp.y + middle_mcp.y) * 0.5,
        )

    @staticmethod
    def pinch_ratio(landmarks: Sequence[Point2D]) -> float | None:
        """Bereken de schaal-invariante pinch-ratio (duim-wijsvinger / handpalm)."""
        palm_size = distance_2d(landmarks[WRIST], landmarks[MIDDLE_MCP])
        if palm_size < 1e-6:
            return None
        pinch_dist = distance_2d(landmarks[THUMB_TIP], landmarks[INDEX_TIP])
        return pinch_dist / palm_size

    def update(self, landmarks: Sequence[Point2D] | None) -> GestureState:
        """Verwerk een nieuw frame en geef de geüpdatete GestureState terug."""
        if landmarks is None or len(landmarks) < 21:
            self.state = GestureState.NO_HAND
            self._pending_pinch_frames = 0
            self._pending_release_frames = 0
            return self.state

        if self.is_fist(landmarks):
            self.state = GestureState.PAUSED
            self._pending_pinch_frames = 0
            self._pending_release_frames = 0
            return self.state

        palm_size = distance_2d(landmarks[WRIST], landmarks[MIDDLE_MCP])
        if palm_size < 1e-6:
            return self.state

        pinch_dist = distance_2d(landmarks[THUMB_TIP], landmarks[INDEX_TIP])
        ratio = pinch_dist / palm_size

        if self.state in (GestureState.NO_HAND, GestureState.PAUSED):
            self.state = GestureState.HOVER

        if self.state == GestureState.HOVER:
            if ratio < self.pinch_start_ratio:
                self._pending_pinch_frames += 1
                if self._pending_pinch_frames >= self.debounce_frames:
                    self.state = GestureState.PINCH
                    self._pending_pinch_frames = 0
                    self._pending_release_frames = 0
            else:
                self._pending_pinch_frames = 0
        elif self.state == GestureState.PINCH:
            if ratio > self.pinch_release_ratio:
                self._pending_release_frames += 1
                if self._pending_release_frames >= self.debounce_frames:
                    self.state = GestureState.HOVER
                    self._pending_release_frames = 0
                    self._pending_pinch_frames = 0
            else:
                self._pending_release_frames = 0

        return self.state
