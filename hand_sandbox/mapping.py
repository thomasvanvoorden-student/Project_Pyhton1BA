"""Coördinaten-mapping van camerabeeld naar scherm/sandbox-resolutie."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ActiveBoxMapper:
    """Mapt genormaliseerde camerakader-coördinaten [0, 1] naar pixels.

    Gebruikt een actief binnenkader (margins) zodat je de randen van het
    scherm bereikt zonder je arm oncomfortabel ver te hoeven strekken.
    """

    width: int
    height: int
    margin_x: float = 0.18
    margin_y: float = 0.18
    mirror_x: bool = True

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("width en height moeten groter dan 0 zijn.")
        if not (0.0 <= self.margin_x < 0.49) or not (0.0 <= self.margin_y < 0.49):
            raise ValueError("margins moeten in [0.0, 0.49) liggen.")

    def map_point_float(self, norm_x: float, norm_y: float) -> tuple[float, float]:
        """Zet genormaliseerde (x, y) om naar sub-pixelcoördinaten binnen het canvas."""
        nx = 1.0 - norm_x if self.mirror_x else norm_x

        span_x = 1.0 - 2.0 * self.margin_x
        span_y = 1.0 - 2.0 * self.margin_y

        rel_x = (nx - self.margin_x) / span_x
        rel_y = (norm_y - self.margin_y) / span_y

        clamped_x = max(0.0, min(1.0, rel_x))
        clamped_y = max(0.0, min(1.0, rel_y))

        px = clamped_x * (self.width - 1)
        py = clamped_y * (self.height - 1)
        return px, py

    def map_point(self, norm_x: float, norm_y: float) -> tuple[int, int]:
        """Zet genormaliseerde (x, y) om naar afgeronde pixelcoördinaten."""
        px, py = self.map_point_float(norm_x, norm_y)
        return int(round(px)), int(round(py))

    def active_rect_pixels(self) -> tuple[int, int, int, int]:
        """Geef (x1, y1, x2, y2) van het actieve kader terug in pixelcoördinaten."""
        x1 = int(round(self.margin_x * self.width))
        y1 = int(round(self.margin_y * self.height))
        x2 = int(round((1.0 - self.margin_x) * self.width))
        y2 = int(round((1.0 - self.margin_y) * self.height))
        return x1, y1, x2, y2
