"""Tests for optional, non-story survival events."""
import unittest
from types import SimpleNamespace

from systems.survival_events import SurvivalEventDirector


class FakeGrid:
    @staticmethod
    def is_blocked(_x, _y):
        return False


class FakeController:
    def __init__(self):
        self.zombies = []

    def add_zombie(self, _z, x, y, ztype):
        self.zombies.append(SimpleNamespace(
            x=x, y=y, ztype=ztype, alive=True))
        return self.zombies[-1]


class FakeWorld:
    W = H = 48


class FakeWorldManager:
    def __init__(self):
        self.world = FakeWorld()
        self.grid = FakeGrid()
        self.controller = FakeController()
        self._supply_respawn_timer = 30.0
        self.supply_calls = 0

    def update_supply_respawn(self, _dt, _player):
        self.supply_calls += 1
        return True


class FakeProgression:
    def __init__(self):
        self.message = ""

    def notify(self, message, _hold=3.5):
        self.message = message


class SurvivalEventTests(unittest.TestCase):
    def test_event_director_emits_optional_event(self):
        director = SurvivalEventDirector(seed=5)
        director.timer = 0.0
        manager = FakeWorldManager()
        progression = FakeProgression()
        player = SimpleNamespace(x=24.0, y=24.0)
        event = director.update(0.1, player, manager, progression)
        self.assertIn(event, {"distress", "lights", "cache"})
        self.assertTrue(progression.message)
        self.assertEqual(director.events_triggered, 1)
        self.assertGreater(director.timer, 0.0)

    def test_event_director_does_not_emit_before_timer(self):
        director = SurvivalEventDirector(seed=5)
        manager = FakeWorldManager()
        progression = FakeProgression()
        player = SimpleNamespace(x=24.0, y=24.0)
        self.assertIsNone(director.update(0.1, player, manager, progression))
        self.assertEqual(director.events_triggered, 0)


if __name__ == "__main__":
    unittest.main()
