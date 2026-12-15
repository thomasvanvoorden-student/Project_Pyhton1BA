"""Virtuele objectenwereld met drag-and-drop, gooifysica en mini-game."""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass
class DraggableObject:
    """Een virtueel object (rechthoek of cirkel) dat opgepakt en gegooid kan worden."""

    obj_id: str
    label: str
    x: float
    y: float
    width: float
    height: float
    color: tuple[int, int, int]  # BGR voor OpenCV
    shape: str = "rect"  # "rect" of "circle"
    vx: float = 0.0
    vy: float = 0.0

    def center(self) -> tuple[float, float]:
        """Geef het middelpunt (cx, cy) van het object terug."""
        return (self.x + self.width * 0.5, self.y + self.height * 0.5)

    def contains(self, px: float, py: float) -> bool:
        """Controleer of punt (px, py) binnen dit object valt."""
        if self.shape == "circle":
            radius = min(self.width, self.height) * 0.5
            cx = self.x + radius
            cy = self.y + radius
            dx = px - cx
            dy = py - cy
            return (dx * dx + dy * dy) <= (radius * radius)

        return (
            self.x <= px <= self.x + self.width
            and self.y <= py <= self.y + self.height
        )

    def clamp_and_bounce(self, world_width: int, world_height: int, bounce: float = 0.65) -> None:
        """Houd het object binnen de grenzen en laat het stuiteren bij beweging."""
        max_x = max(0.0, float(world_width) - self.width)
        max_y = max(0.0, float(world_height) - self.height)

        if self.x < 0.0:
            self.x = 0.0
            self.vx = abs(self.vx) * bounce
        elif self.x > max_x:
            self.x = max_x
            self.vx = -abs(self.vx) * bounce

        if self.y < 0.0:
            self.y = 0.0
            self.vy = abs(self.vy) * bounce
        elif self.y > max_y:
            self.y = max_y
            self.vy = -abs(self.vy) * bounce


@dataclass
class TargetZone:
    """Doelzone waarin objecten gesleept of gegooid moeten worden."""

    x: float
    y: float
    width: float = 160.0
    height: float = 160.0

    def contains_point(self, px: float, py: float) -> bool:
        return self.x <= px <= self.x + self.width and self.y <= py <= self.y + self.height


class SandboxWorld:
    """Beheert virtuele objecten, gooifysica en de mini-game."""

    ROUND_DURATION: float = 45.0
    FRICTION_PER_SECOND: float = 0.12  # Snelheidsbehoud per seconde (~snelle afremming)
    MAX_THROW_SPEED: float = 1800.0

    def __init__(self, width: int = 1280, height: int = 720, seed: int | None = None) -> None:
        if width <= 0 or height <= 0:
            raise ValueError("Sandbox-afmetingen moeten groter dan 0 zijn.")
        self.width = width
        self.height = height
        self._rng = random.Random(seed)

        self.objects: list[DraggableObject] = []
        self.target = TargetZone(x=max(0.0, width - 260.0), y=max(0.0, height - 260.0))
        self.grabbed_id: str | None = None
        self.hovered_id: str | None = None
        self.game_mode: bool = True

        self.score: int = 0
        self.high_score: int = 0
        self.time_left: float = self.ROUND_DURATION
        self.round_started: bool = False
        self.game_over: bool = False
        self.flash_timer: float = 0.0

        self._grab_offset_x: float = 0.0
        self._grab_offset_y: float = 0.0
        self._was_pinching: bool = False
        self.reset()

    def reset(self) -> None:
        """Herstel de objecten, score en ronde-timer."""
        self.grabbed_id = None
        self.hovered_id = None
        self._was_pinching = False
        self.score = 0
        self.time_left = self.ROUND_DURATION
        self.round_started = False
        self.game_over = False
        self.flash_timer = 0.0

        self.target = TargetZone(
            x=min(920.0, max(60.0, float(self.width) - 260.0)),
            y=min(420.0, max(80.0, float(self.height) - 240.0)),
            width=160.0,
            height=160.0,
        )
        self.objects = [
            DraggableObject(
                obj_id="block_1",
                label="Blok A",
                x=140.0,
                y=180.0,
                width=130.0,
                height=130.0,
                color=(220, 140, 60),
                shape="rect",
            ),
            DraggableObject(
                obj_id="block_2",
                label="Blok B",
                x=340.0,
                y=320.0,
                width=160.0,
                height=110.0,
                color=(80, 190, 120),
                shape="rect",
            ),
            DraggableObject(
                obj_id="orb_1",
                label="Bal",
                x=560.0,
                y=200.0,
                width=120.0,
                height=120.0,
                color=(90, 110, 235),
                shape="circle",
            ),
        ]

    def _find_topmost_at(self, px: float, py: float) -> DraggableObject | None:
        for obj in reversed(self.objects):
            if obj.contains(px, py):
                return obj
        return None

    def _get_object(self, obj_id: str | None) -> DraggableObject | None:
        if obj_id is None:
            return None
        for obj in self.objects:
            if obj.obj_id == obj_id:
                return obj
        return None

    def _bring_to_front(self, obj: DraggableObject) -> None:
        self.objects.remove(obj)
        self.objects.append(obj)

    def _relocate_target_and_object(self, scored_obj: DraggableObject) -> None:
        """Verplaats doelzone en gescoord object naar nieuwe plekken."""
        margin_x = 80.0
        margin_top = 80.0
        margin_bottom = 60.0

        max_tx = max(margin_x + 1.0, float(self.width) - self.target.width - margin_x)
        max_ty = max(margin_top + 1.0, float(self.height) - self.target.height - margin_bottom)
        self.target.x = self._rng.uniform(margin_x, max_tx)
        self.target.y = self._rng.uniform(margin_top, max_ty)

        # Spawn het object buiten de nieuwe doelzone
        max_ox = max(margin_x + 1.0, float(self.width) - scored_obj.width - margin_x)
        max_oy = max(margin_top + 1.0, float(self.height) - scored_obj.height - margin_bottom)
        for _ in range(10):
            nx = self._rng.uniform(margin_x, max_ox)
            ny = self._rng.uniform(margin_top, max_oy)
            cx = nx + scored_obj.width * 0.5
            cy = ny + scored_obj.height * 0.5
            if not self.target.contains_point(cx, cy):
                scored_obj.x = nx
                scored_obj.y = ny
                break
        scored_obj.vx = 0.0
        scored_obj.vy = 0.0

    def update_pointer(self, px: float, py: float, is_pinching: bool, dt: float = 1.0 / 60.0) -> None:
        """Werk hover-, grab-, sleep- en fysica-status bij."""
        safe_dt = max(1e-4, min(dt, 0.1))

        if self.flash_timer > 0.0:
            self.flash_timer = max(0.0, self.flash_timer - safe_dt)

        if self.game_mode and self.round_started and not self.game_over:
            self.time_left = max(0.0, self.time_left - safe_dt)
            if self.time_left <= 0.0:
                self.game_over = True
                self.grabbed_id = None

        top_obj = self._find_topmost_at(px, py)
        self.hovered_id = top_obj.obj_id if top_obj is not None else None

        if not (self.game_mode and self.game_over):
            if is_pinching and not self._was_pinching:
                if top_obj is not None:
                    self._bring_to_front(top_obj)
                    self.grabbed_id = top_obj.obj_id
                    self._grab_offset_x = px - top_obj.x
                    self._grab_offset_y = py - top_obj.y
                    top_obj.vx = 0.0
                    top_obj.vy = 0.0
                    if self.game_mode:
                        self.round_started = True
            elif is_pinching and self.grabbed_id is not None:
                grabbed = self._get_object(self.grabbed_id)
                if grabbed is not None:
                    old_x, old_y = grabbed.x, grabbed.y
                    grabbed.x = px - self._grab_offset_x
                    grabbed.y = py - self._grab_offset_y
                    grabbed.clamp_and_bounce(self.width, self.height, bounce=0.0)
                    raw_vx = (grabbed.x - old_x) / safe_dt
                    raw_vy = (grabbed.y - old_y) / safe_dt
                    # Smooth de gooisnelheid en begrens uitschieters
                    grabbed.vx = max(-self.MAX_THROW_SPEED, min(self.MAX_THROW_SPEED, 0.5 * grabbed.vx + 0.5 * raw_vx))
                    grabbed.vy = max(-self.MAX_THROW_SPEED, min(self.MAX_THROW_SPEED, 0.5 * grabbed.vy + 0.5 * raw_vy))
            elif not is_pinching:
                self.grabbed_id = None

        # Fysica voor alle niet-vastgehouden objecten
        decay = self.FRICTION_PER_SECOND ** safe_dt
        for obj in self.objects:
            if obj.obj_id == self.grabbed_id:
                continue
            if abs(obj.vx) > 1.0 or abs(obj.vy) > 1.0:
                obj.x += obj.vx * safe_dt
                obj.y += obj.vy * safe_dt
                obj.clamp_and_bounce(self.width, self.height)
                obj.vx *= decay
                obj.vy *= decay
            else:
                obj.vx = 0.0
                obj.vy = 0.0

        # Score-controle in mini-game (als object niet wordt vastgehouden en in doelzone ligt)
        if self.game_mode and not self.game_over:
            for obj in self.objects:
                if obj.obj_id == self.grabbed_id:
                    continue
                cx, cy = obj.center()
                if self.target.contains_point(cx, cy):
                    self.score += 1
                    self.high_score = max(self.high_score, self.score)
                    self.flash_timer = 0.35
                    self._relocate_target_and_object(obj)
                    break

        self._was_pinching = is_pinching
