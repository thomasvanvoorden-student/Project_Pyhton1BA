"""Signaalfiltering om jitter bij handtracking te onderdrukken."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class OneEuroFilter:
    """One-Euro Filter voor vloeiende cursorbeweging met minimale latency.

    Combineert lage jitter bij stilstand met snelle respons bij snelle bewegingen.
    """

    min_cutoff: float = 1.0
    beta: float = 0.05
    d_cutoff: float = 1.0

    _x_prev: float | None = None
    _dx_prev: float = 0.0
    _t_prev: float | None = None

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def reset(self) -> None:
        """Reset de interne filterstatus (bijv. wanneer hand uit beeld gaat)."""
        self._x_prev = None
        self._dx_prev = 0.0
        self._t_prev = None

    def filter(self, value: float, timestamp: float) -> float:
        """Filter een nieuwe meetwaarde op tijdstip `timestamp` (in seconden)."""
        if self._x_prev is None or self._t_prev is None:
            self._x_prev = value
            self._dx_prev = 0.0
            self._t_prev = timestamp
            return value

        dt = timestamp - self._t_prev
        if dt <= 1e-6:
            return self._x_prev

        dx = (value - self._x_prev) / dt
        a_d = self._alpha(self.d_cutoff, dt)
        dx_hat = a_d * dx + (1.0 - a_d) * self._dx_prev

        cutoff = self.min_cutoff + self.beta * abs(dx_hat)
        a = self._alpha(cutoff, dt)
        x_hat = a * value + (1.0 - a) * self._x_prev

        self._x_prev = x_hat
        self._dx_prev = dx_hat
        self._t_prev = timestamp
        return x_hat


class PointFilter2D:
    """2D-wrapper rond twee OneEuroFilters voor (x, y)-coördinaten."""

    def __init__(
        self,
        min_cutoff: float = 1.2,
        beta: float = 0.04,
        d_cutoff: float = 1.0,
    ) -> None:
        self._fx = OneEuroFilter(min_cutoff=min_cutoff, beta=beta, d_cutoff=d_cutoff)
        self._fy = OneEuroFilter(min_cutoff=min_cutoff, beta=beta, d_cutoff=d_cutoff)

    def reset(self) -> None:
        """Reset beide assen."""
        self._fx.reset()
        self._fy.reset()

    def filter(self, x: float, y: float, timestamp: float) -> tuple[float, float]:
        """Filter een 2D-punt op tijdstip `timestamp`."""
        return (
            self._fx.filter(x, timestamp),
            self._fy.filter(y, timestamp),
        )


class DeadzoneFilter2D:
    """Radiale deadzone om minieme resterende jitter bij stilstand volledig te blokkeren.

    Als de nieuwe positie binnen `radius` van het laatst doorgelaten punt valt,
    blijft de uitvoer exact gelijk zodat de muis stil op een knop kan blijven staan.
    """

    def __init__(self, radius: float = 3.0) -> None:
        if radius < 0.0:
            raise ValueError("radius mag niet negatief zijn.")
        self.radius = radius
        self._anchor: tuple[float, float] | None = None

    def reset(self) -> None:
        """Reset het ankerpunt."""
        self._anchor = None

    def filter(self, x: float, y: float) -> tuple[float, float]:
        """Laat (x, y) alleen door als de verplaatsing groter is dan `radius`."""
        if self._anchor is None or self.radius == 0.0:
            self._anchor = (x, y)
            return x, y

        dx = x - self._anchor[0]
        dy = y - self._anchor[1]
        if math.hypot(dx, dy) < self.radius:
            return self._anchor

        self._anchor = (x, y)
        return x, y
