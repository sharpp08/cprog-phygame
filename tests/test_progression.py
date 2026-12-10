"""Headless regression tests for endless survival progression."""
from __future__ import annotations

import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from systems.progression import Progression


class FakePlayer:
    def __init__(self, x=10.0, y=10.0, hp=100.0):
        self.x, self.y, self.hp = x, y, hp

    @property
    def dead(self):
        return self.hp <= 0


class FakeGrid:
    @staticmethod
    def is_blocked(_x, _y):
        return False


class FakeZombie:
    def __init__(self, x, y, ztype):
        self.x, self.y, self.ztype = x, y, ztype
        self.alive = True
        self.max_hp = 60.0
        self.hp = 60.0
        self.damage = 10.0
        self.speed = 1.6
        self.score = 10


class FakeController:
    def __init__(self):
        self.zombies = []
        self.grid = FakeGrid()
        self._spawn_points = [(2, 2), (18, 2), (2, 18), (18, 18)]
        self.w, self.h = 22, 22

    def add_zombie(self, _z, x, y, ztype="regular"):
        zombie = FakeZombie(x, y, ztype)
        self.zombies.append(zombie)
        return zombie


class FakeWorld:
    W = 22
    H = 22


class TestEndlessProgression(unittest.TestCase):
    def test_initial_state_is_endless_survival(self):
        progression = Progression()
        self.assertEqual(progression.phase, "survival")
        self.assertEqual(progression.state, "playing")
        self.assertEqual(progression.wave, 1)
        self.assertEqual(progression.score, 0)
        self.assertEqual(progression.kills, 0)
        self.assertFalse(hasattr(progression, "wave_total"))

    def test_kills_update_score_and_kill_count(self):
        progression = Progression()
        progression.on_kill(FakeZombie(0, 0, "regular"))
        self.assertEqual(progression.score, 10)
        self.assertEqual(progression.kills, 1)

    def test_wave_waits_until_current_horde_is_cleared(self):
        progression = Progression()
        controller = FakeController()
        player = FakePlayer()
        world = FakeWorld()
        controller.zombies.append(FakeZombie(5, 5, "regular"))
        progression.update(1.0, player, controller, world)
        self.assertEqual(progression.wave, 1)
        self.assertEqual(len(controller.zombies), 1)

    def test_next_wave_starts_after_recovery_period(self):
        progression = Progression()
        controller = FakeController()
        player = FakePlayer()
        world = FakeWorld()
        progression.update(0.1, player, controller, world)
        self.assertEqual(progression.wave, 1)
        self.assertGreater(progression._intermission, 0)
        progression._intermission = 0.1
        progression.update(0.2, player, controller, world)
        self.assertEqual(progression.wave, 2)
        self.assertGreater(len(controller.zombies), 0)
        self.assertGreater(progression.difficulty_multiplier, 1.0)

    def test_wave_number_has_no_final_cap(self):
        progression = Progression()
        controller = FakeController()
        player = FakePlayer()
        world = FakeWorld()
        progression.wave = 1000
        spawned = progression.start_wave(player, controller, world)
        self.assertEqual(progression.wave, 1001)
        self.assertGreaterEqual(spawned, 0)
        self.assertEqual(progression.state, "playing")

    def test_dead_player_is_the_run_ending_condition(self):
        progression = Progression()
        player = FakePlayer(hp=0)
        self.assertTrue(progression.check_lose(player))
        self.assertEqual(progression.state, "lost")

    def test_alive_player_does_not_end_run(self):
        progression = Progression()
        self.assertFalse(progression.check_lose(FakePlayer()))
        self.assertEqual(progression.state, "playing")

    def test_notifications_count_down(self):
        progression = Progression()
        progression.notify("Horde incoming", 2.0)
        controller = FakeController()
        controller.zombies.append(FakeZombie(5, 5, "regular"))
        for _ in range(4):
            progression.update(0.25, FakePlayer(), controller, FakeWorld())
        self.assertAlmostEqual(progression.message_timer, 1.0)
        for _ in range(4):
            progression.update(0.25, FakePlayer(), controller, FakeWorld())
        self.assertEqual(progression.message_timer, 0.0)


if __name__ == "__main__":
    unittest.main()
