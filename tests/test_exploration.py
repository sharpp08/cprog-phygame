"""Tests for discoverable sites, locked exploration and world events."""
import unittest
from types import SimpleNamespace

from systems.exploration import ExplorationSystem


class FakeGrid:
    def is_blocked(self, x, y):
        return False

    def find_clear_tile(self, pos):
        return int(pos[0]), int(pos[1])


class FakeWorld:
    W = H = 96
    start = (8, 87)
    ruin = (48, 48)
    waterfall = (70, 22)
    shrine = (48, 48)


class FakeProgression:
    message = ""

    def notify(self, message, hold=3.0):
        self.message = message


class FakeSurvival:
    def __init__(self):
        self.medkits = 0
        self.grenades = 0
        self.scrap = 0
        self.battery_cells = 0

    def add_grenades(self, amount):
        self.grenades += amount

    def add_scrap(self, amount):
        self.scrap += amount

    def add_battery_cells(self, amount):
        self.battery_cells += amount


class ExplorationTests(unittest.TestCase):
    def setUp(self):
        self.system = ExplorationSystem(FakeWorld(), FakeGrid())
        self.survival = FakeSurvival()

    def test_sites_are_created_on_walkable_tiles(self):
        self.assertEqual(len(self.system.sites), 4)
        for site in self.system.sites:
            x, y = site["pos"]
            self.assertGreaterEqual(x, 0)
            self.assertLess(x, FakeWorld.W)
            self.assertGreaterEqual(y, 0)
            self.assertLess(y, FakeWorld.H)

    def test_bunker_requires_key(self):
        bunker = next(s for s in self.system.sites
                      if s["id"] == "underground_bunker")
        x, y = bunker["pos"]
        message = self.system.interact(x, y, self.survival)
        self.assertIn("LOCKED", message)
        self.assertNotIn("underground_bunker", self.system.discovered)

    def test_camp_key_unlocks_bunker_and_rewards_are_applied(self):
        camp = next(s for s in self.system.sites
                    if s["id"] == "survivor_camp")
        self.system.interact(*camp["pos"], self.survival)
        self.assertIn("bunker_key", self.system.keys)
        bunker = next(s for s in self.system.sites
                      if s["id"] == "underground_bunker")
        self.system.interact(*bunker["pos"], self.survival)
        self.assertIn("underground_bunker", self.system.discovered)
        self.assertEqual(self.survival.grenades, 1)
        self.assertEqual(self.survival.scrap, 4)
        self.assertEqual(self.survival.battery_cells, 1)

    def test_discovered_locations_persist(self):
        camp = next(s for s in self.system.sites
                    if s["id"] == "survivor_camp")
        self.system.interact(*camp["pos"], self.survival)
        saved = self.system.to_dict()
        restored = ExplorationSystem(FakeWorld(), FakeGrid())
        restored.restore(saved)
        self.assertIn("survivor_camp", restored.discovered)
        self.assertIn("bunker_key", restored.keys)

    def test_world_event_notifies_progression(self):
        progression = FakeProgression()
        self.system.event_timer = 0.0
        message = self.system.update(0.1, SimpleNamespace(x=10, y=10),
                                     progression)
        self.assertIsNotNone(message)
        self.assertEqual(progression.message, message)


if __name__ == "__main__":
    unittest.main()
