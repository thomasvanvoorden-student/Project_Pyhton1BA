"""Tests voor SandboxWorld drag-and-drop, gooifysica en mini-game."""

import unittest

from hand_sandbox.world import SandboxWorld


class TestSandboxWorld(unittest.TestCase):
    def test_grab_drag_and_release_object(self) -> None:
        world = SandboxWorld(width=1280, height=720, seed=42)
        world.game_mode = False
        obj = world.objects[0]  # Blok A op (140, 180)
        start_x, start_y = obj.x, obj.y

        # Hover boven object
        world.update_pointer(start_x + 30, start_y + 30, is_pinching=False)
        self.assertEqual(world.hovered_id, obj.obj_id)
        self.assertIsNone(world.grabbed_id)

        # Pinch -> object opgepakt en naar voren gebracht
        world.update_pointer(start_x + 30, start_y + 30, is_pinching=True)
        self.assertEqual(world.grabbed_id, obj.obj_id)
        self.assertEqual(world.objects[-1].obj_id, obj.obj_id)

        # Sleep +100px naar rechts, +50px omlaag
        world.update_pointer(start_x + 130, start_y + 80, is_pinching=True, dt=0.05)
        self.assertEqual(obj.x, start_x + 100)
        self.assertEqual(obj.y, start_y + 50)

        # Loslaten -> geen grabbed_id meer
        world.update_pointer(start_x + 130, start_y + 80, is_pinching=False, dt=0.05)
        self.assertIsNone(world.grabbed_id)

        # Reset -> terug naar beginpositie
        world.reset()
        self.assertEqual(world.objects[0].x, start_x)

    def test_throw_momentum_moves_object_after_release(self) -> None:
        world = SandboxWorld(width=1280, height=720, seed=42)
        world.game_mode = False
        obj = world.objects[0]
        world.update_pointer(obj.x + 20, obj.y + 20, is_pinching=True, dt=0.02)
        world.update_pointer(obj.x + 80, obj.y + 20, is_pinching=True, dt=0.02)
        x_at_release = obj.x
        world.update_pointer(obj.x + 80, obj.y + 20, is_pinching=False, dt=0.02)
        self.assertGreater(obj.x, x_at_release)

    def test_minigame_scoring_and_game_over(self) -> None:
        world = SandboxWorld(width=1280, height=720, seed=42)
        obj = world.objects[0]
        target_cx = world.target.x + world.target.width * 0.5
        target_cy = world.target.y + world.target.height * 0.5

        # Pak object op in het midden en sleep het naar de doelzone
        world.update_pointer(obj.x + obj.width * 0.5, obj.y + obj.height * 0.5, is_pinching=True, dt=0.02)
        self.assertTrue(world.round_started)
        world.update_pointer(target_cx, target_cy, is_pinching=True, dt=0.5)
        # Houd even stil zodat gooisnelheid laag is
        world.update_pointer(target_cx, target_cy, is_pinching=True, dt=0.05)
        world.update_pointer(target_cx, target_cy, is_pinching=True, dt=0.05)
        # Nog niet gescoord zolang we vasthouden
        self.assertEqual(world.score, 0)

        # Loslaten -> scoort 1 punt en verplaatst doelzone
        old_target_pos = (world.target.x, world.target.y)
        world.update_pointer(target_cx, target_cy, is_pinching=False, dt=0.02)
        self.assertEqual(world.score, 1)
        self.assertEqual(world.high_score, 1)
        self.assertNotEqual((world.target.x, world.target.y), old_target_pos)

        # Timer laten aflopen
        world.time_left = 0.01
        world.update_pointer(100, 100, is_pinching=False, dt=0.05)
        self.assertTrue(world.game_over)

    def test_circle_hit_testing(self) -> None:
        world = SandboxWorld(width=1280, height=720, seed=42)
        orb = next(o for o in world.objects if o.shape == "circle")
        self.assertFalse(orb.contains(orb.x + 1, orb.y + 1))
        self.assertTrue(orb.contains(orb.x + orb.width * 0.5, orb.y + orb.height * 0.5))


if __name__ == "__main__":
    unittest.main()
